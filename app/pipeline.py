"""Orchestrates reading one PO PDF into a fully-matched PODocument.

OCR Flow:
  1. Try PDF text extraction (PyMuPDF / pdfplumber) if PDF has text layer
  2. If text is sufficient -> parse text directly (fast)
  3. Else -> render pages as images + PaddleOCR (primary)
  4. Tesseract is fallback only when PaddleOCR is unavailable
"""
from __future__ import annotations

import re
from pathlib import Path

from . import ocr, template
from .config import Config
from .matcher import ProductMatcher
from .models import PODocument

# Minimum characters for text extraction to be considered "sufficient"
_TEXT_MIN_CHARS = 200
_TABLE_KEYWORDS = re.compile(
    r"(TOTAL|AMOUNT|QTY|QUANTITY|PRICE|จำนวน|ราคา|รวม|ยอด|รายการ)",
    re.I,
)


# ── OCR Mode presets ────────────────────────────────────────────────────────
OCR_MODE_PRESETS: dict[str, dict] = {
    "Fast": {
        "dpi": 200,
        "use_angle_cls": False,
        "filter_mode": "auto",
        "remove_colored_lines": False,
    },
    "Balanced": {
        "dpi": 250,
        "use_angle_cls": False,
        "filter_mode": "auto",
        "remove_colored_lines": True,
    },
    "Accurate": {
        "dpi": 300,
        "use_angle_cls": True,
        "filter_mode": "strong_contrast",
        "remove_colored_lines": True,
    },
}


def get_ocr_preset(cfg: Config) -> dict:
    mode = str(cfg.get("ocr_mode", "Balanced") or "Balanced")
    preset = dict(OCR_MODE_PRESETS.get(mode, OCR_MODE_PRESETS["Balanced"]))
    # Allow individual overrides from settings
    dpi = cfg.get("dpi")
    if dpi:
        try:
            preset["dpi"] = int(dpi)
        except Exception:
            pass
    filter_mode = cfg.get("ocr_filter_mode")
    if filter_mode:
        preset["filter_mode"] = str(filter_mode)
    remove_lines = cfg.get("ocr_remove_colored_lines")
    if remove_lines is not None:
        preset["remove_colored_lines"] = bool(remove_lines)
    angle = cfg.get("ocr_use_angle_cls")
    if angle is not None:
        preset["use_angle_cls"] = bool(angle)
    return preset


# ── PDF text extraction ──────────────────────────────────────────────────────

def _try_extract_text_pymupdf(pdf_path: str) -> str:
    """Try to extract text from PDF using PyMuPDF."""
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(pdf_path)
        texts = []
        for page in doc:
            texts.append(page.get_text())
        doc.close()
        return "\n".join(texts)
    except Exception:
        return ""


def _try_extract_text_pdfplumber(pdf_path: str) -> str:
    """Try to extract text using pdfplumber (fallback)."""
    try:
        import pdfplumber
        with pdfplumber.open(pdf_path) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)
    except Exception:
        return ""


def extract_pdf_text(pdf_path: str) -> str:
    """Extract text layer from PDF.  Returns '' if scan/no-text."""
    text = _try_extract_text_pymupdf(pdf_path)
    if not text.strip():
        text = _try_extract_text_pdfplumber(pdf_path)
    return text


def _text_is_sufficient(text: str) -> bool:
    return (
        len(text.strip()) >= _TEXT_MIN_CHARS
        and bool(_TABLE_KEYWORDS.search(text))
    )


# ── Customer / product file helpers ──────────────────────────────────────────

def customer_folders(root: str, po_subfolder: str) -> list[str]:
    out = []
    r = Path(root)
    if not r.exists():
        return out
    for child in sorted(r.iterdir()):
        if child.is_dir() and (child / po_subfolder).exists():
            out.append(child.name)
    return out


def product_file_for(root: str, customer: str, product_subfolder: str) -> str:
    d = Path(root) / customer / product_subfolder
    if d.exists():
        for f in d.glob("*.xlsx"):
            if not f.name.startswith("~$"):
                return str(f)
    return ""


def po_number_from_name(pdf_path: str) -> str:
    stem = Path(pdf_path).stem
    m = re.search(r"(\d{6,})", stem)
    return m.group(1) if m else stem.strip()


# ── Core process_pdf ─────────────────────────────────────────────────────────

