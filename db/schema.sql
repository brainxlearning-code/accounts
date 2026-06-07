-- ============================================================================
-- LedgerOne (brainx_accounts) — proposed relational schema
-- ----------------------------------------------------------------------------
-- Target structure to replace the current single JSONB `records(collection,id,data)`
-- store. Design before implementation — review, then we migrate + swap the CRUD.
--
-- Conventions
--   * Money is stored as integer MINOR units (cents/fils) → BIGINT (matches the
--     existing *_minor convention; never use floats for money).
--   * Primary keys are UUID (gen_random_uuid via pgcrypto); existing app ids are
--     already uuid4 strings, so data migrates 1:1.
--   * Every business-scoped row carries business_id (multi-tenant filter key).
--   * Enums are TEXT + CHECK (easy to extend without ALTER TYPE migrations).
--   * Timestamps are timestamptz default now().
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;   -- gen_random_uuid()

-- ── Users ───────────────────────────────────────────────────────────────────
CREATE TABLE users (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email         text NOT NULL,
    password_hash text NOT NULL,
    full_name     text NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX users_email_key ON users (lower(email));

-- ── Businesses ──────────────────────────────────────────────────────────────
CREATE TABLE businesses (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    legal_name        text NOT NULL,
    trade_name        text,
    business_type     text NOT NULL DEFAULT 'sole_prop'
                          CHECK (business_type IN ('sole_prop','llc','pvt_ltd','partnership','other')),
    industry          text,
    country           text,                 -- ISO code: IN, AE, US
    currency          char(3) NOT NULL DEFAULT 'USD',
    fiscal_year_start text NOT NULL DEFAULT '01-01',   -- MM-DD
    timezone          text NOT NULL DEFAULT 'UTC',
    logo_url          text,
    website           text,
    email             text,
    phone             text,
    address           text,
    tax_ids           jsonb NOT NULL DEFAULT '{}'::jsonb,  -- {gst,vat,ein,pan} — sparse
    status            text NOT NULL DEFAULT 'active' CHECK (status IN ('active','archived')),
    archived_at       timestamptz,
    created_by        uuid NOT NULL REFERENCES users (id),
    created_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX businesses_created_by_idx ON businesses (created_by);

-- ── Memberships (user ↔ business, with role) ─────────────────────────────────
CREATE TABLE memberships (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     uuid NOT NULL REFERENCES users (id)       ON DELETE CASCADE,
    business_id uuid NOT NULL REFERENCES businesses (id)  ON DELETE CASCADE,
    role        text NOT NULL CHECK (role IN ('owner','accountant','manager','employee','viewer')),
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (user_id, business_id)          -- one membership per user per business
);
CREATE INDEX memberships_business_idx ON memberships (business_id);

-- ── Chart of Accounts ────────────────────────────────────────────────────────
CREATE TABLE accounts (
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id           uuid NOT NULL REFERENCES businesses (id) ON DELETE CASCADE,
    code                  text NOT NULL,
    name                  text NOT NULL,
    type                  text NOT NULL
                              CHECK (type IN ('asset','liability','equity','income','expense','cogs')),
    parent_id             uuid REFERENCES accounts (id) ON DELETE SET NULL,
    tags                  text[] NOT NULL DEFAULT '{}',
    opening_balance_minor bigint NOT NULL DEFAULT 0,
    is_active             boolean NOT NULL DEFAULT true,
    created_at            timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, code)             -- account code unique within a business
);
CREATE INDEX accounts_business_idx ON accounts (business_id);

-- ── Customers (AR parties) ────────────────────────────────────────────────────
CREATE TABLE customers (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id        uuid NOT NULL REFERENCES businesses (id) ON DELETE CASCADE,
    name               text NOT NULL,
    email              text,
    phone              text,
    tax_id             text,
    billing_address    text,
    payment_terms_days int NOT NULL DEFAULT 30,
    created_at         timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX customers_business_idx ON customers (business_id);

-- ── Journal entries (double-entry ledger header) ─────────────────────────────
CREATE TABLE journal_entries (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id uuid NOT NULL REFERENCES businesses (id) ON DELETE CASCADE,
    entry_date  date NOT NULL,
    memo        text,
    source      text NOT NULL DEFAULT 'manual'
                    CHECK (source IN ('manual','invoice','payment','void')),
    source_id   uuid,                         -- loose ref (e.g. invoice id); polymorphic, no FK
    meta        jsonb,                        -- expense vendor, payment_method, tax_minor, deductible, receipt_url
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX journal_entries_business_date_idx ON journal_entries (business_id, entry_date DESC);
CREATE INDEX journal_entries_source_idx        ON journal_entries (source, source_id);

-- ── Journal lines (the debits/credits) ───────────────────────────────────────
CREATE TABLE journal_lines (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    entry_id     uuid NOT NULL REFERENCES journal_entries (id) ON DELETE CASCADE,
    account_id   uuid NOT NULL REFERENCES accounts (id),
    debit_minor  bigint NOT NULL DEFAULT 0 CHECK (debit_minor  >= 0),
    credit_minor bigint NOT NULL DEFAULT 0 CHECK (credit_minor >= 0),
    -- exactly one side must be non-zero
    CHECK ((debit_minor = 0) <> (credit_minor = 0))
);
CREATE INDEX journal_lines_entry_idx   ON journal_lines (entry_id);
CREATE INDEX journal_lines_account_idx ON journal_lines (account_id);
-- NOTE: per-entry balance (Σdebits = Σcredits) is enforced in the app today and
-- can additionally be guarded by a deferred constraint trigger (see plan §4).

-- ── Invoices (AR documents) ──────────────────────────────────────────────────
CREATE TABLE invoices (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id       uuid NOT NULL REFERENCES businesses (id) ON DELETE CASCADE,
    number            text NOT NULL,                       -- INV-0001
    customer_id       uuid NOT NULL REFERENCES customers (id),
    issue_date        date NOT NULL,
    due_date          date,
    currency          char(3) NOT NULL,
    subtotal_minor    bigint NOT NULL DEFAULT 0,
    tax_minor         bigint NOT NULL DEFAULT 0,
    total_minor       bigint NOT NULL DEFAULT 0,
    amount_paid_minor bigint NOT NULL DEFAULT 0,
    status            text NOT NULL DEFAULT 'draft'
                          CHECK (status IN ('draft','sent','partial','paid','void')),
    notes             text,
    journal_entry_id  uuid REFERENCES journal_entries (id) ON DELETE SET NULL,
    created_at        timestamptz NOT NULL DEFAULT now(),
    UNIQUE (business_id, number)
);
CREATE INDEX invoices_business_status_idx ON invoices (business_id, status);
CREATE INDEX invoices_customer_idx        ON invoices (customer_id);

-- ── Invoice lines (child of invoices) ────────────────────────────────────────
CREATE TABLE invoice_lines (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    invoice_id        uuid NOT NULL REFERENCES invoices (id) ON DELETE CASCADE,
    line_no           int  NOT NULL,                       -- display order
    description       text NOT NULL DEFAULT '',
    quantity          numeric(14,4) NOT NULL DEFAULT 1,
    unit_price_minor  bigint NOT NULL DEFAULT 0,
    tax_rate          numeric(6,3) NOT NULL DEFAULT 0,     -- percent, e.g. 18.000
    amount_minor      bigint NOT NULL DEFAULT 0,           -- round(quantity * unit_price_minor)
    tax_amount_minor  bigint NOT NULL DEFAULT 0,
    UNIQUE (invoice_id, line_no)
);
CREATE INDEX invoice_lines_invoice_idx ON invoice_lines (invoice_id);

-- ── Per-business invoice numbering counter (replaces JSON max-scan) ───────────
CREATE TABLE invoice_counters (
    business_id uuid PRIMARY KEY REFERENCES businesses (id) ON DELETE CASCADE,
    next_seq    int NOT NULL DEFAULT 1
);

-- ============================================================================
-- OPTIONAL / NEXT-PHASE (not in the app today — proposed for clean growth)
-- ============================================================================

-- Payments: today partial payment history is collapsed into invoices.amount_paid.
-- A dedicated table gives a real payment ledger (multiple payments per invoice).
-- CREATE TABLE payments (
--     id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
--     business_id      uuid NOT NULL REFERENCES businesses (id) ON DELETE CASCADE,
--     invoice_id       uuid REFERENCES invoices (id) ON DELETE SET NULL,
--     amount_minor     bigint NOT NULL,
--     method           text,                 -- cash | card | bank | upi | cheque
--     paid_at          date NOT NULL,
--     journal_entry_id uuid REFERENCES journal_entries (id) ON DELETE SET NULL,
--     created_at       timestamptz NOT NULL DEFAULT now()
-- );

-- Attachments: today receipt URLs live in journal_entries.meta.receipt_url.
-- A table lets any record carry files (receipts, contracts, logos).
-- CREATE TABLE attachments (
--     id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
--     business_id uuid NOT NULL REFERENCES businesses (id) ON DELETE CASCADE,
--     entity_type text NOT NULL,             -- 'journal_entry' | 'invoice' | ...
--     entity_id   uuid NOT NULL,
--     url         text NOT NULL,             -- Bunny CDN url
--     filename    text,
--     uploaded_by uuid REFERENCES users (id),
--     created_at  timestamptz NOT NULL DEFAULT now()
-- );

-- ============================================================================
-- DERIVED REPORTING (views) — balances are never stored, always computed
-- ============================================================================

-- Live account balance = opening + signed posted activity (debit-normal types
-- increase with debits; credit-normal with credits).
CREATE VIEW account_balances AS
SELECT
    a.id          AS account_id,
    a.business_id,
    a.opening_balance_minor
      + COALESCE(SUM(
          CASE WHEN a.type IN ('asset','expense','cogs')
               THEN jl.debit_minor - jl.credit_minor          -- debit-normal
               ELSE jl.credit_minor - jl.debit_minor          -- credit-normal
          END), 0) AS balance_minor
FROM accounts a
LEFT JOIN journal_lines    jl ON jl.account_id = a.id
LEFT JOIN journal_entries  je ON je.id = jl.entry_id
GROUP BY a.id;
