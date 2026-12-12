"""
backend/smarteval/ocr/preprocessing.py
======================================
Advanced Multi-Variant OpenCV Preprocessing Pipeline for Handwritten Answer Sheets.
Specially engineered to handle:
- Cursive, average, neat, and compact student handwriting
- Blue and black ballpoint ink, gel pens, light ink, and pencil
- Uneven lighting, phone camera shadows, and scanning gradients
- Ruled notebook lines (suppression without destroying letter descenders)
- Orientation and deskewing without distorting normal prose
- Preservation of original image without aggressive threshold degradation
"""

from __future__ import annotations
import os
import logging
from typing import Dict, Tuple, Any, List, Optional
import cv2
import numpy as np

logger = logging.getLogger(__name__)


def to_grayscale(image: np.ndarray) -> np.ndarray:
    """Convert BGR, BGRA, or single-channel image to 8-bit grayscale."""
    if image is None:
        raise ValueError("Input image is None.")
    if len(image.shape) == 2:
        return image.copy()
    if len(image.shape) == 3:
        if image.shape[2] == 4:
            return cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
        return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    raise ValueError(f"Unsupported image shape: {image.shape}")


def resize_for_ocr(image: np.ndarray, min_dim: int = 2000, max_dim: int = 3000) -> np.ndarray:
    """
    Resize image to optimal dimensions for handwriting OCR recognition.
    Upscales small handwriting or low-res camera captures using bicubic interpolation.
    Downscales excessively large scans (>3000px) to prevent memory bottlenecks.
    """
    if image is None:
        raise ValueError("Input image is None.")
    h, w = image.shape[:2]
    if h == 0 or w == 0:
        return image

    current_max = max(h, w)
    current_min = min(h, w)

    if current_max < min_dim or current_min < 1200:
        scale = float(min_dim) / float(current_max)
        new_w = max(1, int(w * scale))
        new_h = max(1, int(h * scale))
        return cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_CUBIC)
    elif current_max > max_dim:
        scale = float(max_dim) / float(current_max)
        new_w = max(1, int(w * scale))
        new_h = max(1, int(h * scale))
        return cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)

    return image


def remove_shadows_and_normalize_illumination(image: np.ndarray) -> np.ndarray:
    """
    Illumination flattening using morphological background division.
    Estimates the low-frequency background brightness surface and divides the image
    by it. This eliminates phone shadows, corner gradients, and uneven lighting
    while preserving the full dynamic range of handwritten ink strokes.
    """
    if image is None:
        raise ValueError("Input image is None.")

    is_color = len(image.shape) == 3 and image.shape[2] == 3
    if is_color:
        # Process in LAB color space to flatten L (luminance) channel while preserving ink color
        lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)

        # Morphological closing with a large structuring element estimates the paper surface
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (41, 41))
        bg = cv2.morphologyEx(l, cv2.MORPH_CLOSE, kernel)
        normalized_l = cv2.divide(l, bg, scale=255)

        # Merge back
        merged_lab = cv2.merge([normalized_l, a, b])
        return cv2.cvtColor(merged_lab, cv2.COLOR_LAB2BGR)
    else:
        gray = to_grayscale(image)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (41, 41))
        bg = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, kernel)
        return cv2.divide(gray, bg, scale=255)


def extract_ink_channel_hsv(image_bgr: np.ndarray) -> np.ndarray:
    """
    Enhances handwritten ink strokes (blue pen, black pen, gel pen, pencil).
    Separates ink from paper texture using HSV and LAB color spaces.
    """
    if len(image_bgr.shape) != 3:
        return to_grayscale(image_bgr)

    hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)

    # In HSV:
    # Blue ink has Hue in [85, 140] and high Saturation
    # Black ink has low Value (dark)
    blue_mask = cv2.inRange(hsv, np.array([80, 40, 20]), np.array([145, 255, 255]))
    dark_mask = cv2.inRange(hsv, np.array([0, 0, 0]), np.array([180, 255, 120]))
    ink_mask = cv2.bitwise_or(blue_mask, dark_mask)

    # Create an ink-enhanced grayscale image
    gray = to_grayscale(image_bgr)
    # Darken ink regions in gray
    enhanced = gray.copy()
    enhanced[ink_mask > 0] = np.clip(enhanced[ink_mask > 0].astype(int) - 40, 0, 255).astype(np.uint8)

    return enhanced


def suppress_ruled_lines(gray: np.ndarray) -> np.ndarray:
    """
    Detects and suppresses notebook ruled lines (horizontal blue or grey guide lines)
    without clipping handwritten descenders ('g', 'y', 'p', 'q', 'j') or cursive loops.
    """
    h, w = gray.shape[:2]
    # Identify dark lines via horizontal morphological kernel
    _, inv = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    # Horizontal kernel to find ruled lines
    line_kernel_len = max(30, int(w / 35))
    h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (line_kernel_len, 1))
    detected_lines = cv2.morphologyEx(inv, cv2.MORPH_OPEN, h_kernel, iterations=1)

    # Vertical kernel to find vertical strokes (handwriting cross-strokes)
    v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 8))
    vertical_strokes = cv2.morphologyEx(inv, cv2.MORPH_OPEN, v_kernel, iterations=1)

    # Subtract vertical strokes from detected lines so we don't erase letters crossing the line
    dilated_verticals = cv2.dilate(vertical_strokes, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)))
    lines_to_suppress = cv2.subtract(detected_lines, dilated_verticals)

    # Lighten the detected ruled lines in the original grayscale image
    cleaned = gray.copy()
    cleaned[lines_to_suppress > 0] = np.clip(cleaned[lines_to_suppress > 0].astype(int) + 50, 0, 255).astype(np.uint8)

    return cleaned