def _process_pdf_core(
    pdf_path: str,
    customer: str,
    cfg: Config,
    matcher: ProductMatcher | None,
) -> PODocument:
    """Inner pipeline: OCR -> match -> return document."""
    import os

    preset = get_ocr_preset(cfg)
    tmpl = template.load(customer)

    # Apply OCR mode settings to env vars so paddle_ocr_engine picks them up
    os.environ["TMC_PADDLE_ANGLE_CLS"] = "1" if preset.get("use_angle_cls") else "0"

    # Propagate filter settings into template if template exists
    if tmpl:
        tmpl.setdefault("ocr_filter_mode", preset.get("filter_mode", "auto"))
        tmpl.setdefault("remove_color_lines", preset.get("remove_colored_lines", True))

    dpi = preset.get("dpi", cfg.get("dpi", 250))
    images = ocr.render_pdf(pdf_path, dpi, cfg["poppler_path"])
    if not images:
        doc = PODocument(source_pdf=pdf_path, customer=customer)
        doc.warnings.append("แปลง PDF เป็นรูปภาพไม่สำเร็จ")
        return doc

    # read all pages
    page_docs = [ocr.build_po_document(im, cfg["ocr_lang"], tmpl) for im in images]
    doc = page_docs[0]
    doc.source_pdf = pdf_path
    doc.customer = customer
    doc.po_no = po_number_from_name(pdf_path)

    all_lines = []
    for pdoc in page_docs:
        all_lines.extend(pdoc.lines)
    doc.lines = all_lines

    warns = []
    for pdoc in page_docs:
        for w in pdoc.warnings:
            if w not in warns:
                warns.append(w)
    if all_lines:
        warns = [w for w in warns if "ไม่พบรายการสินค้า" not in w]
    doc.warnings = warns

    if len(images) > 1:
        total = round(sum((l.amount or l.qty * l.price) for l in all_lines), 2)
        doc.total = total
        doc.vat = round(total * 0.07, 2)
        doc.grand_total = round(total + doc.vat, 2)

    if not template.exists(customer) and getattr(doc, "_anchors_frac", None) \
            and not getattr(doc, "_used_template", False):
        template.save(customer, doc._anchors_frac, doc._header_bottom)  # type: ignore[attr-defined]

    if matcher is not None:
        for line in doc.lines:
            res = matcher.match(line.description_raw)
            if res.status == "no_match" and line.product_code_raw:
                alt = matcher.match(line.product_code_raw)
                if alt.status != "no_match":
                    res = alt
            line.tmc_code = res.tmc_code
            line.matched_name = res.matched_name
            line.match_score = round(res.score, 1)
            line.match_status = res.status
    return doc


def process_pdf(
    pdf_path: str,
    customer: str,
    cfg: Config,
    matcher: ProductMatcher | None,
) -> PODocument:
    """Full pipeline for one PDF: (text extract OR OCR) -> match -> document."""
    # ── Phase A: try text extraction for digital PDFs ──────────────────────
    engine = str(cfg.get("ocr_engine", "Auto") or "Auto")
    if engine in {"Auto", "PaddleOCR Local"}:
        try:
            text = extract_pdf_text(pdf_path)
            if _text_is_sufficient(text):
                # Parse text directly (fast path)
                doc = _parse_from_text(text, pdf_path, customer, cfg, matcher)
                if doc and doc.lines:
                    doc._ocr_engine = "pdf_text"  # type: ignore[attr-defined]
                    return doc
        except Exception:
            pass

    # ── Phase B: image OCR (PaddleOCR primary, Tesseract fallback) ────────
    return _process_pdf_core(pdf_path, customer, cfg, matcher)


def _parse_from_text(
    text: str,
    pdf_path: str,
    customer: str,
    cfg: Config,
    matcher: ProductMatcher | None,
) -> PODocument | None:
    """Best-effort parse from PDF text layer.  Returns None if parsing fails."""
    from .models import POLine
    from .ocr_numbers import parse_scanned_number, normalize_digits
    from .ocr_text import clean_part_description, clean_product_code
    import re

    text = normalize_digits(text)
    lines_out: list[POLine] = []

    # Simple heuristic: each line with >=2 numbers is a candidate item row
    for raw_line in text.splitlines():
        raw_line = raw_line.strip()
        if not raw_line:
            continue
        if re.search(r"TOTAL|GRAND|VAT|ภาษี|รวม", raw_line, re.I):
            continue
        nums = re.findall(r"[0-9][0-9,\.]*", raw_line)
        if len(nums) < 2:
            continue
        vals = [parse_scanned_number(n, "amount", "auto") for n in nums]
        vals = [v for v in vals if v is not None and v > 0]
        if len(vals) < 2:
            continue
        desc = clean_part_description(re.sub(r"[0-9][0-9,\.]*", " ", raw_line))
        if not desc:
            continue
        qty = vals[-3] if len(vals) >= 3 else 1.0
        price = vals[-2] if len(vals) >= 2 else 0.0
        amount = vals[-1]
        lines_out.append(POLine(description_raw=desc, qty=qty, price=price, amount=amount))

    if not lines_out:
        return None

    from .ocr_template_v2 import repair_line_numbers
    lines_out = [repair_line_numbers(l) for l in lines_out]

    doc = PODocument(source_pdf=pdf_path, customer=customer)
    doc.po_no = po_number_from_name(pdf_path)
    doc.lines = lines_out
    total = round(sum(l.amount for l in lines_out), 2)
    doc.total = total
    doc.vat = round(total * 0.07, 2)
    doc.grand_total = round(total + doc.vat, 2)
    doc.warnings.append("อ่านข้อมูลจาก PDF text layer (ไม่ใช้ OCR) — ตรวจสอบความถูกต้องด้วย")

    if matcher is not None:
        for line in doc.lines:
            res = matcher.match(line.description_raw)
            line.tmc_code = res.tmc_code
            line.matched_name = res.matched_name
            line.match_score = round(res.score, 1)
            line.match_status = res.status

    return doc


