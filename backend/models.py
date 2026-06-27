from datetime import datetime, timezone
from sqlalchemy import String, Float, Integer, DateTime, Enum, UniqueConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column
from database import Base
import enum


class TransactionType(str, enum.Enum):
    credit = "credit"
    debit = "debit"


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    type: Mapped[str] = mapped_column(Enum(TransactionType), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_transactions_user_created", "user_id", "created_at"),
    )


class UserStats(Base):
    """Denormalized stats per user for fast ranking queries."""

    __tablename__ = "user_stats"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    total_credits: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total_debits: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    transaction_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Tracks oldest and newest transaction for consistency scoring
    first_transaction_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_transaction_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # optimistic lock


class IdempotencyRecord(Base):
    """Cache of processed idempotency keys with their responses."""

    __tablename__ = "idempotency_records"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    response_body: Mapped[str] = mapped_column(String(2048), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
