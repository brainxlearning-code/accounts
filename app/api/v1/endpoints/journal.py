from fastapi import APIRouter, Depends, HTTPException

from app.deps import (
    get_current_user,
    journal_repo,
    require_account_editor,
    require_membership,
)
from app.models.journal import JournalEntry, JournalEntryCreate
from app.services import ledger

router = APIRouter(prefix="/businesses/{business_id}", tags=["journal"])


@router.get("/journal", response_model=list[JournalEntry])
def list_entries(business_id: str, current_user: dict = Depends(get_current_user)):
    require_membership(business_id, current_user["id"])
    rows = journal_repo.filter(lambda e: e["business_id"] == business_id)
    rows.sort(key=lambda e: e.get("created_at", ""), reverse=True)
    return rows


@router.post("/journal", response_model=JournalEntry, status_code=201)
def create_entry(
    business_id: str,
    data: JournalEntryCreate,
    current_user: dict = Depends(get_current_user),
):
    require_account_editor(business_id, current_user["id"])
    return ledger.post_entry(business_id, data)


@router.delete("/journal/{entry_id}", status_code=204)
def delete_entry(
    business_id: str,
    entry_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Delete a manual journal entry (e.g. correcting an expense). System-posted
    entries from invoices/payments cannot be deleted here."""
    require_account_editor(business_id, current_user["id"])
    entry = journal_repo.get(entry_id)
    if not entry or entry.get("business_id") != business_id:
        raise HTTPException(status_code=404, detail="Entry not found")
    if entry.get("source") != "manual":
        raise HTTPException(status_code=400, detail="Only manual entries can be deleted")
    journal_repo.delete(entry_id)


@router.get("/trial-balance")
def get_trial_balance(business_id: str, current_user: dict = Depends(get_current_user)):
    require_membership(business_id, current_user["id"])
    return ledger.trial_balance(business_id)
