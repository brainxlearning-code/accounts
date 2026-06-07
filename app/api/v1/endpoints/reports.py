"""Financial statement endpoints (read-only, computed from the journal)."""

from typing import Optional

from fastapi import APIRouter, Depends

from app.deps import get_current_user, require_membership
from app.services import reports

router = APIRouter(prefix="/businesses/{business_id}/reports", tags=["reports"])


@router.get("/dashboard")
def dashboard(business_id: str, current_user: dict = Depends(get_current_user)):
    require_membership(business_id, current_user["id"])
    return reports.dashboard(business_id)


@router.get("/profit-loss")
def profit_loss(
    business_id: str,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    current_user: dict = Depends(get_current_user),
):
    require_membership(business_id, current_user["id"])
    return reports.profit_loss(business_id, date_from, date_to)


@router.get("/balance-sheet")
def balance_sheet(
    business_id: str,
    as_of: Optional[str] = None,
    current_user: dict = Depends(get_current_user),
):
    require_membership(business_id, current_user["id"])
    return reports.balance_sheet(business_id, as_of)


@router.get("/cash-flow")
def cash_flow(
    business_id: str,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    current_user: dict = Depends(get_current_user),
):
    require_membership(business_id, current_user["id"])
    return reports.cash_flow(business_id, date_from, date_to)