def relearn_layout(doc: PODocument):
    if getattr(doc, "_anchors_frac", None):
        template.save(doc.customer, doc._anchors_frac, doc._header_bottom)  # type: ignore[attr-defined]
        return True
    return False


# === PHASE2 MAPPING MEMORY PIPELINE PATCH ===
_phase2_original_process_pdf = process_pdf


def process_pdf(pdf_path: str, customer: str, cfg: Config, matcher: ProductMatcher | None) -> PODocument:
    doc = _phase2_original_process_pdf(pdf_path, customer, cfg, matcher)
    try:
        from . import mapping_memory
        mapping_memory.apply_to_document(customer, doc, override_fuzzy=True)
    except Exception as exc:
        try:
            doc.warnings.append(f"อ่านประวัติการแก้ไขสินค้าไม่สำเร็จ: {exc}")
        except Exception:
            pass
    return doc


# === PHASE5 OCR CACHE PATCH ===
try:
    from . import ocr_cache as _phase5_ocr_cache
    if not getattr(process_pdf, "_phase5_cache_wrapped", False):
        _phase5_original_process_pdf = process_pdf

        def _phase5_process_pdf_cached(pdf_path, customer, cfg, matcher):
            try:
                cached = _phase5_ocr_cache.load_cached_document(pdf_path, customer, cfg, matcher)
                if cached is not None:
                    cached.source_pdf = str(pdf_path)
                    cached.customer = customer
                    setattr(cached, "cache_hit", True)
                    return cached
            except Exception:
                pass
            doc = _phase5_original_process_pdf(pdf_path, customer, cfg, matcher)
            try:
                _phase5_ocr_cache.save_document(pdf_path, customer, cfg, matcher, doc)
                setattr(doc, "cache_hit", False)
            except Exception:
                pass
            return doc

        _phase5_process_pdf_cached._phase5_cache_wrapped = True
        process_pdf = _phase5_process_pdf_cached
except Exception as _phase5_cache_error:
    print("PHASE5 OCR CACHE PATCH disabled:", _phase5_cache_error)


# === PHASE9 AMOUNT/TOTAL REPAIR ===
_phase9_original_process_pdf = process_pdf


def process_pdf(pdf_path: str, customer: str, cfg: Config, matcher: ProductMatcher | None) -> PODocument:
    doc = _phase9_original_process_pdf(pdf_path, customer, cfg, matcher)
    try:
        from . import amount_repair
        amount_repair.repair_document(doc, update_header=True)
    except Exception as exc:
        try:
            doc.warnings.append(f"ซ่อมยอดเงิน/ราคาอัตโนมัติไม่สำเร็จ: {exc}")
        except Exception:
            pass
    return doc


# === PHASE10 OCR STABILITY NORMALIZER ===
try:
    from app.ocr_stability import normalize_po_document as _phase10_normalize
except Exception:
    try:
        from .ocr_stability import normalize_po_document as _phase10_normalize
    except Exception:
        _phase10_normalize = None

try:
    if _phase10_normalize is not None and "_phase10_orig_process_pdf" not in globals():
        _phase10_orig_process_pdf = process_pdf

        def process_pdf(*args, **kwargs):
            doc = _phase10_orig_process_pdf(*args, **kwargs)
            return _phase10_normalize(doc)
except Exception as _phase10_exc:
    print("Phase10 pipeline normalizer skipped:", _phase10_exc)


# === PHASE12 ARABIC DIGIT NORMALIZER ===
try:
    from .arabic_digits import normalize_obj_digits as _phase12_norm_doc
    for _name, _fn in list(globals().items()):
        if callable(_fn) and _name.lower() in {"process_pdf"}:
            def _make_wrapper(fn):
                def _wrapped(*args, **kwargs):
                    res = fn(*args, **kwargs)
                    try:
                        if isinstance(res, list):
                            for x in res:
                                _phase12_norm_doc(x)
                        else:
                            _phase12_norm_doc(res)
                    except Exception:
                        pass
                    return res
                return _wrapped
            globals()[_name] = _make_wrapper(_fn)
except Exception:
    pass
