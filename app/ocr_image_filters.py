"""Image preprocessing filters for OCR.

Modes:
  none              – ไม่ปรับภาพ ส่งออกเป็น RGB เดิม
  auto              – ปรับอัตโนมัติ (แนะนำ)
  faded_document    – เอกสารจางมาก เพิ่ม contrast แรง
  strong_contrast   – contrast แรงมาก เหมาะ scan คุณภาพต่ำ
  remove_colored_lines – ลบเส้นสี แล้วทำ adaptive threshold
  numeric_focus     – เน้นตัวเลข ลบ noise ตัวอักษรเล็ก
"""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

# ป้ายชื่อสำหรับ UI
PROFILE_LABELS: dict[str, str] = {
    "none": "ไม่ปรับภาพ (ดิบ)",
    "auto": "อัตโนมัติ (แนะนำ)",
    "faded_document": "เอกสารจาง – เพิ่ม Contrast",
    "strong_contrast": "Contrast แรงมาก",
    "remove_colored_lines": "ลบเส้นสี + Adaptive Threshold",
    "numeric_focus": "เน้นตัวเลข",
}


def pil_to_rgb_array(image: Image.Image) -> np.ndarray:
    return np.array(image.convert("RGB"))


def remove_colored_lines(rgb: np.ndarray) -> np.ndarray:
    """Remove high-saturation coloured guide lines while keeping black text."""
    if rgb.ndim != 3:
        return rgb
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    h, s, v = cv2.split(hsv)
    mask = (s > 55) & (v > 80)
    mask_u8 = (mask.astype(np.uint8) * 255)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 1))
    mask_u8 = cv2.dilate(mask_u8, kernel, iterations=1)
    out = rgb.copy()
    out[mask_u8 > 0] = [255, 255, 255]
    return out


def deskew_gray(gray: np.ndarray) -> np.ndarray:
    try:
        coords = np.column_stack(np.where(gray < 245))
        if coords.size == 0:
            return gray
        angle = cv2.minAreaRect(coords)[-1]
        if angle < -45:
            angle = -(90 + angle)
        else:
            angle = -angle
        if abs(angle) < 0.15 or abs(angle) > 4:
            return gray
        h, w = gray.shape[:2]
        center = (w // 2, h // 2)
        mat = cv2.getRotationMatrix2D(center, angle, 1.0)
        return cv2.warpAffine(gray, mat, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    except Exception:
        return gray


def preprocess_for_ocr(
    image: Image.Image | np.ndarray,
    mode: str = "auto",
    remove_color_lines: bool = True,
) -> np.ndarray:
    """Preprocess image for OCR.  Returns uint8 ndarray (gray or binary).

    This is the canonical entrypoint for all OCR preprocessing.
    """
    if isinstance(image, Image.Image):
        rgb = pil_to_rgb_array(image)
    else:
        rgb = image.copy()
        if rgb.ndim == 2:
            rgb = cv2.cvtColor(rgb, cv2.COLOR_GRAY2RGB)

    mode = (mode or "auto").lower().strip()

    # Step 1: remove coloured lines when requested or mode implies it
    if remove_color_lines or mode in {"remove_colored_lines", "faded_document", "numeric_focus"}:
        rgb = remove_colored_lines(rgb)

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    gray = deskew_gray(gray)

    # Upscale tiny crops
    h, w = gray.shape[:2]
    if min(h, w) < 80:
        gray = cv2.resize(gray, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)

    if mode == "none":
        return gray

    # Bilateral filter to smooth while preserving edges
    d = 5
    sigma = 35 if mode not in {"strong_contrast", "faded_document"} else 55
    gray = cv2.bilateralFilter(gray, d, sigma, sigma)

    # CLAHE contrast enhancement
    clip = 2.0
    if mode in {"strong_contrast", "faded_document"}:
        clip = 4.0
    elif mode == "numeric_focus":
        clip = 3.0
    clahe = cv2.createCLAHE(clipLimit=clip, tileGridSize=(8, 8))
    gray = clahe.apply(gray)

    # Adaptive threshold
    block = 31
    c_val = 10
    if mode in {"strong_contrast", "faded_document"}:
        block = 21
        c_val = 7
    elif mode == "numeric_focus":
        block = 25
        c_val = 8

    th = cv2.adaptiveThreshold(
        gray, 255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        block, c_val,
    )
    return th


# Backwards-compat alias used by old code
def enhance_for_ocr(
    image: Image.Image | np.ndarray,
    mode: str = "auto",
    remove_color_lines: bool = True,
) -> np.ndarray:
    return preprocess_for_ocr(image, mode=mode, remove_color_lines=remove_color_lines)


def make_preview(
    pil_img: Image.Image,
    profile: str = "auto",
    remove_lines: bool = True,
) -> Image.Image:
    """Return a preprocessed PIL.Image for UI preview (always RGB)."""
    arr = preprocess_for_ocr(pil_img, mode=profile, remove_color_lines=remove_lines)
    if arr.ndim == 2:
        return Image.fromarray(arr).convert("RGB")
    return Image.fromarray(arr).convert("RGB")


def remove_table_gridlines(image: Image.Image | np.ndarray) -> np.ndarray:
    """Compatibility wrapper used by older code."""
    if isinstance(image, Image.Image):
        rgb = pil_to_rgb_array(image)
    else:
        rgb = image.copy()
    if rgb.ndim == 2:
        rgb = cv2.cvtColor(rgb, cv2.COLOR_GRAY2RGB)
    return remove_colored_lines(rgb)
