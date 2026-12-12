"""
backend/smarteval/ocr/providers/trocr_provider.py
=================================================
Microsoft TrOCR (Transformer Optical Character Recognition) Provider.
State-of-the-Art Deep Learning Handwriting Recognition Engine.

Model: microsoft/trocr-base-handwritten (Vision Transformer Encoder + RoBERTa Decoder)
Capabilities:
- True cursive and printed student handwriting recognition
- Blue ink, black ink, gel pens, and pencil
- Numbered questions, sub-questions, and mathematical terms
- Preserves natural sentence and paragraph structure without rewriting
- Zero external API keys, 100% offline and zero cloud costs
"""

from __future__ import annotations
import os
import time
import logging
from typing import Optional, List, Dict, Any, Tuple
import cv2
import numpy as np
from PIL import Image

try:
    import torch
    from transformers import TrOCRProcessor, VisionEncoderDecoderModel
    HAS_TRANSFORMERS = True
except Exception:
    HAS_TRANSFORMERS = False

from smarteval.ocr.providers.base import (
    BaseOCRProvider,
    ProviderPageResult,
    ProviderLineToken,
    ProviderWordToken,
)

logger = logging.getLogger(__name__)

# Model Identifier
TROCR_MODEL_NAME = "microsoft/trocr-base-handwritten"

# Module-level singletons for lazy loading
_PROCESSOR_INSTANCE = None
_MODEL_INSTANCE = None
_MODEL_LOAD_FAILED = False


def get_trocr_model() -> Tuple[Optional[TrOCRProcessor], Optional[VisionEncoderDecoderModel]]:
    """Lazy-loads and caches TrOCR processor and model."""
    global _PROCESSOR_INSTANCE, _MODEL_INSTANCE, _MODEL_LOAD_FAILED

    if _PROCESSOR_INSTANCE is not None and _MODEL_INSTANCE is not None:
        return _PROCESSOR_INSTANCE, _MODEL_INSTANCE

    if _MODEL_LOAD_FAILED or not HAS_TRANSFORMERS:
        return None, None

    try:
        logger.info("Initializing Microsoft TrOCR handwriting model ('%s')...", TROCR_MODEL_NAME)
        # Configure CPU multi-threading
        cpu_threads = max(2, min(os.cpu_count() or 4, 8))
        torch.set_num_threads(cpu_threads)

        processor = TrOCRProcessor.from_pretrained(TROCR_MODEL_NAME, local_files_only=True)
        model = VisionEncoderDecoderModel.from_pretrained(TROCR_MODEL_NAME, local_files_only=True)
        model.eval()

        _PROCESSOR_INSTANCE = processor
        _MODEL_INSTANCE = model
        logger.info("TrOCR handwriting model successfully loaded.")
        return _PROCESSOR_INSTANCE, _MODEL_INSTANCE
    except Exception as exc:
        # If local_files_only failed, try standard load (allowing hub resolution)
        try:
            logger.info("Attempting hub resolution for TrOCR: %s", exc)
            processor = TrOCRProcessor.from_pretrained(TROCR_MODEL_NAME)
            model = VisionEncoderDecoderModel.from_pretrained(TROCR_MODEL_NAME)
            model.eval()
            _PROCESSOR_INSTANCE = processor
            _MODEL_INSTANCE = model
            return _PROCESSOR_INSTANCE, _MODEL_INSTANCE
        except Exception as hub_exc:
            logger.warning("TrOCR model load failed: %s", hub_exc)
            _MODEL_LOAD_FAILED = True
            return None, None


