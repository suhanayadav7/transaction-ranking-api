# Transaction Ranking API

A backend service that processes financial transactions and ranks users using a fair, multi-factor scoring algorithm. Includes a live frontend to demonstrate all three APIs.

---

## Project Structure

```
bfai-assignment/
├── backend/
│   ├── main.py              # FastAPI app entry point
│   ├── database.py          # Async SQLAlchemy engine + session factory
│   ├── models.py            # ORM models (Transaction, UserStats, IdempotencyRecord)
│   ├── schemas.py           # Pydantic request/response schemas with validation
│   ├── ranking.py           # Multi-factor ranking engine
│   ├── rate_limiter.py      # Sliding-window in-memory rate limiter
│   ├── requirements.txt
│   └── routers/
│       ├── transactions.py  # POST /transaction
│       ├── summary.py       # GET /summary/:userId
│       └── ranking.py       # GET /ranking
└── frontend/
    ├── index.html
    ├── style.css
    └── app.js
```

---

## How to Run

### Backend

```bash
# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r backend/requirements.txt

# Start the API server (from project root)
cd backend
uvicorn main:app --reload --port 8000
```

API will be available at `http://localhost:8000`  
Interactive docs: `http://localhost:8000/docs`

### Frontend

Open a new terminal tab and serve the frontend:

```bash
cd frontend
python3 -m http.server 3000
```

Then open `http://localhost:3000` in your browser.

---

## API Reference

### `POST /transaction`

Submit a credit or debit transaction.

**Request body:**
```json
{
  "user_id": "alice_01",
  "amount": 500.00,
  "type": "credit",
  "description": "Monthly salary",
  "idempotency_key": "optional-client-key"
}
```

You can also pass the idempotency key as an HTTP header: `X-Idempotency-Key: <key>`.  
If omitted, a UUID is auto-generated.

**Validations:**
- `user_id`: 3–50 alphanumeric characters (underscores and hyphens allowed)
- `amount`: 0.01 – 1,000,000; max 2 decimal places
- `type`: must be `"credit"` or `"debit"`
- `description`: optional, max 255 characters

**Response (201):**
```json
{
  "id": 1,
  "idempotency_key": "...",
  "user_id": "alice_01",
  "amount": 500.00,
  "type": "credit",
  "description": "Monthly salary",
  "created_at": "2026-06-25T12:00:00Z"
}
```

---

### `GET /summary/:userId`

Returns aggregated stats and current rank for a specific user.

**Response (200):**
```json
{
  "user_id": "alice_01",
  "total_credits": 600.00,
  "total_debits": 50.00,
  "net_balance": 550.00,
  "transaction_count": 3,
  "last_activity": "2026-06-25T12:00:00Z",
  "rank": 1
}
```

Returns `404` if the user has no transactions.

---

### `GET /ranking`

Returns a leaderboard of all users sorted by score.

**Query params:**
- `limit` (default: 50, max: 200)

**Response (200):**
```json
{
  "rankings": [
    {
      "rank": 1,
      "user_id": "alice_01",
      "score": 0.599997,
      "total_credits": 600.00,
      "total_debits": 50.00,
      "net_balance": 550.00,
      "transaction_count": 3,
      "last_activity": "2026-06-25T12:00:00Z"
    }
  ],
  "total_users": 3,
  "scoring_factors": { ... }
}
```

---

## How Ranking Is Calculated

The score is a weighted sum of four normalised factors:

```
score = 0.40 * norm(total_credits)
      + 0.30 * norm(min(transaction_count, 500))
      + 0.20 * recency_score
      + 0.10 * consistency_score
```

| Factor | Weight | Description |
|---|---|---|
| **Total credits** | 40% | Normalised (min-max) across all users. Measures economic throughput. |
| **Transaction count** | 30% | Normalised, **capped at 500** to prevent score-stuffing with micro-transactions. |
| **Recency** | 20% | Exponential decay: `e^(-ln(2) * days_since_last_tx / 30)`. Halves every 30 days of inactivity. |
| **Consistency** | 10% | Ratio of time span (first → last tx) to 30 days, capped at 1.0. Rewards sustained activity over bursty one-session spam. |

### Abuse/manipulation prevention

- **Rate limit**: max 20 transactions per user per hour (sliding window)
- **Amount cap**: transactions must be 0.01 – 1,000,000
- **Activity cap**: transaction count contribution is capped at 500
- **Consistency scoring**: burst-submitting many transactions in one session scores no better than a single transaction, because the time span between first and last transaction remains near zero

---

## How Duplicate Requests Are Prevented

Every request uses an **idempotency key** (UUID by default, or client-supplied via `X-Idempotency-Key` header or body field).

Flow:
1. On receipt, check the `idempotency_records` table for the key.
2. If found → return the **cached response** immediately, no double processing.
3. If not found → process the transaction, write it to the DB, then store the serialised response in `idempotency_records`.
4. If two requests with the same key race simultaneously → one will hit a `UNIQUE` constraint on the `transactions.idempotency_key` column and get the committed record instead of inserting a duplicate.

---

## Database Schema

**SQLite** (via async SQLAlchemy + aiosqlite). Three tables:

```
transactions
  id               INTEGER PK
  idempotency_key  TEXT UNIQUE NOT NULL       ← race-condition guard
  user_id          TEXT NOT NULL (indexed)
  amount           REAL NOT NULL
  type             TEXT ('credit' | 'debit')
  description      TEXT
  created_at       DATETIME

user_stats                                    ← denormalized for fast ranking
  user_id              TEXT PK
  total_credits        REAL
  total_debits         REAL
  transaction_count    INTEGER
  first_transaction_at DATETIME
  last_transaction_at  DATETIME
  version              INTEGER                ← optimistic lock counter

idempotency_records
  key           TEXT PK
  status_code   INTEGER
  response_body TEXT
  created_at    DATETIME
```

`user_stats` is updated atomically within the same DB transaction as each `Transaction` insert. A `version` field acts as an optimistic lock counter — if two concurrent writes collide at the DB level, SQLite's serialised writer model ensures only one proceeds; the other retries via the idempotency cache.

---

## Assumptions and Trade-offs

- **SQLite** is used for zero-setup simplicity. For production, swap `DATABASE_URL` for PostgreSQL (the code uses standard async SQLAlchemy and is compatible).
- The **rate limiter is in-memory** (per process). In a multi-worker deployment, use a Redis-backed atomic counter instead.
- **Ranking is computed on every `/ranking` call** by loading all `user_stats` rows. For large datasets, pre-compute and cache the ranked list on a schedule.
- `user_stats` is a denormalised read-optimisation. If it ever drifts from `transactions`, a re-aggregation job can rebuild it.
