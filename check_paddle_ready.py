"""ตรวจสอบความพร้อมของ environment สำหรับ PaddleOCR."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

PASS = "[OK]"
FAIL = "[FAIL]"
WARN = "[WARN]"


def check(label: str, fn):
    try:
        result = fn()
        print(f"{PASS} {label}: {result}")
        return True
    except Exception as exc:
        print(f"{FAIL} {label}: {exc}")
        return False


def main():
    print("=" * 60)
    print("  TMC OCR - ตรวจสอบ Environment")
    print("=" * 60)
    ok = 0
    total = 0

    # Python version
    total += 1
    v = sys.version_info
    ver_str = f"{v.major}.{v.minor}.{v.micro}"
    if v.major == 3 and v.minor == 11:
        print(f"{PASS} Python: {ver_str}")
        ok += 1
    else:
        print(f"{WARN} Python: {ver_str} (แนะนำ 3.11)")
        ok += 1  # warn ไม่ถือว่า fail

    # numpy
    total += 1
    try:
        import numpy as np
        print(f"{PASS} numpy: {np.__version__}")
        ok += 1
    except Exception as e:
        print(f"{FAIL} numpy: {e}")

    # cv2
    total += 1
    try:
        import cv2
        print(f"{PASS} cv2 (opencv): {cv2.__version__}")
        ok += 1
    except Exception as e:
        print(f"{FAIL} cv2 (opencv): {e}")

    # Pillow
    total += 1
    try:
        from PIL import Image
        import PIL
        print(f"{PASS} Pillow: {PIL.__version__}")
        ok += 1
    except Exception as e:
        print(f"{FAIL} Pillow: {e}")

    # PaddlePaddle
    total += 1
    try:
        import paddle
        print(f"{PASS} paddlepaddle: {paddle.__version__}")
        ok += 1
    except Exception as e:
        print(f"{FAIL} paddlepaddle: {e}")

    # PaddleOCR
    total += 1
    try:
        from paddleocr import PaddleOCR
        print(f"{PASS} paddleocr: import OK")
        ok += 1
    except Exception as e:
        print(f"{FAIL} paddleocr: {e}")

    # PySide6
    total += 1
    try:
        from PySide6.QtCore import __version__ as pyside_ver
        print(f"{PASS} PySide6: {pyside_ver}")
        ok += 1
    except Exception as e:
        print(f"{FAIL} PySide6: {e}")

    # pandas
    total += 1
    try:
        import pandas
        print(f"{PASS} pandas: {pandas.__version__}")
        ok += 1
    except Exception as e:
        print(f"{FAIL} pandas: {e}")

    # openpyxl
    total += 1
    try:
        import openpyxl
        print(f"{PASS} openpyxl: {openpyxl.__version__}")
        ok += 1
    except Exception as e:
        print(f"{FAIL} openpyxl: {e}")

    # pdf2image
    total += 1
    try:
        import pdf2image
        print(f"{PASS} pdf2image: import OK")
        ok += 1
    except Exception as e:
        print(f"{FAIL} pdf2image: {e}")

    # pytesseract
    total += 1
    try:
        import pytesseract
        print(f"{PASS} pytesseract: import OK")
        ok += 1
    except Exception as e:
        print(f"{FAIL} pytesseract: {e}")

    # rapidfuzz
    total += 1
    try:
        import rapidfuzz
        print(f"{PASS} rapidfuzz: {rapidfuzz.__version__}")
        ok += 1
    except Exception as e:
        print(f"{FAIL} rapidfuzz: {e}")

    # PyMuPDF
    total += 1
    try:
        import fitz
        print(f"{PASS} PyMuPDF (fitz): {fitz.version[0]}")
        ok += 1
    except Exception as e:
        print(f"{WARN} PyMuPDF: {e} (ไม่จำเป็นถ้าไม่ใช้ PDF text extraction)")
        ok += 1

    # poppler
    total += 1
    popp_found = False
    popp_paths = [
        Path(__file__).parent / "poppler" / "Library" / "bin",
        Path(__file__).parent.parent / "poppler" / "Library" / "bin",
    ]
    for p in popp_paths:
        if (p / "pdftoppm.exe").exists() or (p / "pdftoppm").exists():
            print(f"{PASS} Poppler: {p}")
            popp_found = True
            ok += 1
            break
    if not popp_found:
        found_in_path = shutil.which("pdftoppm")
        if found_in_path:
            print(f"{PASS} Poppler (PATH): {found_in_path}")
            ok += 1
        else:
            print(f"{WARN} Poppler: ไม่พบ (ต้องติดตั้งแยก หรือวางโฟลเดอร์ poppler/ ไว้ข้างโปรแกรม)")
            ok += 1  # warn ไม่ block

    print()
    print(f"ผล: {ok}/{total} ผ่าน")
    if ok >= total - 1:
        print("✅ Environment พร้อมใช้งาน")
    else:
        print("❌ มีบางส่วนที่ต้องแก้ไขก่อน")
    print("=" * 60)
    return 0 if ok >= total - 1 else 1


if __name__ == "__main__":
    sys.exit(main())
