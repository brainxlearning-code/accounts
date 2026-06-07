"""Receipt OCR using PaddleOCR.

The model is heavy, so it's lazy-loaded on first use and cached. Everything is
best-effort: if PaddleOCR isn't installed or fails, we return an empty suggestion
and the upload still succeeds (user just types the fields manually).
"""

from __future__ import annotations

import re
import tempfile
from datetime import datetime

from app.core.config import settings

_ocr = None
_load_failed = False

_MONEY = re.compile(r"(\d{1,3}(?:[,\s]\d{3})*(?:\.\d{2})|\d+\.\d{2})")
_TOTAL_HINT = re.compile(r"\b(grand\s*total|total\s*due|amount\s*due|balance\s*due|total)\b", re.I)
_SUBTOTAL = re.compile(r"\b(sub\s*total|subtotal|tax|change|tip)\b", re.I)
_DATE_PATTERNS = [
    (re.compile(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b"), "ymd"),
    (re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})\b"), "dmy"),
    (re.compile(r"\b(\d{1,2})\s+([A-Za-z]{3,9})\.?\s+(\d{2,4})\b"), "dMy"),
    (re.compile(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{2,4})\b"), "Mdy"),
]
_MONTHS = {m.lower(): i for i, m in enumerate(
    ["", "January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"], )}
_MONTHS.update({m[:3].lower(): i for m, i in list(_MONTHS.items()) if m})


def _get_ocr():
    global _ocr, _load_failed
    if _ocr is not None or _load_failed:
        return _ocr
    try:
        from paddleocr import PaddleOCR

        # PaddleOCR 3.x. Disable extra pipeline stages we don't need for speed.
        try:
            _ocr = PaddleOCR(use_textline_orientation=False, lang="en")
        except TypeError:
            # Older 2.x signature
            _ocr = PaddleOCR(use_angle_cls=False, lang="en")
    except Exception as e:  # pragma: no cover
        print(f"[ocr] PaddleOCR unavailable: {e}")
        _load_failed = True
        _ocr = None
    return _ocr


def _texts_from_result(result) -> list[str]:
    """Normalize PaddleOCR 2.x and 3.x result shapes into a flat list of strings."""
    texts: list[str] = []
    if not result:
        return texts
    for page in result:
        # 3.x: dict-like with 'rec_texts'
        rec = None
        if isinstance(page, dict):
            rec = page.get("rec_texts")
        else:
            rec = getattr(page, "get", lambda *_: None)("rec_texts") if hasattr(page, "get") else None
        if rec:
            texts.extend([t for t in rec if t])
            continue
        # 2.x: list of [box, (text, score)]
        if isinstance(page, list):
            for line in page:
                try:
                    txt = line[1][0]
                    if txt:
                        texts.append(txt)
                except Exception:
                    pass
    return texts


def _parse_amount(lines: list[str]) -> float | None:
    def money_in(s: str) -> list[float]:
        return [float(m.replace(",", "").replace(" ", "")) for m in _MONEY.findall(s)]

    # Prefer lines that look like a total (but not subtotal/tax).
    totals: list[float] = []
    for ln in lines:
        if _TOTAL_HINT.search(ln) and not _SUBTOTAL.search(ln):
            totals.extend(money_in(ln))
    if totals:
        return max(totals)
    # Fallback: largest monetary value anywhere.
    allv = [v for ln in lines for v in money_in(ln)]
    return max(allv) if allv else None


def _parse_date(text: str) -> str | None:
    for pat, kind in _DATE_PATTERNS:
        m = pat.search(text)
        if not m:
            continue
        try:
            if kind == "ymd":
                y, mo, d = int(m[1]), int(m[2]), int(m[3])
            elif kind == "dmy":
                d, mo, y = int(m[1]), int(m[2]), int(m[3])
            elif kind == "dMy":
                d, mo, y = int(m[1]), _MONTHS.get(m[2].lower(), 0), int(m[3])
            else:  # Mdy
                mo, d, y = _MONTHS.get(m[1].lower(), 0), int(m[2]), int(m[3])
            if not mo:
                continue
            if y < 100:
                y += 2000
            return datetime(y, mo, d).strftime("%Y-%m-%d")
        except (ValueError, KeyError):
            continue
    return None


def _parse_vendor(lines: list[str]) -> str | None:
    for ln in lines[:6]:
        s = ln.strip()
        letters = sum(c.isalpha() for c in s)
        if letters >= 3 and not _MONEY.search(s) and not _parse_date(s):
            return s[:80]
    return None


def extract_receipt(content: bytes) -> dict:
    """Run OCR on receipt image bytes and return a best-effort suggestion."""
    if not settings.OCR_ENABLED:
        return {"available": False, "amount": None, "date": None, "vendor": None, "raw_text": ""}
    ocr = _get_ocr()
    if ocr is None:
        return {"available": False, "amount": None, "date": None, "vendor": None, "raw_text": ""}

    # PaddleOCR 3.x validates by file extension — normalize any input (image OR
    # PDF) to a .png. PDFs render their first page via pypdfium2 (a Paddle dep).
    try:
        import io

        from PIL import Image

        if content[:4] == b"%PDF":
            import pypdfium2 as pdfium

            pdf = pdfium.PdfDocument(content)
            try:
                pil = pdf[0].render(scale=2).to_pil().convert("RGB")  # 2x for OCR clarity
            finally:
                pdf.close()
        else:
            pil = Image.open(io.BytesIO(content)).convert("RGB")

        png = io.BytesIO()
        pil.save(png, format="PNG")
        png_bytes = png.getvalue()
    except Exception as e:
        print(f"[ocr] could not decode image/pdf: {e}")
        return {"available": True, "amount": None, "date": None, "vendor": None, "raw_text": ""}

    with tempfile.NamedTemporaryFile(suffix=".png", delete=True) as tmp:
        tmp.write(png_bytes)
        tmp.flush()
        try:
            result = ocr.predict(tmp.name) if hasattr(ocr, "predict") else ocr.ocr(tmp.name)
        except Exception as e:
            try:
                result = ocr.ocr(tmp.name)
            except Exception as e2:  # pragma: no cover
                print(f"[ocr] predict failed: {e} / {e2}")
                return {"available": True, "amount": None, "date": None, "vendor": None, "raw_text": ""}

    lines = _texts_from_result(result)
    raw = "\n".join(lines)
    return {
        "available": True,
        "amount": _parse_amount(lines),
        "date": _parse_date(raw),
        "vendor": _parse_vendor(lines),
        "raw_text": raw,
    }
