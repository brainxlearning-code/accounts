"""Bank-statement expense importer.

Two steps:
  POST /analyze — parse rows (debits only) and suggest categories for confident cases.
  POST /commit  — post the user-reviewed rows to the ledger as expenses.

Credits are income (e.g. Nomod settlements) and are skipped — they belong to Sales.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from app.deps import (
    get_current_user,
    require_account_editor,
    require_membership,
)
from app.models.journal import JournalEntryCreate, JournalLine
from app.models.statement import (
    AnalyzeRequest,
    AnalyzeResponse,
    CommitRequest,
    CommitResponse,
)
from app.services import ledger, statement_parser

router = APIRouter(prefix="/businesses/{business_id}/statement-import", tags=["statement-import"])


@router.post("/analyze", response_model=AnalyzeResponse)
def analyze(
    business_id: str, data: AnalyzeRequest, current_user: dict = Depends(get_current_user)
):
    require_membership(business_id, current_user["id"])

    analyzed = []
    debit_count = 0
    credit_count = 0
    for row in data.rows:
        if row.debit and row.debit > 0:
            debit_count += 1
        elif row.credit and row.credit > 0:
            credit_count += 1  # income — skipped
            continue
        else:
            continue  # zero/blank line

        parsed = statement_parser.parse_description(row.description)
        suggested_id = None
        suggested_code = parsed["suggested_code"]
        if suggested_code:
            acc = ledger.resolve_account(business_id, suggested_code)
            suggested_id = acc["id"] if acc else None
            if not acc:
                suggested_code = None  # account not in this business's CoA

        analyzed.append(
            {
                "date": row.date,
                "description": statement_parser._clean(row.description),
                "amount_minor": round(row.debit * 100),
                "kind": parsed["kind"],
                "vendor": parsed["vendor"],
                "vendor_key": parsed["vendor_key"],
                "method": parsed["method"],
                "reference": row.reference,
                "suggested_account_id": suggested_id,
                "suggested_account_code": suggested_code,
            }
        )

    return {"rows": analyzed, "debit_count": debit_count, "credit_count": credit_count}


@router.post("/commit", response_model=CommitResponse)
def commit(
    business_id: str, data: CommitRequest, current_user: dict = Depends(get_current_user)
):
    require_account_editor(business_id, current_user["id"])

    created = 0
    failed = []
    for i, row in enumerate(data.rows):
        try:
            if row.amount_minor <= 0:
                raise ValueError("amount must be positive")
            entry = JournalEntryCreate(
                date=(row.date and f"{row.date}T00:00:00Z") or None,
                memo=row.memo or row.vendor or None,
                source="import",
                meta={
                    "kind": "expense",
                    "vendor": row.vendor,
                    "payment_method": row.method,
                    "tax_minor": 0,
                    "deductible": True,
                    "import_source": "bank_statement",
                },
                lines=[
                    JournalLine(account_id=row.account_id, debit_minor=row.amount_minor),
                    JournalLine(account_id=row.pay_from_id, credit_minor=row.amount_minor),
                ],
            )
            ledger.post_entry(business_id, entry)
            created += 1
        except Exception as e:  # noqa: BLE001 — record the row and keep going
            failed.append({"row": i, "error": str(e)})

    return {"created": created, "failed": failed}
