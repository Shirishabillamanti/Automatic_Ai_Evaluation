"""
backend/smarteval/ocr/providers/tesseract_provider.py
=====================================================
Tesseract OCR Provider (with multi-PSM execution and TSV parser).
Serves as fallback for printed headers, rubrics, and environments where specialized
handwriting models are unavailable.
"""

from __future__ import annotations
import os
import csv
import time
import shutil
import logging
import subprocess
from typing import Optional, List, Dict, Any, Tuple
import cv2
import numpy as np

from smarteval.ocr.providers.base import (
    BaseOCRProvider,
    ProviderPageResult,
    ProviderLineToken,
    ProviderWordToken,
)

logger = logging.getLogger(__name__)


class TesseractOCRProvider(BaseOCRProvider):
    """
    Standard Tesseract engine provider.
    Executes multiple Page Segmentation Modes (PSM 6, 4, 3, 11) to extract structured
    text with word bounding boxes and true Tesseract confidence scores.
    """

    def __init__(self, binary_path: Optional[str] = None):
        self._binary = binary_path or self._find_tesseract_binary()

    @property
    def name(self) -> str:
        return "tesseract"

    @property
    def display_name(self) -> str:
        return "Tesseract OCR (LSTM Print Fallback)"

    def is_available(self) -> bool:
        return bool(self._binary and os.path.exists(self._binary))

    def _find_tesseract_binary(self) -> Optional[str]:
        env_path = os.environ.get("TESSERACT_PATH")
        if env_path and os.path.exists(env_path):
            return env_path

        which_path = shutil.which("tesseract")
        if which_path and os.path.exists(which_path):
            return which_path

        candidates = [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            r"C:\Users\user\AppData\Local\Programs\Tesseract-OCR\tesseract.exe",
            r"C:\Users\user\AppData\Local\Tesseract-OCR\tesseract.exe",
            r"C:\tools\tesseract\tesseract.exe",
            r"C:\tesseract\tesseract.exe",
        ]
        for c in candidates:
            if os.path.exists(c):
                return c
        return None

    def recognize(self, image_bgr: np.ndarray, page_number: int = 1) -> ProviderPageResult:
        if not self.is_available():
            return ProviderPageResult(
                provider_name=self.name,
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
                error="Tesseract binary not installed or not found on PATH.",
            )

        if image_bgr is None or image_bgr.size == 0:
            return ProviderPageResult(
                provider_name=self.name,
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
            )

        temp_in = f"_temp_tess_in_{os.getpid()}_{time.time_ns()}.png"
        temp_out_base = f"_temp_tess_out_{os.getpid()}_{time.time_ns()}"
        temp_out_tsv = f"{temp_out_base}.tsv"

        try:
            cv2.imwrite(temp_in, image_bgr)
            tsv_rows = []

            for psm in [6, 4, 3, 11]:
                cmd = [
                    self._binary,
                    temp_in,
                    temp_out_base,
                    "-l",
                    "eng",
                    "--psm",
                    str(psm),
                    "-c",
                    "tessedit_create_tsv=1",
                ]
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
                if os.path.exists(temp_out_tsv):
                    rows = []
                    with open(temp_out_tsv, "r", encoding="utf-8", errors="replace") as f:
                        reader = csv.DictReader(f, delimiter="\t")
                        for r in reader:
                            rows.append(r)
                    if len(rows) > 0:
                        tsv_rows = rows
                        break

            if not tsv_rows:
                return ProviderPageResult(
                    provider_name=self.name,
                    extracted_text="",
                    confidence=None,
                    estimated_quality=0.0,
                    is_blank=True,
                )

            lines_map: Dict[int, List[ProviderWordToken]] = {}
            all_words: List[ProviderWordToken] = []
            confidences: List[float] = []
            unclear_words: List[str] = []
            low_conf_regions: List[Dict[str, Any]] = []

            for row in tsv_rows:
                text = (row.get("text") or "").strip()
                conf_str = row.get("conf") or "-1"
                try:
                    conf = float(conf_str)
                except ValueError:
                    conf = -1.0

                if not text or conf < 0:
                    continue

                try:
                    line_num = int(row.get("line_num") or 1)
                    x = int(row.get("left") or 0)
                    y = int(row.get("top") or 0)
                    w = int(row.get("width") or 0)
                    h = int(row.get("height") or 0)
                except ValueError:
                    continue

                is_unclear = conf < 40.0
                token_word = text
                if is_unclear:
                    unclear_words.append(text)
                    token_word = "[UNCLEAR]"

                token = ProviderWordToken(
                    word=token_word,
                    confidence=round(conf, 1),
                    estimated_quality=round(conf, 1),
                    bbox=(x, y, w, h),
                    is_low_confidence=is_unclear or conf < 65.0,
                )
                all_words.append(token)
                confidences.append(conf)

                if is_unclear or conf < 65.0:
                    low_conf_regions.append({
                        "word": text,
                        "bbox": (x, y, w, h),
                        "confidence": round(conf, 1),
                    })

                if line_num not in lines_map:
                    lines_map[line_num] = []
                lines_map[line_num].append(token)

            line_tokens: List[ProviderLineToken] = []
            full_text_lines: List[str] = []

            for l_num in sorted(lines_map.keys()):
                words_in_line = lines_map[l_num]
                l_text = " ".join(w.word for w in words_in_line)
                l_conf = sum(w.confidence or 0.0 for w in words_in_line) / len(words_in_line)
                line_tokens.append(
                    ProviderLineToken(
                        line_number=l_num,
                        text=l_text,
                        confidence=round(l_conf, 1),
                        estimated_quality=round(l_conf, 1),
                        words=words_in_line,
                        is_low_confidence=any(w.is_low_confidence for w in words_in_line),
                    )
                )
                full_text_lines.append(l_text)

            avg_conf = (
                round(sum(confidences) / len(confidences), 1)
                if confidences else None
            )

            return ProviderPageResult(
                provider_name=self.name,
                extracted_text="\n".join(full_text_lines),
                confidence=avg_conf,
                estimated_quality=avg_conf or 0.0,
                lines=line_tokens,
                words=all_words,
                low_confidence_regions=low_conf_regions,
                unclear_words=unclear_words,
                is_blank=len(all_words) == 0,
            )

        except Exception as exc:
            logger.error("Tesseract execution error: %s", exc)
            return ProviderPageResult(
                provider_name=self.name,
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
                error=str(exc),
            )
        finally:
            if os.path.exists(temp_in):
                try:
                    os.remove(temp_in)
                except Exception:
                    pass
            if os.path.exists(temp_out_tsv):
                try:
                    os.remove(temp_out_tsv)
                except Exception:
                    pass