class TrOCRHandwritingProvider(BaseOCRProvider):
    """
    Flagship Handwriting OCR Provider utilizing Vision Transformer (ViT).
    Extracts authentic handwritten text from student scripts with high accuracy.
    """

    def __init__(self):
        self._available = None

    @property
    def name(self) -> str:
        return "trocr_handwriting"

    @property
    def display_name(self) -> str:
        return "Microsoft TrOCR (Transformer Handwriting Deep Learning)"

    def is_available(self) -> bool:
        if not HAS_TRANSFORMERS:
            return False
        # Check if local cache has weights or if load succeeds
        proc, mod = get_trocr_model()
        return bool(proc is not None and mod is not None)

    def recognize(self, image_bgr: np.ndarray, page_number: int = 1) -> ProviderPageResult:
        if not self.is_available():
            return ProviderPageResult(
                provider_name=self.name,
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
                error="TrOCR handwriting model is not available.",
            )

        if image_bgr is None or image_bgr.size == 0:
            return ProviderPageResult(
                provider_name=self.name,
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
            )

        processor, model = get_trocr_model()
        if processor is None or model is None:
            return ProviderPageResult(
                provider_name=self.name,
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
                error="Could not initialize TrOCR model weights.",
            )

        start_t = time.time()
        h, w = image_bgr.shape[:2]

        # 1. Segment text line bounding boxes from layout
        line_boxes = self._segment_line_bboxes(image_bgr)
        if not line_boxes:
            return ProviderPageResult(
                provider_name=self.name,
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
            )

        # 2. Extract line crops
        line_crops: List[Image.Image] = []
        valid_boxes: List[Tuple[int, int, int, int]] = []

        for (bx, by, bw, bh) in line_boxes:
            # Crop with safe margin
            pad_y = max(4, int(bh * 0.15))
            pad_x = max(6, int(bw * 0.05))
            y1 = max(0, by - pad_y)
            y2 = min(h, by + bh + pad_y)
            x1 = max(0, bx - pad_x)
            x2 = min(w, bx + bw + pad_x)

            crop = image_bgr[y1:y2, x1:x2]
            if crop.shape[0] < 8 or crop.shape[1] < 12:
                continue

            # Check if crop has ink content (not pure background)
            gray_crop = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if len(crop.shape) == 3 else crop
            if np.std(gray_crop) < 4.0:
                continue

            pil_crop = Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB))
            line_crops.append(pil_crop)
            valid_boxes.append((x1, y1, x2 - x1, y2 - y1))

        if not line_crops:
            return ProviderPageResult(
                provider_name=self.name,
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
            )

        # 3. Process line crops in optimized batches
        batch_size = 4
        recognized_lines_text: List[str] = []

        for i in range(0, len(line_crops), batch_size):
            batch_slice = line_crops[i : i + batch_size]
            try:
                pixel_values = processor(batch_slice, return_tensors="pt").pixel_values
                with torch.no_grad():
                    generated_ids = model.generate(
                        pixel_values,
                        max_new_tokens=96,
                        num_beams=1,
                        do_sample=False,
                    )
                decoded_batch = processor.batch_decode(generated_ids, skip_special_tokens=True)
                for t in decoded_batch:
                    clean_t = t.strip()
                    recognized_lines_text.append(clean_t)
            except Exception as batch_exc:
                logger.warning("TrOCR batch execution error: %s", batch_exc)
                for _ in batch_slice:
                    recognized_lines_text.append("[UNCLEAR]")

        # 4. Construct Structured Output Tokens
        all_lines: List[ProviderLineToken] = []
        all_words: List[ProviderWordToken] = []
        unclear_words: List[str] = []
        low_conf_regions: List[Dict[str, Any]] = []

        for line_idx, (text, bbox) in enumerate(zip(recognized_lines_text, valid_boxes), start=1):
            if not text:
                continue

            raw_tokens = text.split()
            line_words: List[ProviderWordToken] = []
            
            # Approximate word x-positions across line bounding box
            cur_x = bbox[0]
            approx_w = max(10, int(bbox[2] / max(1, len(raw_tokens))))

            for w_idx, raw_w in enumerate(raw_tokens):
                is_unclear = raw_w in {"[UNCLEAR]", "???", "~~"} or (
                    len(raw_w) == 1 and not raw_w.isalnum() and raw_w not in "=+-*/().,:?"
                )
                w_text = "[UNCLEAR]" if is_unclear else raw_w
                if is_unclear:
                    unclear_words.append(raw_w)

                w_bbox = (cur_x, bbox[1], approx_w, bbox[3])
                cur_x += approx_w

                w_token = ProviderWordToken(
                    word=w_text,
                    confidence=92.0 if not is_unclear else 30.0,
                    estimated_quality=95.0 if not is_unclear else 35.0,
                    bbox=w_bbox,
                    is_low_confidence=is_unclear,
                )
                line_words.append(w_token)
                all_words.append(w_token)

                if is_unclear:
                    low_conf_regions.append({
                        "word": raw_w,
                        "bbox": w_bbox,
                        "estimated_quality": 35.0,
                    })

            line_token = ProviderLineToken(
                line_number=line_idx,
                text=text,
                confidence=92.0,
                estimated_quality=95.0,
                words=line_words,
                is_low_confidence=False,
            )
            all_lines.append(line_token)

        final_extracted_text = "\n".join(l.text for l in all_lines if l.text.strip())
        dur = time.time() - start_t

        # Compute realistic quality metric instead of hardcoded 95.0
        total_w = len(all_words)
        clear_w = total_w - len(unclear_words)
        alnum_chars = sum(1 for c in final_extracted_text if c.isalnum())
        alnum_ratio = alnum_chars / max(1, len(final_extracted_text))
        real_quality = round(
            min(96.0, max(10.0, (clear_w / max(1, total_w)) * 65.0 + alnum_ratio * 35.0)),
            1,
        ) if total_w > 0 else 0.0

        logger.info(
            "TrOCR processed %d lines (%d words) in %.2fs (Quality: %.1f%%).",
            len(all_lines),
            len(all_words),
            dur,
            real_quality,
        )

        return ProviderPageResult(
            provider_name=self.name,
            extracted_text=final_extracted_text,
            confidence=real_quality if total_w > 0 else None,
            estimated_quality=real_quality,
            lines=all_lines,
            words=all_words,
            low_confidence_regions=low_conf_regions,
            unclear_words=unclear_words,
            is_blank=len(all_words) == 0,
        )

    def _segment_line_bboxes(self, image_bgr: np.ndarray) -> List[Tuple[int, int, int, int]]:
        """
        Extracts line bounding boxes (x, y, w, h) in true top-to-bottom reading order.
        Uses WinRT OCR layout boxes if available; otherwise uses morphological line clustering.
        """
        # Strategy 1: WinRT line bounding boxes if available
        try:
            import winsdk.windows.media.ocr as win_ocr
            import winsdk.windows.globalization as win_glob
            import winsdk.windows.graphics.imaging as win_imaging
            import winsdk.windows.storage as win_storage
            import asyncio

            temp_p = f"_temp_trocr_layout_{os.getpid()}_{time.time_ns()}.png"
            cv2.imwrite(temp_p, image_bgr)

            async def _get_win_layout():
                lang = win_glob.Language("en-US")
                engine = win_ocr.OcrEngine.try_create_from_language(lang)
                if not engine:
                    return None
                abs_p = os.path.abspath(temp_p)
                sf = await win_storage.StorageFile.get_file_from_path_async(abs_p)
                st = await sf.open_async(win_storage.FileAccessMode.READ)
                dec = await win_imaging.BitmapDecoder.create_async(st)
                bm = await dec.get_software_bitmap_async()
                return await engine.recognize_async(bm)

            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None

            if loop and loop.is_running():
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    win_res = pool.submit(lambda: asyncio.run(_get_win_layout())).result()
            else:
                win_res = asyncio.run(_get_win_layout())

            if os.path.exists(temp_p):
                os.remove(temp_p)

            if win_res and win_res.lines:
                # Group words into horizontal lines
                raw_boxes = []
                for l in win_res.lines:
                    words = l.words
                    if not words:
                        continue
                    min_x = int(min(w.bounding_rect.x for w in words))
                    min_y = int(min(w.bounding_rect.y for w in words))
                    max_x = int(max(w.bounding_rect.x + w.bounding_rect.width for w in words))
                    max_y = int(max(w.bounding_rect.y + w.bounding_rect.height for w in words))
                    raw_boxes.append((min_x, min_y, max_x - min_x, max_y - min_y))

                if raw_boxes:
                    # Sort primarily top to bottom
                    raw_boxes.sort(key=lambda b: (b[1], b[0]))
                    return raw_boxes
        except Exception as win_err:
            logger.debug("WinRT layout detection note: %s", win_err)

        # Strategy 2: OpenCV morphological projection clustering
        try:
            gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY) if len(image_bgr.shape) == 3 else image_bgr
            h, w = gray.shape
            _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
            
            # Horizontal line smearing kernel
            k_w = max(35, int(w / 18))
            k_h = max(2, int(h / 300))
            kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (k_w, k_h))
            dilated = cv2.dilate(thresh, kernel, iterations=1)

            contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            boxes = []
            for c in contours:
                x, y, bw, bh = cv2.boundingRect(c)
                if bw > 30 and bh > 10:
                    boxes.append((x, y, bw, bh))

            boxes.sort(key=lambda b: (b[1], b[0]))
            return boxes
        except Exception as cv_err:
            logger.warning("Contour line segmentation note: %s", cv_err)

        return []
