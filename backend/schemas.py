import re
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator


USER_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{3,50}$")

MAX_AMOUNT = 1_000_000.0
MIN_AMOUNT = 0.01


class TransactionRequest(BaseModel):
    user_id: str = Field(..., description="Alphanumeric user identifier (3–50 chars)")
    amount: float = Field(..., description=f"Positive amount between {MIN_AMOUNT} and {MAX_AMOUNT}")
    type: Literal["credit", "debit"]
    description: str | None = Field(None, max_length=255)
    idempotency_key: str | None = Field(
        None,
        max_length=128,
        description="Optional client-supplied key to prevent duplicate processing",
    )

    @field_validator("user_id")
    @classmethod
    def validate_user_id(cls, v: str) -> str:
        if not USER_ID_RE.match(v):
            raise ValueError("user_id must be 3–50 alphanumeric characters (underscores and hyphens allowed)")
        return v

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, v: float) -> float:
        if v < MIN_AMOUNT:
            raise ValueError(f"amount must be at least {MIN_AMOUNT}")
        if v > MAX_AMOUNT:
            raise ValueError(f"amount cannot exceed {MAX_AMOUNT}")
        # Guard against floating point abuse (max 2 decimal places)
        rounded = round(v, 2)
        if abs(rounded - v) > 1e-9:
            raise ValueError("amount may have at most 2 decimal places")
        return rounded


class TransactionResponse(BaseModel):
    id: int
    idempotency_key: str
    user_id: str
    amount: float
    type: str
    description: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class UserSummaryResponse(BaseModel):
    user_id: str
    total_credits: float
    total_debits: float
    net_balance: float
    transaction_count: int
    last_activity: datetime | None
    rank: int | None


class RankEntry(BaseModel):
    rank: int
    user_id: str
    score: float
    total_credits: float
    total_debits: float
    net_balance: float
    transaction_count: int
    last_activity: datetime | None


class RankingResponse(BaseModel):
    rankings: list[RankEntry]
    total_users: int
    scoring_factors: dict[str, str]
