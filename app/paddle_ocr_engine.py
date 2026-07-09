"""PaddleOCR local engine wrapper.

Singleton cache – model loads only once per (lang, use_angle_cls) pair.
Settings are read from the environment variables set by the UI:
  TMC_PADDLE_LANG         en / th / ch (default: en)
  TMC_PADDLE_ANGLE_CLS    1 / 0 (default: 0)
  TMC_PADDLE_LOG          1 / 0 (default: 0)
"""
from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

import numpy as np
from PIL import Image


@dataclass(slots=True)
class OCRWord:
    text: str
    confidence: float
    box: list[list[float]]
    left: float
    top: float
    right: float
    bottom: float

    @property
    def cx(self) -> float:
        return (self.left + self.right) / 2.0

    @property
    def cy(self) -> float:
        return (self.top + self.bottom) / 2.0

    @property
    def width(self) -> float:
        return max(0.0, self.right - self.left)

    @property
    def height(self) -> float:
        return max(0.0, self.bottom - self.top)


def _box_bounds(box: Any) -> tuple[float, float, float, float]:
    pts = box or []
    xs: list[float] = []
    ys: list[float] = []
    for p in pts:
        try:
            xs.append(float(p[0]))
            ys.append(float(p[1]))
        except Exception:
            continue
    if not xs or not ys:
        return 0.0, 0.0, 0.0, 0.0
    return min(xs), min(ys), max(xs), max(ys)


def _normalise_v2_result(result: Any) -> list[OCRWord]:
    words: list[OCRWord] = []
    if result is None:
        return words
    lines: Iterable[Any]
    if isinstance(result, list) and len(result) == 1 and isinstance(result[0], list):
        first = result[0]
        if first and isinstance(first[0], (list, tuple)) and len(first[0]) >= 2 and isinstance(first[0][1], (list, tuple)):
            lines = first
        else:
            lines = result
    else:
        lines = result if isinstance(result, list) else []
    for line in lines:
        try:
            box = line[0]
            data = line[1]
            text = str(data[0]).strip()
            conf = float(data[1])
        except Exception:
            continue
        if not text:
            continue
        l, t, r, b = _box_bounds(box)
        words.append(OCRWord(text=text, confidence=conf, box=box, left=l, top=t, right=r, bottom=b))
    return words


def _normalise_v3_result(result: Any) -> list[OCRWord]:
    words: list[OCRWord] = []
    if not isinstance(result, list):
        return words
    for page in result:
        data: dict[str, Any] | None = None
        if hasattr(page, "json"):
            try:
                maybe = page.json
                data = maybe() if callable(maybe) else maybe
            except Exception:
                data = None
        if not isinstance(data, dict):
            try:
                data = dict(page)  # type: ignore[arg-type]
            except Exception:
                data = None
        if not isinstance(data, dict):
            continue
        rec_texts = data.get("rec_texts") or data.get("texts") or []
        rec_scores = data.get("rec_scores") or data.get("scores") or []
        rec_boxes = data.get("rec_polys") or data.get("dt_polys") or data.get("boxes") or []
        for text, conf, box in zip(rec_texts, rec_scores, rec_boxes):
            text = str(text).strip()
            if not text:
                continue
            l, t, r, b = _box_bounds(box)
            try:
                cf = float(conf)
            except Exception:
                cf = -1.0
            words.append(OCRWord(text=text, confidence=cf, box=box, left=l, top=t, right=r, bottom=b))
    return words


@lru_cache(maxsize=8)
def get_paddle_ocr(lang: str = "en", use_angle_cls: bool = False) -> Any:
    """Return a cached PaddleOCR instance for (lang, use_angle_cls).

    Parameters are read from env vars when not provided:
      TMC_PADDLE_LANG       – default "en"
      TMC_PADDLE_ANGLE_CLS  – "1" enables angle correction (slow)
    """
    from paddleocr import PaddleOCR

    show_log = os.environ.get("TMC_PADDLE_LOG", "0").strip() in {"1", "true", "yes"}

    # PaddleOCR 2.7.x API
    try:
        return PaddleOCR(
            lang=lang,
            use_angle_cls=use_angle_cls,
            use_gpu=False,
            show_log=show_log,
        )
    except TypeError:
        pass

    # PaddleOCR 3.x fallback
    try:
        return PaddleOCR(
            lang=lang,
            use_textline_orientation=use_angle_cls,
            device="cpu",
        )
    except TypeError:
        return PaddleOCR(lang=lang)


def get_default_ocr() -> Any:
    """Return the default singleton using env-var settings."""
    lang = os.environ.get("TMC_PADDLE_LANG", "en").strip() or "en"
    angle = os.environ.get("TMC_PADDLE_ANGLE_CLS", "0").strip() in {"1", "true", "yes"}
    return get_paddle_ocr(lang=lang, use_angle_cls=angle)


def is_paddle_available() -> bool:
    try:
        get_default_ocr()
        return True
    except Exception:
        return False


def extract_words(
    image: Image.Image,
    lang: str = "en",
    min_confidence: float = 0.20,
    use_angle_cls: bool | None = None,
) -> list[OCRWord]:
    """Run PaddleOCR and return OCR words with coordinates.

    OCR is performed on the whole image once.  The caller must not call this
    per crop/cell – do it once per page then filter by bounding box.
    """
    if use_angle_cls is None:
        use_angle_cls = os.environ.get("TMC_PADDLE_ANGLE_CLS", "0").strip() in {"1", "true", "yes"}

    ocr = get_paddle_ocr(lang=lang or "en", use_angle_cls=use_angle_cls)
    img = image.convert("RGB")

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        img.save(tmp_path)
        if hasattr(ocr, "ocr"):
            result = ocr.ocr(str(tmp_path), cls=use_angle_cls)
            words = _normalise_v2_result(result)
        elif hasattr(ocr, "predict"):
            result = ocr.predict(str(tmp_path))
            words = _normalise_v3_result(result)
        else:
            words = []
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass

    return [w for w in words if w.confidence >= min_confidence or w.confidence < 0]


def words_to_text(words: list[OCRWord]) -> str:
    return " ".join(w.text for w in sorted(words, key=lambda x: (x.top, x.left))).strip()
