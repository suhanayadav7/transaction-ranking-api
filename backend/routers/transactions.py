import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Header, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from database import get_db
from models import Transaction, UserStats, IdempotencyRecord
from schemas import TransactionRequest, TransactionResponse
from rate_limiter import rate_limiter

router = APIRouter()


async def _get_or_create_stats(session: AsyncSession, user_id: str) -> UserStats:
    result = await session.execute(select(UserStats).where(UserStats.user_id == user_id))
    stats = result.scalar_one_or_none()
    if stats is None:
        stats = UserStats(user_id=user_id)
        session.add(stats)
        await session.flush()
    return stats


@router.post("/transaction", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED)
async def create_transaction(
    body: TransactionRequest,
    response: Response,
    x_idempotency_key: str | None = Header(None, alias="X-Idempotency-Key"),
    db: AsyncSession = Depends(get_db),
):
    # Resolve idempotency key: prefer header, then body field, then auto-generate
    idem_key = x_idempotency_key or body.idempotency_key or str(uuid.uuid4())

    # --- Check cached idempotency record ---
    existing = await db.get(IdempotencyRecord, idem_key)
    if existing is not None:
        response.status_code = existing.status_code
        return Response(
            content=existing.response_body,
            status_code=existing.status_code,
            media_type="application/json",
        )

    # --- Rate limit ---
    allowed, remaining = await rate_limiter.check(body.user_id)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded: max {rate_limiter._max} transactions per hour per user.",
        )
    response.headers["X-RateLimit-Remaining"] = str(remaining)

    # --- Persist transaction + update stats atomically ---
    tx = Transaction(
        idempotency_key=idem_key,
        user_id=body.user_id,
        amount=body.amount,
        type=body.type,
        description=body.description,
        created_at=datetime.now(timezone.utc),
    )
    db.add(tx)

    try:
        await db.flush()  # get tx.id; raises IntegrityError on duplicate key
    except IntegrityError:
        await db.rollback()
        # Race: another request with same key committed first — return its record
        result = await db.execute(
            select(Transaction).where(Transaction.idempotency_key == idem_key)
        )
        tx = result.scalar_one()
        cached = await db.get(IdempotencyRecord, idem_key)
        if cached:
            return Response(content=cached.response_body, status_code=200, media_type="application/json")
        # Fallback: build response from the committed tx
        return TransactionResponse.model_validate(tx)

    # Update denormalised stats (SELECT FOR UPDATE is emulated via version bump)
    stats = await _get_or_create_stats(db, body.user_id)
    now = datetime.now(timezone.utc)

    if body.type == "credit":
        stats.total_credits += body.amount
    else:
        stats.total_debits += body.amount

    stats.transaction_count += 1
    stats.last_transaction_at = now
    if stats.first_transaction_at is None:
        stats.first_transaction_at = now
    stats.version += 1

    # Cache the response for future duplicate requests
    tx_response = TransactionResponse.model_validate(tx)
    record = IdempotencyRecord(
        key=idem_key,
        status_code=201,
        response_body=tx_response.model_dump_json(),
    )
    db.add(record)

    await db.commit()
    return tx_response