def denoise_image(gray: np.ndarray) -> np.ndarray:
    """
    Applies bilateral filter denoising.
    Preserves fine handwriting stroke edges while eliminating paper grain.
    """
    return cv2.bilateralFilter(gray, d=7, sigmaColor=50, sigmaSpace=50)


def clahe_enhance(gray: np.ndarray, clip_limit: float = 2.5, tile_size: int = 8) -> np.ndarray:
    """
    Contrast Limited Adaptive Histogram Equalization.
    Amplifies faint pencil strokes and light ballpoint ink without over-saturating paper.
    """
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(tile_size, tile_size))
    return clahe.apply(gray)


def adaptive_threshold_image(gray: np.ndarray, block_size: int = 25, c_val: int = 10) -> np.ndarray:
    """
    Adaptive Gaussian binarization.
    Compensates for non-uniform lighting across the page.
    """
    if block_size % 2 == 0:
        block_size += 1
    return cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, block_size, c_val
    )


def otsu_threshold_image(gray: np.ndarray) -> np.ndarray:
    """
    Otsu optimal global thresholding.
    """
    blurred = cv2.GaussianBlur(gray, (3, 3), 0)
    _, thresh = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return thresh


def deskew_image(gray: np.ndarray) -> Tuple[np.ndarray, float]:
    """
    Corrects tilted answer sheets using bounding box of foreground strokes.
    Only corrects small tilts between 0.5 and 15 degrees to prevent distorting normal prose.
    """
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(binary > 0))
    if coords.shape[0] < 50:
        return gray.copy(), 0.0

    rect = cv2.minAreaRect(coords)
    angle = rect[-1]

    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle

    if abs(angle) < 0.5 or abs(angle) > 15.0:
        return gray.copy(), 0.0

    (h, w) = gray.shape[:2]
    center = (w // 2, h // 2)
    M = cv2.getRotationMatrix2D(center, angle, 1.0)
    deskewed = cv2.warpAffine(
        gray, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )
    return deskewed, round(float(angle), 2)


def ensure_light_background(gray: np.ndarray) -> np.ndarray:
    """Invert image if text is white on dark background so OCR sees dark ink on light paper."""
    if np.mean(gray) < 110:
        return cv2.bitwise_not(gray)
    return gray


def remove_border_shadows(image: np.ndarray, border_ratio: float = 0.01) -> np.ndarray:
    """Remove dark margin shadows produced by flatbed scanning or phone shadow borders."""
    h, w = image.shape[:2]
    ymin = int(h * border_ratio)
    ymax = max(ymin + 10, int(h * (1.0 - border_ratio)))
    xmin = int(w * border_ratio)
    xmax = max(xmin + 10, int(w * (1.0 - border_ratio)))
    return image[ymin:ymax, xmin:xmax]


def generate_all_preprocessing_variants(image_bgr: np.ndarray) -> Dict[str, np.ndarray]:
    """
    Generates optimized preprocessing variants tailored for diverse handwriting:
    1. original: Resized & border-trimmed
    2. illumination_normalized: Shadow removal & background flattening
    3. ink_enhanced: Blue/black ink contrast amplification
    4. clahe: Contrast Limited Adaptive Histogram Equalization
    5. denoised: Edge-preserving bilateral filter
    6. ruled_suppressed: Ruled notebook line suppression
    7. adaptive_thresh: Gentle adaptive Gaussian binarization
    8. deskewed: Angular page alignment
    """
    resized = resize_for_ocr(image_bgr)
    trimmed = remove_border_shadows(resized, border_ratio=0.01)

    # 1. Original (High-resolution bicubic resized)
    original = trimmed.copy()

    # 2. Ink Contrast Rescaled (Gentle LAB Luminance Flattening without destroying color ink)
    if len(trimmed.shape) == 3:
        lab_img = cv2.cvtColor(trimmed, cv2.COLOR_BGR2LAB)
        l_c, _, _ = cv2.split(lab_img)
        kernel_bg = cv2.getStructuringElement(cv2.MORPH_RECT, (41, 41))
        bg_l = cv2.morphologyEx(l_c, cv2.MORPH_CLOSE, kernel_bg)
        norm_l = cv2.divide(l_c, bg_l, scale=255)
        clahe_gentle = cv2.createCLAHE(clipLimit=1.4, tileGridSize=(8, 8))
        ink_contrast = clahe_gentle.apply(norm_l)
        ink_contrast_rescaled = cv2.cvtColor(ink_contrast, cv2.COLOR_GRAY2BGR)
    else:
        kernel_bg = cv2.getStructuringElement(cv2.MORPH_RECT, (41, 41))
        bg_g = cv2.morphologyEx(trimmed, cv2.MORPH_CLOSE, kernel_bg)
        norm_g = cv2.divide(trimmed, bg_g, scale=255)
        clahe_gentle = cv2.createCLAHE(clipLimit=1.4, tileGridSize=(8, 8))
        ink_contrast = clahe_gentle.apply(norm_g)
        ink_contrast_rescaled = cv2.cvtColor(ink_contrast, cv2.COLOR_GRAY2BGR)

    # 3. Bilateral Lab Smooth (Gentle smoothing without stroke clipping)
    if len(trimmed.shape) == 3:
        lab_img = cv2.cvtColor(trimmed, cv2.COLOR_BGR2LAB)
        l_c, a_c, b_c = cv2.split(lab_img)
        f_l = cv2.bilateralFilter(l_c, d=5, sigmaColor=25, sigmaSpace=25)
        bilateral_lab = cv2.cvtColor(cv2.merge([f_l, a_c, b_c]), cv2.COLOR_LAB2BGR)
    else:
        bilateral_lab = cv2.bilateralFilter(trimmed, d=5, sigmaColor=25, sigmaSpace=25)

    # 4. Illumination Normalized (Flatten shadows / gradients)
    illum_norm = remove_shadows_and_normalize_illumination(trimmed)

    # 5. Grayscale
    gray = to_grayscale(illum_norm if len(trimmed.shape) == 3 else trimmed)
    gray_light = ensure_light_background(gray)

    # 6. Ink Enhanced (HSV channel boost)
    ink_enhanced = extract_ink_channel_hsv(trimmed)

    # 7. Denoised
    denoised = denoise_image(gray_light)

    # 8. CLAHE
    clahe = clahe_enhance(denoised, clip_limit=2.0, tile_size=8)

    # 9. Ruled notebook lines suppressed
    ruled_suppressed = suppress_ruled_lines(clahe)

    # 10. Adaptive threshold
    adaptive = adaptive_threshold_image(clahe, block_size=25, c_val=10)

    # 11. Deskewed
    deskewed, _ = deskew_image(clahe)

    return {
        "original": original,
        "ink_contrast_rescaled": ink_contrast_rescaled,
        "bilateral_lab": bilateral_lab,
        "illumination_normalized": illum_norm,
        "ink_enhanced": ink_enhanced,
        "clahe": clahe,
        "denoised": denoised,
        "ruled_suppressed": ruled_suppressed,
        "adaptive_thresh": adaptive,
        "deskewed": deskewed,
    }


def score_variant_quality(variant_name: str, img: np.ndarray) -> float:
    """
    Heuristic quality check for handwriting readability:
    Balances stroke edge strength, foreground contrast, and background cleanliness.
    """
    if img is None:
        return 0.0

    gray = to_grayscale(img) if len(img.shape) == 3 else img
    h, w = gray.shape[:2]

    # Calculate Laplacian variance (focus / stroke sharpness)
    laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
    norm_lap = min(100.0, laplacian_var / 15.0)

    # Ink pixel ratio
    _, bin_inv = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    ink_ratio = float(np.count_nonzero(bin_inv)) / float(max(1, h * w))

    if ink_ratio < 0.01 or ink_ratio > 0.45:
        density_score = 10.0
    else:
        density_score = 90.0 - abs(ink_ratio - 0.10) * 200.0

    # Weighting based on empirical OCR effectiveness for handwriting
    bias = 1.0
    if variant_name == "bilateral_lab":
        bias = 1.32
    elif variant_name == "original":
        bias = 1.28
    elif variant_name == "ink_contrast_rescaled":
        bias = 1.20
    elif variant_name == "illumination_normalized":
        bias = 1.15
    elif variant_name == "ink_enhanced":
        bias = 1.10
    elif variant_name == "clahe":
        bias = 1.05
    elif variant_name == "denoised":
        bias = 1.02

    total_score = (norm_lap * 0.4 + max(0.0, density_score) * 0.6) * bias
    return round(float(total_score), 2)


def safe_read_image(image_path: str) -> Optional[np.ndarray]:
    """Safely reads an image from disk across platforms and applies EXIF orientation."""
    if not image_path or not os.path.exists(image_path):
        return None
    try:
        from PIL import Image, ImageOps
        with Image.open(image_path) as pil_img:
            pil_img = ImageOps.exif_transpose(pil_img)
            if pil_img.mode == "RGBA":
                bg = Image.new("RGB", pil_img.size, (255, 255, 255))
                bg.paste(pil_img, mask=pil_img.split()[3])
                pil_img = bg
            elif pil_img.mode != "RGB":
                pil_img = pil_img.convert("RGB")
            rgb_arr = np.array(pil_img)
            return cv2.cvtColor(rgb_arr, cv2.COLOR_RGB2BGR)
    except Exception:
        pass
    try:
        data = np.fromfile(image_path, dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if img is not None:
            return img
    except Exception:
        pass
    return cv2.imread(image_path)
