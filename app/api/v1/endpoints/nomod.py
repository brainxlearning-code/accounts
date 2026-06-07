"""Nomod payment-gateway integration endpoints.

Phase 1: connect (store API key + account mapping), check status, and pull sales on
demand via "Sync now". CSV import and webhooks reuse `sales_ingest.ingest` in later phases.
"""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from app.deps import (
    businesses_repo,
    get_current_user,
    nomod_repo,
    payments_repo,
    require_membership,
    require_owner,
)
from app.models.nomod import (
    NomodConnect,
    NomodConnection,
    SalePayment,
    new_connection_record,
)
from app.services import nomod_provider, sales_ingest

router = APIRouter(prefix="/businesses/{business_id}/nomod", tags=["nomod"])


@router.get("/status", response_model=Optional[NomodConnection])
def get_status(business_id: str, current_user: dict = Depends(get_current_user)):
    """Return the connection (without the API key), or null if not connected."""
    require_membership(business_id, current_user["id"])
    return nomod_repo.get(business_id)


@router.post("/connect", response_model=NomodConnection)
def connect(
    business_id: str, data: NomodConnect, current_user: dict = Depends(get_current_user)
):
    require_owner(business_id, current_user["id"])
    if not businesses_repo.get(business_id):
        raise HTTPException(status_code=404, detail="Business not found")
    existing = nomod_repo.get(business_id)
    record = new_connection_record(data, business_id, existing)
    if existing:
        nomod_repo.update(business_id, record)
    else:
        nomod_repo.add(record)
    return nomod_repo.get(business_id)


@router.post("/sync")
def sync(business_id: str, current_user: dict = Depends(get_current_user)):
    """Pull new transactions from Nomod and post them to the ledger."""
    require_owner(business_id, current_user["id"])
    conn = nomod_repo.get(business_id)
    if not conn:
        raise HTTPException(status_code=400, detail="Nomod is not connected for this business")

    try:
        raw = nomod_provider.fetch_transactions(
            conn["api_key"], api_base=conn.get("api_base"), since=conn.get("cursor")
        )
    except RuntimeError as e:
        nomod_repo.update(business_id, {"status": "error", "last_error": str(e)})
        raise HTTPException(status_code=502, detail=str(e))

    normalized = [nomod_provider.normalize(r) for r in raw]
    result = sales_ingest.ingest(conn, normalized)

    now = datetime.now(timezone.utc).isoformat()
    cursor = max(
        (n["occurred_at"] for n in normalized if n.get("occurred_at")),
        default=conn.get("cursor"),
    )
    nomod_repo.update(
        business_id,
        {"status": "connected", "last_error": None, "last_synced_at": now, "cursor": cursor},
    )
    return {"synced_at": now, **result}


@router.get("/payments", response_model=list[SalePayment])
def list_payments(business_id: str, current_user: dict = Depends(get_current_user)):
    require_membership(business_id, current_user["id"])
    rows = payments_repo.filter(lambda p: p["business_id"] == business_id)
    rows.sort(key=lambda p: p.get("occurred_at") or "", reverse=True)
    return rows
