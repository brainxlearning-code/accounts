"""Seed demo data so the app is usable without a signup page yet.

Run after install:  python seed.py
Idempotent — safe to re-run; it skips anything that already exists.

    email:    demo@ledgerone.dev
    password: demo1234

Also seeds two businesses for the demo owner — one in India, one in Dubai.
"""

from app.core import security
from app.deps import businesses_repo, memberships_repo, users_repo
from app.models.business import BusinessCreate, TaxIds, new_business_record
from app.models.membership import Role, new_membership_record
from app.models.user import UserCreate, new_user_record
from app.services.coa_service import seed_default_coa

DEMO_EMAIL = "demo@ledgerone.dev"
DEMO_PASSWORD = "demo1234"

# Region sample businesses for the demo owner.
SEED_BUSINESSES = [
    BusinessCreate(
        legal_name="BrainX India Pvt Ltd",
        trade_name="BrainX India",
        business_type="pvt_ltd",
        industry="EdTech",
        country="IN",
        currency="INR",
        fiscal_year_start="04-01",  # India FY: April–March
        timezone="Asia/Kolkata",
        website="https://brainx.in",
        email="accounts@brainx.in",
        phone="+91 80 4000 0000",
        address="Koramangala, Bengaluru, Karnataka, India",
        tax_ids=TaxIds(gst="29ABCDE1234F1Z5", pan="ABCDE1234F"),
    ),
    BusinessCreate(
        legal_name="BrainX FZ-LLC",
        trade_name="BrainX Dubai",
        business_type="llc",
        industry="EdTech",
        country="AE",
        currency="AED",
        fiscal_year_start="01-01",  # UAE: calendar year
        timezone="Asia/Dubai",
        website="https://brainx.ae",
        email="accounts@brainx.ae",
        phone="+971 4 000 0000",
        address="Dubai Internet City, Dubai, UAE",
        tax_ids=TaxIds(vat="100123456700003"),  # UAE TRN
    ),
]


def seed_user() -> dict:
    existing = users_repo.find(lambda u: u["email"] == DEMO_EMAIL)
    if existing:
        print(f"Demo user already exists: {DEMO_EMAIL}")
        return existing
    record = new_user_record(
        UserCreate(email=DEMO_EMAIL, password=DEMO_PASSWORD, full_name="Demo Owner"),
        security.get_password_hash(DEMO_PASSWORD),
    )
    users_repo.add(record)
    print(f"Seeded demo user: {DEMO_EMAIL} / {DEMO_PASSWORD}")
    return record


def seed_businesses(owner_id: str) -> None:
    for data in SEED_BUSINESSES:
        existing = businesses_repo.find(lambda b: b["legal_name"] == data.legal_name)
        if existing:
            # Backfill country on records created before the field existed.
            if not existing.get("country") and data.country:
                businesses_repo.update(existing["id"], {"country": data.country})
                print(f"Backfilled country={data.country} on {data.legal_name}")
            else:
                print(f"Business already exists: {data.legal_name}")
            # Ensure its chart of accounts is seeded (idempotent).
            n = seed_default_coa(existing["id"], data.country, data.business_type.value)
            if n:
                print(f"  + seeded {n} accounts for {data.legal_name}")
            continue
        record = new_business_record(data, created_by=owner_id)
        businesses_repo.add(record)
        memberships_repo.add(new_membership_record(owner_id, record["id"], Role.owner))
        n = seed_default_coa(record["id"], data.country, data.business_type.value)
        print(f"Seeded business: {data.legal_name} ({data.currency}, {data.timezone}) + {n} accounts")


def main() -> None:
    from app.core.config import settings

    if settings.DATABASE_URL:
        from app.core.db import init_db

        init_db()
    user = seed_user()
    seed_businesses(user["id"])


if __name__ == "__main__":
    main()
