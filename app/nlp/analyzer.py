from __future__ import annotations

import json
import logging
import statistics
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import AnalysisResult
from app.nlp.keywords import KeywordExtractor
from app.nlp.preprocessor import TextPreprocessor
from app.nlp.sentiment import SentimentAnalyzer
from app.nlp.topics import TopicModeler
from app.repositories import ResponseRepository
from app.repositories.survey_repository import SurveySessionRepository

logger = logging.getLogger(__name__)
settings = get_settings()

@dataclass
class AnomalyReason:
    code: str
    description: str
    value: float
    threshold: float

@dataclass
class AnalysisReport:
    session_id: int
    avg_score: float
    positive_ratio: float
    neutral_ratio: float
    negative_ratio: float
    topics: list
    keywords: list
    has_anomaly: bool
    anomaly_reasons: list[AnomalyReason] = field(default_factory=list)

class FeedbackAnalyzer:

    def __init__(
        self,
        session: AsyncSession,
        lexicon_path: str | Path | None = None,
    ) -> None:
        self._db = session
        self._response_repo = ResponseRepository(session)
        self._session_repo = SurveySessionRepository(session)

        self.preprocessor = TextPreprocessor()
        self.sentiment    = SentimentAnalyzer(lexicon_path)
        self.topic_modeler = TopicModeler()
        self.keyword_extractor = KeywordExtractor()

    async def analyze_session(self, session_id: int) -> AnalysisReport | None:
        responses = await self._response_repo.get_text_responses_by_session(session_id)
        numeric   = await self._response_repo.get_by_session(session_id)

        raw_texts = [r.text_value for r in responses if r.text_value]
        if not raw_texts:
            logger.info("Session %d has no text responses, skipping NLP", session_id)

            return await self._numeric_only_report(session_id, numeric)

        token_lists = self.preprocessor.preprocess_batch(raw_texts)

        sentiment_results = self.sentiment.analyze_batch(token_lists, raw_texts)

        pos = sum(1 for r in sentiment_results if r.label == "positive")
        neu = sum(1 for r in sentiment_results if r.label == "neutral")
        neg = sum(1 for r in sentiment_results if r.label == "negative")
        total = len(sentiment_results)

        pos_ratio = pos / total
        neu_ratio = neu / total
        neg_ratio = neg / total

        topics = self.topic_modeler.build_model(token_lists)

        keywords = self.keyword_extractor.extract(token_lists, raw_texts)

        avg_score = self._calc_avg_numeric(numeric)

        anomaly_reasons = await self._detect_anomalies(
            session_id, avg_score, neg_ratio
        )
        has_anomaly = len(anomaly_reasons) > 0

        result = AnalysisResult(
            session_id=session_id,
            avg_score=avg_score,
            positive_ratio=round(pos_ratio, 4),
            neutral_ratio=round(neu_ratio, 4),
            negative_ratio=round(neg_ratio, 4),
            topics_json=json.dumps(
                [{"id": t.id, "label": t.label, "keywords": t.keywords,
                  "doc_count": t.doc_count} for t in topics],
                ensure_ascii=False,
            ),
            keywords_json=json.dumps(
                [{"word": k.word, "score": k.score} for k in keywords],
                ensure_ascii=False,
            ),
            has_anomaly=has_anomaly,
            anomaly_reasons_json=json.dumps(
                [{"code": r.code, "description": r.description,
                  "value": r.value, "threshold": r.threshold}
                 for r in anomaly_reasons],
                ensure_ascii=False,
            ) if anomaly_reasons else None,
        )
        self._db.add(result)
        await self._db.flush()

        return AnalysisReport(
            session_id=session_id,
            avg_score=avg_score,
            positive_ratio=pos_ratio,
            neutral_ratio=neu_ratio,
            negative_ratio=neg_ratio,
            topics=topics,
            keywords=keywords,
            has_anomaly=has_anomaly,
            anomaly_reasons=anomaly_reasons,
        )

    async def _detect_anomalies(
        self,
        session_id: int,
        current_avg: float,
        neg_ratio: float,
    ) -> list[AnomalyReason]:
        reasons: list[AnomalyReason] = []

        if neg_ratio > settings.anomaly_negative_threshold:
            reasons.append(AnomalyReason(
                code="HIGH_NEGATIVE_RATIO",
                description="Доля негативных ответов превышает допустимый порог",
                value=round(neg_ratio, 4),
                threshold=settings.anomaly_negative_threshold,
            ))

        if current_avg is not None:
            historical = await self._get_historical_scores(session_id, n=5)
            if len(historical) >= 2:
                mean_hist = statistics.mean(historical)
                std_hist  = statistics.stdev(historical) if len(historical) > 1 else 0.5
                threshold = mean_hist - settings.anomaly_score_threshold * std_hist
                if current_avg < threshold:
                    reasons.append(AnomalyReason(
                        code="SCORE_DROP",
                        description="Средняя оценка значительно ниже исторической нормы",
                        value=round(current_avg, 4),
                        threshold=round(threshold, 4),
                    ))

        return reasons

    async def _get_historical_scores(
        self, current_session_id: int, n: int = 5
    ) -> list[float]:
        from sqlalchemy import select
        from app.models import AnalysisResult as AR, SurveySession, SurveyTemplate

        result = await self._db.execute(
            select(AR.avg_score)
            .join(SurveySession, AR.session_id == SurveySession.id)
            .join(SurveyTemplate, SurveySession.template_id == SurveyTemplate.id)
            .where(
                AR.session_id != current_session_id,
                AR.avg_score.isnot(None),
            )
            .order_by(AR.analyzed_at.desc())
            .limit(n)
        )
        return [row[0] for row in result.fetchall()]

    def _calc_avg_numeric(self, responses) -> float:
        scores = [r.numeric_value for r in responses if r.numeric_value is not None]
        return round(statistics.mean(scores), 4) if scores else 0.0

    async def _numeric_only_report(self, session_id: int, responses) -> AnalysisReport:
        avg_score = self._calc_avg_numeric(responses)
        anomaly_reasons = await self._detect_anomalies(session_id, avg_score, 0.0)
        result = AnalysisResult(
            session_id=session_id,
            avg_score=avg_score,
            positive_ratio=0.0,
            neutral_ratio=1.0,
            negative_ratio=0.0,
            has_anomaly=bool(anomaly_reasons),
        )
        self._db.add(result)
        await self._db.flush()
        return AnalysisReport(
            session_id=session_id,
            avg_score=avg_score,
            positive_ratio=0.0,
            neutral_ratio=1.0,
            negative_ratio=0.0,
            topics=[],
            keywords=[],
            has_anomaly=bool(anomaly_reasons),
            anomaly_reasons=anomaly_reasons,
        )
