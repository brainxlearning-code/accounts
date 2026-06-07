# LedgerOne — Backend

Minimal FastAPI service with **JSON-file storage**. Provides real auth (JWT) and the
multi-business foundation (Business + Membership). Storage sits behind `JsonRepo`
(`app/core/storage.py`) so it can later swap to Postgres without changing call sites.

## Run

```bash
cd brainx_accounts/backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python seed.py                      # one-time: create the demo user
uvicorn main:app --reload --port 8000
```

- API: http://localhost:8000
- Swagger: http://localhost:8000/docs
- Health: http://localhost:8000/health

JSON "tables" are created automatically under `data/` on first write.

## Demo login

```
email:    demo@ledgerone.dev
password: demo1234
```

(Until the signup page exists, use this account — or `POST /api/v1/auth/register`.)

## Endpoints (`/api/v1`)

| Method | Path | Auth | Purpose |
|--------|------|------|---------|
| POST | `/auth/register` | – | Create user, returns token + user |
| POST | `/auth/login` | – | `{email, password}` → token + user |
| GET | `/auth/me` | Bearer | Current user |
| POST | `/businesses` | Bearer | Create business (+ owner membership) |
| GET | `/businesses` | Bearer | Businesses I belong to, with `my_role` |
| GET | `/businesses/{id}` | Bearer | One business (membership required) |
| GET | `/businesses/{id}/members` | Bearer | Members + roles |

Role (`owner`/`accountant`/`manager`/`employee`/`viewer`) lives on the **Membership**,
not on the login — a user can be Owner of one business and Viewer of another.

## Data model

- **User** — `id, email, password_hash, full_name, created_at`
- **Business** — `id, legal_name, trade_name, business_type, currency, fiscal_year_start, timezone, created_by, created_at`
- **Membership** — `id, user_id, business_id, role, created_at`

## Next steps

Chart of Accounts + the double-entry journal (the ledger foundation) build on top of `Business`.
