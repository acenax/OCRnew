"""OCR debug output system.

Set TMC_OCR_DEBUG=1 to enable.  When enabled, saves to debug_ocr/ folder:
  - preprocessed image (PNG)
  - full PaddleOCR JSON result
  - bounding box list
  - row band mapping
  - final parsed rows
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from PIL import Image


def enabled() -> bool:
    return os.environ.get("TMC_OCR_DEBUG", "").strip() in {"1", "true", "TRUE", "yes", "YES"}


def _debug_dir(root: str | Path, customer: str, po_name: str) -> Path:
    d = Path(root) / "debug_ocr" / (customer or "unknown") / (po_name or "document")
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_preprocessed(
    root: str | Path,
    customer: str,
    po_name: str,
    page: int,
    image: Image.Image,
) -> None:
    """Save preprocessed image before OCR."""
    if not enabled():
        return
    try:
        d = _debug_dir(root, customer, po_name)
        image.save(d / f"page{page:02d}_preprocessed.png")
    except Exception:
        pass


def save_paddle_result(
    root: str | Path,
    customer: str,
    po_name: str,
    page: int,
    words: list[Any],
) -> None:
    """Save full PaddleOCR word list as JSON."""
    if not enabled():
        return
    try:
        d = _debug_dir(root, customer, po_name)
        data = [
            {
                "text": w.text,
                "confidence": round(w.confidence, 4),
                "box": w.box,
                "left": w.left,
                "top": w.top,
                "right": w.right,
                "bottom": w.bottom,
                "cx": w.cx,
                "cy": w.cy,
            }
            for w in (words or [])
        ]
        (d / f"page{page:02d}_words.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception:
        pass


def save_row_mapping(
    root: str | Path,
    customer: str,
    po_name: str,
    page: int,
    bands: list[tuple[int, int]],
    rows: list[dict[str, Any]],
) -> None:
    """Save row band mapping and parsed rows."""
    if not enabled():
        return
    try:
        d = _debug_dir(root, customer, po_name)
        payload = {
            "bands": [{"top": t, "bottom": b} for t, b in (bands or [])],
            "rows": rows or [],
        }
        (d / f"page{page:02d}_row_mapping.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception:
        pass


def save_final_rows(
    root: str | Path,
    customer: str,
    po_name: str,
    rows: list[dict[str, Any]],
) -> None:
    """Save final parsed rows across all pages."""
    if not enabled():
        return
    try:
        d = _debug_dir(root, customer, po_name)
        (d / "final_rows.json").write_text(
            json.dumps(rows or [], ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception:
        pass


# Legacy API – kept for any old callers
def save_crop(
    root: str | Path,
    customer: str,
    po_name: str,
    name: str,
    image: Image.Image,
    data: dict[str, Any] | None = None,
) -> None:
    if not enabled():
        return
    try:
        d = _debug_dir(root, customer, po_name)
        image.save(d / f"{name}.png")
        if data is not None:
            (d / f"{name}.json").write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
    except Exception:
        pass
