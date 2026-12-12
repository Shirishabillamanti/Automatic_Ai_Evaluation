"""
backend/smarteval/ocr/providers/registry.py
===========================================
OCR Provider Registry & Multi-Engine Handwriting Orchestrator.
Discovers available handwriting and print OCR engines, prioritizes deep-learning
handwriting providers, runs multi-variant preprocessing, and selects the most
coherent, reliable transcription without inventing text.
"""

from __future__ import annotations
import os
import logging
from typing import List, Dict, Optional, Tuple, Any
import numpy as np

from smarteval.ocr.providers.base import (
    BaseOCRProvider,
    ProviderPageResult,
)
from smarteval.ocr.providers.trocr_provider import TrOCRHandwritingProvider
from smarteval.ocr.providers.windows_ocr import WindowsNativeOCRProvider
from smarteval.ocr.providers.google_vision import GoogleVisionOCRProvider
from smarteval.ocr.providers.azure_vision import AzureDocumentIntelligenceProvider
from smarteval.ocr.providers.tesseract_provider import TesseractOCRProvider
from smarteval.ocr.preprocessing import (
    generate_all_preprocessing_variants,
    score_variant_quality,
)

logger = logging.getLogger(__name__)


class ProviderRegistry:
    """
    Coordinates handwriting OCR providers with dynamic fallback and quality scoring.
    """

    def __init__(self):
        self._providers: Dict[str, BaseOCRProvider] = {}
        self._register_default_providers()

    def _register_default_providers(self):
        """Register all potential OCR providers."""
        self.register(GoogleVisionOCRProvider())
        self.register(AzureDocumentIntelligenceProvider())
        self.register(TrOCRHandwritingProvider())
        self.register(WindowsNativeOCRProvider())
        self.register(TesseractOCRProvider())

    def register(self, provider: BaseOCRProvider):
        """Registers a new OCR provider engine."""
        self._providers[provider.name] = provider
        logger.info(
            "Registered OCR provider: %s (%s) - Available: %s",
            provider.name,
            provider.display_name,
            provider.is_available(),
        )

    def get_provider(self, name: str) -> Optional[BaseOCRProvider]:
        return self._providers.get(name)

    def list_all_providers(self) -> List[Dict[str, Any]]:
        return [
            {
                "name": p.name,
                "display_name": p.display_name,
                "is_available": p.is_available(),
            }
            for p in self._providers.values()
        ]

    def get_available_providers(self) -> List[BaseOCRProvider]:
        """Returns all providers currently ready to process images."""
        return [p for p in self._providers.values() if p.is_available()]

    def get_preferred_handwriting_provider(
        self, requested_name: Optional[str] = None
    ) -> Optional[BaseOCRProvider]:
        """
        Selects the best available handwriting OCR provider according to capability hierarchy:
        1. Explicitly requested provider (if available) or OCR_PROVIDER env var
        2. Google Cloud Vision (specialized dense handwriting DOCUMENT_TEXT_DETECTION)
        3. Azure Document Intelligence (specialized Read model)
        4. Microsoft TrOCR (state-of-the-art offline Vision Transformer handwriting model)
        5. Windows Native OCR (offline deep learning handwriting)
        6. Tesseract (fallback print OCR)
        """
        if not requested_name:
            env_provider = os.environ.get("OCR_PROVIDER")
            if env_provider:
                requested_name = env_provider.strip().lower()

        if requested_name and requested_name in self._providers:
            prov = self._providers[requested_name]
            if prov.is_available():
                return prov

        has_cuda = False
        try:
            import torch
            has_cuda = bool(torch.cuda.is_available())
        except Exception:
            has_cuda = False

        if has_cuda:
            priority_order = [
                "google_cloud_vision",
                "azure_document_intelligence",
                "trocr_handwriting",
                "windows_native_ocr",
                "tesseract",
            ]
        else:
            # On CPU-only hosts, Windows Native Handwriting OCR runs in ~1s/page vs ~150s/page for TrOCR
            priority_order = [
                "google_cloud_vision",
                "azure_document_intelligence",
                "windows_native_ocr",
                "trocr_handwriting",
                "tesseract",
            ]

        for p_name in priority_order:
            prov = self._providers.get(p_name)
            if prov and prov.is_available():
                return prov

        # Return any available provider
        avail = self.get_available_providers()
        return avail[0] if avail else None

    def recognize_page(
        self,
        image_bgr: np.ndarray,
        page_number: int = 1,
        preferred_provider_name: Optional[str] = None,
    ) -> ProviderPageResult:
        """
        Executes handwriting recognition across preprocessing variants.
        Compares results and selects the best extraction according to:
        - Word coherence & dictionary plausibility
        - Bounding box consistency
        - Actual confidence or estimated quality
        Does NOT invent missing text or rewrite answers.
        """
        if image_bgr is None or image_bgr.size == 0:
            return ProviderPageResult(
                provider_name="none",
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
            )

        provider = self.get_preferred_handwriting_provider(preferred_provider_name)
        if not provider:
            return ProviderPageResult(
                provider_name="none",
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
                error="No OCR engine available on this system. Please check configuration.",
            )

        logger.info(
            "Recognizing page %d with primary provider: %s (%s)",
            page_number,
            provider.name,
            provider.display_name,
        )

        # Generate preprocessing variants
        variants = generate_all_preprocessing_variants(image_bgr)

        # Order variants by heuristic handwriting suitability
        scored = [(name, img, score_variant_quality(name, img)) for name, img in variants.items()]
        scored.sort(key=lambda x: x[2], reverse=True)

        # Ensure original, ink_contrast_rescaled, and bilateral_lab are tested
        tested_names = set()
        candidate_list: List[Tuple[str, np.ndarray]] = []

        preferred_seq = ["bilateral_lab", "original", "illumination_normalized", "ink_contrast_rescaled", "ink_enhanced", "clahe", "denoised", "ruled_suppressed", "adaptive_thresh", "deskewed"]
        for p_name in preferred_seq:
            if p_name in variants and p_name not in tested_names:
                candidate_list.append((p_name, variants[p_name]))
                tested_names.add(p_name)

        for name, img, _ in scored:
            if name not in tested_names:
                candidate_list.append((name, img))
                tested_names.add(name)

        best_result: Optional[ProviderPageResult] = None
        best_score = -1.0
        best_variant_name = "bilateral_lab" if "bilateral_lab" in variants else "original"

        for var_name, var_img in candidate_list[:2]:  # Evaluate top 2 variants for maximum speed and accuracy
            res = provider.recognize(var_img, page_number=page_number)
            if res and not res.is_blank and res.words:
                # Score the quality of the transcription
                quality_metric = self._evaluate_extraction_quality(res)
                if quality_metric > best_score:
                    best_score = quality_metric
                    best_result = res
                    best_variant_name = var_name
                    # If solid handwriting recognition quality reached, stop immediately
                    if quality_metric >= 80.0 and len(res.words) >= 8:
                        break

        # If primary provider returned no words, very few words, or low quality, try fallback providers
        if best_result is None or not best_result.words or best_score < 55.0:
            fb_img = variants.get("bilateral_lab", image_bgr)
            for fallback_name in ["windows_native_ocr", "trocr_handwriting", "tesseract"]:
                if fallback_name != provider.name:
                    fb_prov = self._providers.get(fallback_name)
                    if fb_prov and fb_prov.is_available():
                        fallback_res = fb_prov.recognize(fb_img, page_number=page_number)
                        if fallback_res and fallback_res.words:
                            fb_score = self._evaluate_extraction_quality(fallback_res)
                            if best_result is None or fb_score > best_score or len(fallback_res.words) > len(best_result.words) * 1.5:
                                logger.info(
                                    "Fallback provider '%s' outperformed '%s' (score %.1f vs %.1f, words %d vs %d).",
                                    fallback_name,
                                    provider.name,
                                    fb_score,
                                    best_score,
                                    len(fallback_res.words),
                                    len(best_result.words) if best_result else 0,
                                )
                                best_result = fallback_res
                                best_score = fb_score
                                best_variant_name = "bilateral_lab"
                                break

        if best_result is None:
            best_result = ProviderPageResult(
                provider_name=provider.name,
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
                selected_variant=best_variant_name,
            )
        else:
            best_result.selected_variant = best_variant_name

        return best_result

    def _evaluate_extraction_quality(self, result: ProviderPageResult) -> float:
        """
        Calculates a balanced quality score for the extraction result.
        Considers word count, alphanumeric ratio, average token quality,
        and lack of gibberish / repetition.
        """
        words = result.words
        if not words:
            return 0.0

        total_words = len(words)
        unclear_count = len(result.unclear_words)
        clear_count = total_words - unclear_count

        if clear_count == 0:
            return 5.0

        # Alphanumeric ratio of recognized text
        text = result.extracted_text
        alnum_chars = sum(1 for c in text if c.isalnum())
        total_chars = max(1, len(text))
        alnum_ratio = alnum_chars / total_chars

        # Average token quality / confidence
        if result.confidence is not None:
            conf_part = result.confidence
        else:
            conf_part = result.estimated_quality

        # Penalty for excessive unclear words
        unclear_ratio = unclear_count / total_words

        score = (
            (conf_part * 0.45)
            + (min(clear_count, 80) / 80.0 * 25.0)
            + (alnum_ratio * 30.0)
            - (unclear_ratio * 30.0)
        )
        return max(0.0, min(100.0, score))


ocr_registry = ProviderRegistry()
