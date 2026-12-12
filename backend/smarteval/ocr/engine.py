"""
backend/smarteval/ocr/engine.py
===============================
Advanced OCR Engine Orchestrator with Multi-Model Handwriting Support.
Integrates:
- Windows Native Deep Learning OCR (offline, zero-cost handwriting recognition)
- Google Cloud Vision (DOCUMENT_TEXT_DETECTION dense handwriting)
- Azure AI Document Intelligence (prebuilt-read)
- Tesseract OCR (print fallback with multi-PSM)
- Advanced 8-variant OpenCV preprocessing pipeline
"""

from __future__ import annotations
import os
import time
import logging
from typing import List, Dict, Tuple, Optional, Any
import cv2
import numpy as np

from smarteval.schemas.ocr_schemas import (
    PageOCRResult,
    WordToken,
    LineToken,
    BoundingBox,
    PreprocessingVariantInfo,
    StructuredPageResult,
)
from smarteval.ocr.preprocessing import (
    generate_all_preprocessing_variants,
    score_variant_quality,
)
from smarteval.ocr.providers.registry import ocr_registry
from smarteval.ocr.providers.base import ProviderPageResult

logger = logging.getLogger(__name__)


class AdvancedOCREngine:
    """
    Manages OCR engine selection, multi-variant preprocessing, and transcription extraction.
    """

    def __init__(self):
        self.registry = ocr_registry
        avail = [p.name for p in self.registry.get_available_providers()]
        pref = self.registry.get_preferred_handwriting_provider()
        pref_name = pref.name if pref else "none"
        logger.info(
            "SmartEval Advanced OCR Engine Initialized. Available providers: %s. Preferred: %s",
            avail,
            pref_name,
        )

    @property
    def has_tesseract(self) -> bool:
        tess = self.registry.get_provider("tesseract")
        return bool(tess and tess.is_available())

    def process_page_image(
        self,
        image_bgr: np.ndarray,
        page_number: int = 1,
        save_dir: Optional[str] = None,
        force_provider: Optional[str] = None,
    ) -> PageOCRResult:
        """
        Processes a single answer sheet page:
        1. Generates 8 OpenCV preprocessing variants.
        2. Scores each variant for handwriting clarity and contrast.
        3. Executes handwriting OCR on the optimal variants.
        4. Selects the most coherent transcription without rewriting or guessing.
        5. Marks illegible tokens as [UNCLEAR].
        6. Extracts line tokens, bounding boxes, and tags low-confidence words.
        """
        start_time = time.time()
        variants = generate_all_preprocessing_variants(image_bgr)

        variant_infos: List[PreprocessingVariantInfo] = []
        variant_scores: Dict[str, float] = {}

        for name, img in variants.items():
            sc = score_variant_quality(name, img)
            variant_scores[name] = sc
            desc = self._get_variant_description(name)
            variant_infos.append(
                PreprocessingVariantInfo(
                    name=name,
                    description=desc,
                    quality_score=sc,
                    selected=False,
                )
            )

        # Call registry to recognize using best handwriting provider & variants
        provider_result: ProviderPageResult = self.registry.recognize_page(
            image_bgr=image_bgr,
            page_number=page_number,
            preferred_provider_name=force_provider,
        )

        selected_variant_name = getattr(provider_result, "selected_variant", "original") or "original"
        for v in variant_infos:
            if v.name == selected_variant_name:
                v.selected = True

        if save_dir:
            try:
                selected_img = variants.get(selected_variant_name, image_bgr)
                cv2.imwrite(os.path.join(save_dir, f"page_{page_number}_{selected_variant_name}.png"), selected_img)
            except Exception:
                pass

        # Map ProviderPageResult to PageOCRResult schema
        page_lines: List[LineToken] = []
        for l in provider_result.lines:
            line_words: List[WordToken] = []
            for w in l.words:
                line_words.append(
                    WordToken(
                        word=w.word,
                        confidence=w.confidence,
                        estimated_quality=w.estimated_quality,
                        bbox=BoundingBox(x=w.bbox[0], y=w.bbox[1], width=w.bbox[2], height=w.bbox[3]),
                        is_low_confidence=w.is_low_confidence,
                    )
                )
            page_lines.append(
                LineToken(
                    line_number=l.line_number,
                    text=l.text,
                    confidence=l.confidence,
                    estimated_quality=l.estimated_quality,
                    words=line_words,
                    is_low_confidence=l.is_low_confidence,
                )
            )

        page_words: List[WordToken] = []
        for w in provider_result.words:
            page_words.append(
                WordToken(
                    word=w.word,
                    confidence=w.confidence,
                    estimated_quality=w.estimated_quality,
                    bbox=BoundingBox(x=w.bbox[0], y=w.bbox[1], width=w.bbox[2], height=w.bbox[3]),
                    is_low_confidence=w.is_low_confidence,
                )
            )

        low_count = sum(1 for w in page_words if w.is_low_confidence)
        elapsed_ms = round((time.time() - start_time) * 1000.0, 1)

        # Quality tier determination based on true confidence or estimated quality
        tier_score = (
            provider_result.confidence
            if provider_result.confidence is not None
            else provider_result.estimated_quality
        )

        tier = "Low Confidence"
        if not page_words:
            tier = "No Text Detected"
        elif tier_score >= 80.0 and (low_count / max(1, len(page_words))) < 0.25:
            tier = "High Confidence"
        elif tier_score >= 60.0:
            tier = "Medium Confidence"

        return PageOCRResult(
            page_number=page_number,
            original_text=provider_result.extracted_text,
            corrected_text=None,
            average_confidence=provider_result.confidence,
            estimated_quality=provider_result.estimated_quality,
            quality_tier=tier,
            word_count=len(page_words),
            low_confidence_words_count=low_count,
            line_count=len(page_lines),
            processing_time_ms=elapsed_ms,
            selected_preprocessing=selected_variant_name,
            available_variants=variant_infos,
            lines=page_lines,
            words=page_words,
            low_confidence_regions=provider_result.low_confidence_regions,
            unclear_words=provider_result.unclear_words,
            image_url="",
            is_blank=provider_result.is_blank,
            error=provider_result.error,
        )

    def _get_variant_description(self, name: str) -> str:
        descs = {
            "original": "Standard high-resolution digitized capture",
            "bilateral_lab": "LAB luminance bilateral smoothing for intact cursive descenders & stroke fidelity",
            "illumination_normalized": "Morphological illumination flattening & shadow removal",
            "ink_enhanced": "HSV color space blue/black ballpoint ink amplification",
            "clahe": "Contrast Limited Adaptive Histogram Equalization for faint ink",
            "denoised": "Edge-preserving bilateral smoothing for paper grain",
            "ruled_suppressed": "Selective suppression of notebook ruled lines without clipping descenders",
            "adaptive_thresh": "Adaptive Gaussian thresholding for non-uniform lighting",
            "deskewed": "Hough and minimum bounding-box angular alignment",
        }
        return descs.get(name, "Image conditioning variant")


ocr_engine = AdvancedOCREngine()
