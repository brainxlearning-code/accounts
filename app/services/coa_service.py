"""Chart-of-Accounts seeding from templates."""

from app.core.coa_templates import build_default_accounts
from app.deps import accounts_repo
from app.models.account import AccountCreate, new_account_record


def seed_default_coa(
    business_id: str, country: str | None = None, business_type: str | None = None
) -> int:
    """Seed the default CoA for a business if it has none. Returns count created.

    Templates are sorted by code, so parents (e.g. 2100) are inserted before their
    children (2110), letting us resolve parent_code -> parent_id in one pass.
    """
    if accounts_repo.filter(lambda a: a["business_id"] == business_id):
        return 0  # already has accounts — don't duplicate

    code_to_id: dict[str, str] = {}
    created = 0
    for t in build_default_accounts(country, business_type):
        parent_code = t.get("parent_code")
        parent_id = code_to_id.get(parent_code) if parent_code else None
        data = AccountCreate(
            code=t["code"],
            name=t["name"],
            type=t["type"],
            parent_id=parent_id,
            tags=t.get("tags", []),
        )
        record = new_account_record(data, business_id)
        accounts_repo.add(record)
        code_to_id[t["code"]] = record["id"]
        created += 1
    return created
