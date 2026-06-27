import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import UserStats
from schemas import RankEntry, RankingResponse
from ranking import compute_rankings, UserMetrics, SCORING_FACTORS

router = APIRouter()


@router.get("/ranking", response_model=RankingResponse)
async def get_ranking(
    limit: int = Query(50, ge=1, le=200, description="Max entries to return"),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(UserStats))
    all_stats = result.scalars().all()

    metrics = [
        UserMetrics(
            user_id=s.user_id,
            total_credits=s.total_credits,
            total_debits=s.total_debits,
            transaction_count=s.transaction_count,
            first_transaction_at=s.first_transaction_at,
            last_transaction_at=s.last_transaction_at,
        )
        for s in all_stats
    ]

    ranked = compute_rankings(metrics)

    entries = [
        RankEntry(
            rank=i + 1,
            user_id=m.user_id,
            score=score,
            total_credits=round(m.total_credits, 2),
            total_debits=round(m.total_debits, 2),
            net_balance=round(m.total_credits - m.total_debits, 2),
            transaction_count=m.transaction_count,
            last_activity=m.last_transaction_at,
        )
        for i, (m, score) in enumerate(ranked[:limit])
    ]

    return RankingResponse(
        rankings=entries,
        total_users=len(ranked),
        scoring_factors=SCORING_FACTORS,
    )
