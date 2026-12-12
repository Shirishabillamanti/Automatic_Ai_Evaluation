"""
backend/smarteval/ocr/providers/azure_vision.py
===============================================
Azure AI Document Intelligence / Computer Vision Read API Provider.
Specialized for handwritten forms, letters, and multi-line examination scripts.
Configurable via AZURE_VISION_KEY and AZURE_VISION_ENDPOINT.
"""

from __future__ import annotations
import os
import json
import time
import logging
import urllib.request
import urllib.error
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


class AzureDocumentIntelligenceProvider(BaseOCRProvider):
    """
    Handwriting recognition engine using Azure AI Document Intelligence 'prebuilt-read' model.
    """

    def __init__(self, key: Optional[str] = None, endpoint: Optional[str] = None):
        self._key = (
            key
            or os.environ.get("AZURE_VISION_KEY")
            or os.environ.get("AZURE_DOCUMENT_INTELLIGENCE_KEY")
            or os.environ.get("AZURE_OCR_KEY")
        )
        self._endpoint = (
            endpoint
            or os.environ.get("AZURE_VISION_ENDPOINT")
            or os.environ.get("AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT")
            or os.environ.get("AZURE_OCR_ENDPOINT")
        )
        if self._endpoint and not self._endpoint.startswith("http"):
            self._endpoint = f"https://{self._endpoint}"
        if self._endpoint:
            self._endpoint = self._endpoint.rstrip("/")

    @property
    def name(self) -> str:
        return "azure_document_intelligence"

    @property
    def display_name(self) -> str:
        return "Azure AI Document Intelligence (Read API)"

    def is_available(self) -> bool:
        return bool(self._key and self._endpoint)

    def recognize(self, image_bgr: np.ndarray, page_number: int = 1) -> ProviderPageResult:
        if not self.is_available():
            return ProviderPageResult(
                provider_name=self.name,
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
                error="Azure Document Intelligence credentials missing (set AZURE_VISION_KEY and AZURE_VISION_ENDPOINT).",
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
            # Encode image to JPEG bytes
            success, enc = cv2.imencode(".jpg", image_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
            if not success:
                raise ValueError("Failed to encode image to JPEG for Azure API.")
            image_bytes = enc.tobytes()

            # Azure Document Intelligence API 2023-07-31 Analyze URL
            analyze_url = f"{self._endpoint}/documentintelligence/documentModels/prebuilt-read:analyze?api-version=2023-07-31"

            req = urllib.request.Request(
                analyze_url,
                data=image_bytes,
                headers={
                    "Ocp-Apim-Subscription-Key": self._key,
                    "Content-Type": "application/octet-stream",
                },
                method="POST",
            )

            with urllib.request.urlopen(req, timeout=30) as resp:
                operation_url = resp.headers.get("Operation-Location")
                if not operation_url:
                    # Older Computer Vision API header
                    operation_url = resp.headers.get("operation-location")

            if not operation_url:
                raise ValueError("Azure API did not return an Operation-Location header for polling.")

            # Poll for results (async operation)
            max_retries = 15
            poll_interval = 1.0
            result_json = None

            for _ in range(max_retries):
                time.sleep(poll_interval)
                poll_req = urllib.request.Request(
                    operation_url,
                    headers={"Ocp-Apim-Subscription-Key": self._key},
                    method="GET",
                )
                with urllib.request.urlopen(poll_req, timeout=20) as poll_resp:
                    poll_data = json.loads(poll_resp.read().decode("utf-8"))
                    op_status = poll_data.get("status")
                    if op_status == "succeeded":
                        result_json = poll_data.get("analyzeResult", {})
                        break
                    elif op_status in ("failed", "canceled"):
                        err_msg = poll_data.get("error", {}).get("message", "Azure analysis failed.")
                        raise RuntimeError(f"Azure operation failed: {err_msg}")

            if not result_json:
                raise TimeoutError("Azure OCR operation timed out awaiting result.")

            full_content = result_json.get("content", "").strip()
            pages = result_json.get("pages", [])

            lines_tokens: List[ProviderLineToken] = []
            all_words: List[ProviderWordToken] = []
            confidences: List[float] = []
            low_conf_regions: List[Dict[str, Any]] = []
            unclear_words: List[str] = []

            for p_idx, page in enumerate(pages, start=1):
                page_lines = page.get("lines", [])
                for line_idx, line in enumerate(page_lines, start=1):
                    line_text = line.get("content", "").strip()
                    line_words: List[ProviderWordToken] = []

                    # If words are detailed in page['words']
                    words_in_page = page.get("words", [])
                    # Match words belonging to this line by offset or index
                    for w in words_in_page:
                        word_text = w.get("content", "").strip()
                        if not word_text:
                            continue
                        # If word is inside line text
                        if word_text in line_text:
                            conf = w.get("confidence", 0.90) * 100.0
                            confidences.append(conf)

                            is_unclear = conf < 50.0
                            if is_unclear:
                                unclear_words.append(word_text)
                                word_text = "[UNCLEAR]"

                            # Polygon to bbox
                            poly = w.get("polygon", [])
                            xs = [poly[i] for i in range(0, len(poly), 2)] if poly else []
                            ys = [poly[i] for i in range(1, len(poly), 2)] if poly else []
                            bbox = (
                                int(min(xs)) if xs else 0,
                                int(min(ys)) if ys else 0,
                                int(max(xs) - min(xs)) if xs else 0,
                                int(max(ys) - min(ys)) if ys else 0,
                            )

                            token = ProviderWordToken(
                                word=word_text,
                                confidence=round(conf, 1),
                                estimated_quality=round(conf, 1),
                                bbox=bbox,
                                is_low_confidence=is_unclear or conf < 65.0,
                            )
                            line_words.append(token)
                            all_words.append(token)

                    avg_l_conf = (
                        round(sum(t.confidence for t in line_words) / len(line_words), 1)
                        if line_words
                        else 90.0
                    )
                    lines_tokens.append(
                        ProviderLineToken(
                            line_number=line_idx,
                            text=line_text,
                            confidence=avg_l_conf,
                            estimated_quality=avg_l_conf,
                            words=line_words,
                            is_low_confidence=avg_l_conf < 65.0,
                        )
                    )

            overall_conf = (
                round(sum(confidences) / len(confidences), 1)
                if confidences
                else (90.0 if full_content else None)
            )

            return ProviderPageResult(
                provider_name=self.name,
                extracted_text=full_content,
                confidence=overall_conf,
                estimated_quality=overall_conf or 85.0,
                lines=lines_tokens,
                words=all_words,
                low_confidence_regions=low_conf_regions,
                unclear_words=unclear_words,
                is_blank=not bool(full_content),
            )

        except Exception as exc:
            logger.error("Azure Document Intelligence OCR failed: %s", exc)
            return ProviderPageResult(
                provider_name=self.name,
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
                error=str(exc),
            )
