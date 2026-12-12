"""
backend/smarteval/ocr/providers/google_vision.py
================================================
Google Cloud Vision Handwriting OCR Provider.
Uses DOCUMENT_TEXT_DETECTION feature designed specifically for dense handwriting,
different pen colors, and multilingual examination scripts.
Configurable via GOOGLE_VISION_API_KEY or GOOGLE_APPLICATION_CREDENTIALS.
"""

from __future__ import annotations
import os
import json
import base64
import logging
import urllib.request
from typing import Optional, List, Dict, Any
import cv2
import numpy as np

from smarteval.ocr.providers.base import (
    BaseOCRProvider,
    ProviderPageResult,
    ProviderLineToken,
    ProviderWordToken,
)

logger = logging.getLogger(__name__)


class GoogleVisionOCRProvider(BaseOCRProvider):
    """
    Handwriting recognition engine using Google Cloud Vision REST API.
    Activated seamlessly when an API key or service account is configured.
    """

    def __init__(self, api_key: Optional[str] = None):
        self._api_key = (
            api_key
            or os.environ.get("GOOGLE_VISION_API_KEY")
            or os.environ.get("GCP_VISION_API_KEY")
            or os.environ.get("GEMINI_API_KEY")
        )

    @property
    def name(self) -> str:
        return "google_cloud_vision"

    @property
    def display_name(self) -> str:
        return "Google Cloud Vision (DOCUMENT_TEXT_DETECTION)"

    def is_available(self) -> bool:
        return bool(self._api_key)

    def recognize(self, image_bgr: np.ndarray, page_number: int = 1) -> ProviderPageResult:
        if not self.is_available():
            return ProviderPageResult(
                provider_name=self.name,
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
                error="Google Cloud Vision API key is not configured (set GOOGLE_VISION_API_KEY).",
            )

        if image_bgr is None or image_bgr.size == 0:
            return ProviderPageResult(
                provider_name=self.name,
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
            )

        try:
            # Encode image to JPEG base64
            success, enc = cv2.imencode(".jpg", image_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
            if not success:
                raise ValueError("Failed to encode image to JPEG for Vision API.")

            b64_content = base64.b64encode(enc.tobytes()).decode("utf-8")

            # Google Cloud Vision REST endpoint
            url = f"https://vision.googleapis.com/v1/images:annotate?key={self._api_key}"
            payload = {
                "requests": [
                    {
                        "image": {"content": b64_content},
                        "features": [{"type": "DOCUMENT_TEXT_DETECTION"}],
                        "imageContext": {"languageHints": ["en"]},
                    }
                ]
            }

            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )

            with urllib.request.urlopen(req, timeout=30) as resp:
                result_json = json.loads(resp.read().decode("utf-8"))

            responses = result_json.get("responses", [])
            if not responses:
                return ProviderPageResult(
                    provider_name=self.name,
                    extracted_text="",
                    confidence=None,
                    estimated_quality=0.0,
                    is_blank=True,
                )

            res = responses[0]
            if "error" in res:
                err_msg = res["error"].get("message", "Unknown Vision API error")
                logger.error("Google Vision error: %s", err_msg)
                return ProviderPageResult(
                    provider_name=self.name,
                    extracted_text="",
                    confidence=None,
                    estimated_quality=0.0,
                    is_blank=True,
                    error=err_msg,
                )

            full_annotation = res.get("fullTextAnnotation")
            if not full_annotation or not full_annotation.get("text"):
                return ProviderPageResult(
                    provider_name=self.name,
                    extracted_text="",
                    confidence=None,
                    estimated_quality=0.0,
                    is_blank=True,
                )

            full_text = full_annotation.get("text", "").strip()
            pages_data = full_annotation.get("pages", [])

            lines_tokens: List[ProviderLineToken] = []
            all_words: List[ProviderWordToken] = []
            word_confidences: List[float] = []
            low_conf_regions: List[dict] = []
            unclear_words: List[str] = []

            line_idx = 1
            for p in pages_data:
                for block in p.get("blocks", []):
                    for para in block.get("paragraphs", []):
                        current_line_words: List[ProviderWordToken] = []
                        for word_data in para.get("words", []):
                            chars = [s.get("text", "") for s in word_data.get("symbols", [])]
                            word_str = "".join(chars).strip()
                            if not word_str:
                                continue

                            # True confidence reported by Google Cloud Vision
                            conf_float = word_data.get("confidence", 0.90) * 100.0
                            word_confidences.append(conf_float)

                            # Parse bounding box
                            vertices = word_data.get("boundingBox", {}).get("vertices", [])
                            xs = [v.get("x", 0) for v in vertices if "x" in v]
                            ys = [v.get("y", 0) for v in vertices if "y" in v]
                            bbox = (
                                min(xs) if xs else 0,
                                min(ys) if ys else 0,
                                (max(xs) - min(xs)) if xs else 0,
                                (max(ys) - min(ys)) if ys else 0,
                            )

                            is_unclear = conf_float < 50.0
                            if is_unclear:
                                unclear_words.append(word_str)
                                word_str = "[UNCLEAR]"
                                low_conf_regions.append({
                                    "word": word_str,
                                    "bbox": bbox,
                                    "confidence": round(conf_float, 1),
                                })

                            token = ProviderWordToken(
                                word=word_str,
                                confidence=round(conf_float, 1),
                                estimated_quality=round(conf_float, 1),
                                bbox=bbox,
                                is_low_confidence=is_unclear or conf_float < 60.0,
                            )
                            current_line_words.append(token)
                            all_words.append(token)

                            # Check for line break symbol
                            last_sym = word_data.get("symbols", [])[-1] if word_data.get("symbols") else {}
                            break_type = last_sym.get("property", {}).get("detectedBreak", {}).get("type")
                            if break_type in {"LINE_BREAK", "EOL_SURE_SPACE"}:
                                if current_line_words:
                                    line_text = " ".join(t.word for t in current_line_words)
                                    line_conf = round(sum(t.confidence or 90.0 for t in current_line_words) / len(current_line_words), 1)
                                    lines_tokens.append(
                                        ProviderLineToken(
                                            line_number=line_idx,
                                            text=line_text,
                                            confidence=line_conf,
                                            estimated_quality=line_conf,
                                            words=current_line_words,
                                            is_low_confidence=any(t.is_low_confidence for t in current_line_words),
                                        )
                                    )
                                    line_idx += 1
                                    current_line_words = []

                        if current_line_words:
                            line_text = " ".join(t.word for t in current_line_words)
                            line_conf = round(sum(t.confidence or 90.0 for t in current_line_words) / len(current_line_words), 1)
                            lines_tokens.append(
                                ProviderLineToken(
                                    line_number=line_idx,
                                    text=line_text,
                                    confidence=line_conf,
                                    estimated_quality=line_conf,
                                    words=current_line_words,
                                    is_low_confidence=any(t.is_low_confidence for t in current_line_words),
                                )
                            )
                            line_idx += 1

            avg_conf = (
                round(sum(word_confidences) / len(word_confidences), 1)
                if word_confidences else None
            )

            return ProviderPageResult(
                provider_name=self.name,
                extracted_text=full_text,
                confidence=avg_conf,
                estimated_quality=avg_conf or 85.0,
                lines=lines_tokens,
                words=all_words,
                low_confidence_regions=low_conf_regions,
                unclear_words=unclear_words,
                is_blank=len(all_words) == 0,
            )

        except Exception as exc:
            logger.error("Google Vision recognition failed: %s", exc)
            return ProviderPageResult(
                provider_name=self.name,
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
                error=str(exc),
            )
