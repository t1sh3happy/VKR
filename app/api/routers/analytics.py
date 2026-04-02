from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.api.deps import get_current_user
from app.db.session import get_async_session
from app.models import User, AnalysisResult, SurveySession, SurveyTemplate

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

@router.get("/sessions/{session_id}")
async def get_session_analysis(
    session_id: int,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    result = await session.execute(
        select(AnalysisResult)
        .join(SurveySession)
        .join(SurveyTemplate)
        .where(
            AnalysisResult.session_id == session_id,
            SurveyTemplate.team_id == current_user.team_id,
        )
    )
    analysis = result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Анализ не найден")

    import json
    return {
        "session_id": analysis.session_id,
        "avg_score": analysis.avg_score,
        "positive_ratio": analysis.positive_ratio,
        "neutral_ratio": analysis.neutral_ratio,
        "negative_ratio": analysis.negative_ratio,
        "topics": json.loads(analysis.topics_json) if analysis.topics_json else [],
        "keywords": json.loads(analysis.keywords_json) if analysis.keywords_json else [],
        "has_anomaly": analysis.has_anomaly,
        "anomaly_reasons": json.loads(analysis.anomaly_reasons_json)
            if analysis.anomaly_reasons_json else [],
        "analyzed_at": analysis.analyzed_at,
    }

@router.get("/team/latest")
async def get_team_latest_analysis(
    limit: int = 10,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    import json
    result = await session.execute(
        select(AnalysisResult)
        .join(SurveySession)
        .join(SurveyTemplate)
        .where(SurveyTemplate.team_id == current_user.team_id)
        .order_by(AnalysisResult.analyzed_at.desc())
        .limit(limit)
    )
    analyses = result.scalars().all()
    return [
        {
            "session_id": a.session_id,
            "avg_score": a.avg_score,
            "positive_ratio": a.positive_ratio,
            "negative_ratio": a.negative_ratio,
            "has_anomaly": a.has_anomaly,
            "analyzed_at": a.analyzed_at,
        }
        for a in analyses
    ]
