import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import UserStats
from schemas import UserSummaryResponse
from ranking import compute_rankings, UserMetrics

router = APIRouter()


@router.get("/summary/{user_id}", response_model=UserSummaryResponse)
async def get_summary(user_id: str, db: AsyncSession = Depends(get_db)):
    stats = await db.get(UserStats, user_id)
    if stats is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No transactions found for user '{user_id}'.",
        )

    # Compute rank by fetching all users (acceptable for small–medium datasets)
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
    rank = next((i + 1 for i, (m, _) in enumerate(ranked) if m.user_id == user_id), None)

    return UserSummaryResponse(
        user_id=stats.user_id,
        total_credits=round(stats.total_credits, 2),
        total_debits=round(stats.total_debits, 2),
        net_balance=round(stats.total_credits - stats.total_debits, 2),
        transaction_count=stats.transaction_count,
        last_activity=stats.last_transaction_at,
        rank=rank,
    )
