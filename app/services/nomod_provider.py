"""Nomod payment-gateway adapter.

This is the ONLY Nomod-specific code: fetch raw transactions over the Nomod REST API
and `normalize()` them into our internal shape. CSV import and webhooks (later phases)
reuse `normalize()` so the ingestion core never learns Nomod's field names.

Field mapping below is best-effort against Nomod's documented transaction fields — when
a real payload is available, adjust `normalize()` only; nothing else changes.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

# No third-party HTTP client is in requirements, so we use the stdlib.
DEFAULT_API_BASE = "https://api.nomod.com/v1"


def _to_minor(value) -> int:
    """Nomod returns major-unit decimals (e.g. 42.50). Convert to integer minor units."""
    if value is None or value == "":
        return 0
    return round(float(value) * 100)


def normalize(raw: dict) -> dict:
    """Map one raw Nomod transaction to our internal fields (sans ids/timestamps)."""
    gross = _to_minor(raw.get("amount") if raw.get("amount") is not None else raw.get("total"))
    fee = _to_minor(raw.get("fee") if raw.get("fee") is not None else raw.get("processing_fee"))
    tax = _to_minor(raw.get("tax") if raw.get("tax") is not None else raw.get("vat"))
    net_raw = raw.get("net")
    net = _to_minor(net_raw) if net_raw is not None else gross - fee

    customer = raw.get("customer")
    if isinstance(customer, dict):
        customer_ref = customer.get("name") or customer.get("email")
    elif customer:
        customer_ref = str(customer)
    else:
        customer_ref = raw.get("customer_name") or raw.get("customer_email")

    return {
        "external_id": str(
            raw.get("id") or raw.get("transaction_id") or raw.get("reference") or ""
        ),
        "gross_minor": gross,
        "fee_minor": fee,
        "tax_minor": tax,
        "net_minor": net,
        "currency": (raw.get("currency") or "USD").upper(),
        "status": (raw.get("status") or "succeeded").lower(),
        "method": raw.get("payment_method") or raw.get("method"),
        "customer_ref": customer_ref,
        "occurred_at": raw.get("created_at") or raw.get("created") or raw.get("date"),
        "invoice_ref": raw.get("invoice_number") or raw.get("reference"),
        "raw": raw,
    }


def fetch_transactions(
    api_key: str, *, api_base: Optional[str] = None, since: Optional[str] = None
) -> list[dict]:
    """Pull raw transactions from Nomod. Raises RuntimeError on transport/API errors."""
    base = (api_base or DEFAULT_API_BASE).rstrip("/")
    params = {"since": since} if since else {}
    qs = ("?" + urllib.parse.urlencode(params)) if params else ""
    req = urllib.request.Request(
        f"{base}/transactions{qs}",
        headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Nomod API error {e.code}: {e.reason}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"Could not reach Nomod: {e.reason}")
    except json.JSONDecodeError:
        raise RuntimeError("Nomod returned a non-JSON response")

    # Nomod may return a bare list or wrap it under "data"/"transactions".
    if isinstance(payload, dict):
        return payload.get("data") or payload.get("transactions") or []
    return payload if isinstance(payload, list) else []
