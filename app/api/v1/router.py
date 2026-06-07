from fastapi import APIRouter

from app.api.v1.endpoints import (
    accounts,
    auth,
    businesses,
    customers,
    invoices,
    journal,
    nomod,
    receipts,
    reports,
    statement_import,
)

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(businesses.router, prefix="/businesses", tags=["businesses"])
# These routers carry their own /businesses/{business_id}/... prefixes.
api_router.include_router(accounts.router)
api_router.include_router(customers.router)
api_router.include_router(invoices.router)
api_router.include_router(journal.router)
api_router.include_router(nomod.router)
api_router.include_router(receipts.router)
api_router.include_router(reports.router)
api_router.include_router(statement_import.router)
