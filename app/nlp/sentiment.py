from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

@dataclass
class SentimentResult:
    label: str
    score: float
    ml_score: float
    lex_score: float

class SentimentAnalyzer:

    MODEL_NAME = "cointegrated/rubert-tiny2-cedr-emotion-detection"
    ML_CONF_THRESHOLD = 0.6
    W_ML_HIGH = 0.7
    W_ML_LOW  = 0.4

    POS_THRESHOLD = 0.10
    NEG_THRESHOLD = -0.10

    def __init__(self, lexicon_path: str | Path | None = None) -> None:
        self.lexicon: dict[str, float] = {}
        if lexicon_path:
            self._load_lexicon(lexicon_path)

        self._pipeline = None

    def _load_lexicon(self, path: str | Path) -> None:
        path = Path(path)
        if not path.exists():
            logger.warning("Lexicon file not found: %s", path)
            return
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    parts = line.strip().split(",")
                    if len(parts) < 4:
                        continue
                    word, _, _, sentiment = parts[0], parts[1], parts[2], parts[3]
                    if sentiment == "positive":
                        self.lexicon[word] = 1.0
                    elif sentiment == "negative":
                        self.lexicon[word] = -1.0
                    else:
                        self.lexicon[word] = 0.0
            logger.info("Loaded %d lexicon entries", len(self.lexicon))
        except Exception as e:
            logger.error("Failed to load lexicon: %s", e)

    @property
    def pipeline(self):
        if self._pipeline is None:
            try:
                from transformers import pipeline
                self._pipeline = pipeline(
                    "text-classification",
                    model=self.MODEL_NAME,
                    top_k=None,
                )
                logger.info("ruBERT-tiny2 loaded")
            except Exception as e:
                logger.error("Failed to load ruBERT pipeline: %s", e)
                self._pipeline = None
        return self._pipeline

    def analyze(self, tokens: list[str], raw_text: str) -> SentimentResult:
        lex_score = self._analyze_lexicon(tokens)
        ml_score, ml_conf = self._analyze_ml(raw_text)

        w_ml = self.W_ML_HIGH if ml_conf >= self.ML_CONF_THRESHOLD else self.W_ML_LOW
        w_lex = 1.0 - w_ml
        combined = w_ml * ml_score + w_lex * lex_score

        if combined > self.POS_THRESHOLD:
            label = "positive"
        elif combined < self.NEG_THRESHOLD:
            label = "negative"
        else:
            label = "neutral"

        return SentimentResult(
            label=label,
            score=round(combined, 4),
            ml_score=round(ml_score, 4),
            lex_score=round(lex_score, 4),
        )

    def analyze_batch(
        self, tokens_list: list[list[str]], raw_texts: list[str]
    ) -> list[SentimentResult]:
        return [
            self.analyze(tokens, raw)
            for tokens, raw in zip(tokens_list, raw_texts)
        ]

    def _analyze_lexicon(self, tokens: list[str]) -> float:
        scores = [self.lexicon[t] for t in tokens if t in self.lexicon]
        return sum(scores) / len(scores) if scores else 0.0

    def _analyze_ml(self, raw_text: str) -> tuple[float, float]:
        if not self.pipeline:
            return 0.0, 0.0
        try:
            results = self.pipeline(raw_text[:512])
            if isinstance(results, list) and results:

                if isinstance(results[0], list):
                    results = results[0]
                best = max(results, key=lambda x: x["score"])
                label = best["label"].lower()
                conf  = best["score"]
                if "pos" in label:
                    return conf, conf
                elif "neg" in label:
                    return -conf, conf
                else:
                    return 0.0, conf
        except Exception as e:
            logger.warning("ML inference failed: %s", e)
        return 0.0, 0.0
