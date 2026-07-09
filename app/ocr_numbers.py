"""Shared numeric parsing/formatting helpers for OCR.

Single source of truth for qty / price / amount / total fields.
"""
from __future__ import annotations

import re
from typing import Any

# Thai / Arabic-Indic / Extended Arabic-Indic / Fullwidth digits -> ASCII 0-9
_DIGIT_TRANSLATION = str.maketrans(
    "๐๑๒๓๔๕๖๗๘๙٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹０１２３４５６７８９",
    "0123456789012345678901234567890123456789",
)


def normalize_digits(value: Any) -> str:
    """Convert Thai/Arabic-Indic/fullwidth digits to ASCII 0-9."""
    if value is None:
        return ""
    return str(value).translate(_DIGIT_TRANSLATION)


def clean_number_text(value: Any) -> str:
    """Keep only characters that can be part of a number, fix OCR letter/digit confusions."""
    s = normalize_digits(value)
    # Common OCR confusions
    s = s.replace("O", "0").replace("o", "0")
    s = s.replace("l", "1").replace("I", "1").replace("|", "1")
    s = s.replace("S", "5").replace("s", "5")
    # Keep only numeric-looking chars
    return re.sub(r"[^0-9,\.\-]", "", s)


def _float_from_visible_decimal(s: str) -> float | None:
    """Parse a number that has an explicit decimal point."""
    m = re.search(r"-?[0-9][0-9,]*(?:\.[0-9]{1,4})", s)
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", ""))
    except Exception:
        return None


def parse_scanned_number(value: Any, field: str = "amount", number_mode: str = "auto") -> float | None:
    """Parse OCR number text.

    field      : qty | price | amount | total
    number_mode:
      auto     – prefer visible decimal; otherwise infer from digit length
      fixed2   – for scans that lose decimal points  (123400 -> 1234.00)
      decimal  – trust visible decimal points and plain integers
    """
    raw = clean_number_text(value)
    if not raw:
        return None

    # If there is a visible decimal point, parse directly
    visible = _float_from_visible_decimal(raw)
    if visible is not None:
        return visible

    digits = re.sub(r"\D", "", raw)
    if not digits:
        return None

    try:
        n = int(digits)
    except Exception:
        return None

    field = (field or "amount").lower()
    mode = (number_mode or "auto").lower()

    # Quantity is typically a small integer (1, 10, 15 …)
    if field in {"qty", "quantity"}:
        if mode == "fixed2" and len(digits) > 2:
            return n / 100.0
        return float(n)

    # Money fields: if fixed2 or long digit string, assume two hidden decimals
    if mode == "fixed2" or len(digits) >= 4:
        return n / 100.0

    return float(n)


# ── Typed wrappers (spec requirement) ───────────────────────────────────────

def parse_qty(value: Any, number_mode: str = "auto") -> float | None:
    """Parse a quantity field.  Returns None when text is empty/invalid."""
    return parse_scanned_number(value, field="qty", number_mode=number_mode)


def parse_money(value: Any, number_mode: str = "auto") -> float | None:
    """Parse a price/amount/total field.  Returns None when empty/invalid."""
    return parse_scanned_number(value, field="amount", number_mode=number_mode)


# ── Formatters ───────────────────────────────────────────────────────────────

def format_money(value: Any) -> str:
    """Format a monetary value as '10,000.00'."""
    try:
        return f"{float(str(value).replace(',', '')):,.2f}"
    except Exception:
        return "0.00"


def format_qty(value: Any) -> str:
    """Format a quantity: integer when whole, up to 4 decimals when fractional."""
    try:
        v = float(str(value).replace(",", ""))
    except Exception:
        return "0"
    if abs(v - round(v)) < 1e-9:
        return f"{int(round(v))}"
    return f"{v:,.4f}".rstrip("0").rstrip(".")
