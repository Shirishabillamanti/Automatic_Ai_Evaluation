"""
backend/smarteval/ocr/providers/__init__.py
==========================================
Modular OCR Engine Providers Package.
"""

from smarteval.ocr.providers.base import (
    BaseOCRProvider,
    ProviderPageResult,
    ProviderLineToken,
    ProviderWordToken,
)
from smarteval.ocr.providers.trocr_provider import TrOCRHandwritingProvider
from smarteval.ocr.providers.windows_ocr import WindowsNativeOCRProvider
from smarteval.ocr.providers.google_vision import GoogleVisionOCRProvider
from smarteval.ocr.providers.azure_vision import AzureDocumentIntelligenceProvider
from smarteval.ocr.providers.tesseract_provider import TesseractOCRProvider
from smarteval.ocr.providers.registry import ProviderRegistry, ocr_registry

__all__ = [
    "BaseOCRProvider",
    "ProviderPageResult",
    "ProviderLineToken",
    "ProviderWordToken",
    "TrOCRHandwritingProvider",
    "WindowsNativeOCRProvider",
    "GoogleVisionOCRProvider",
    "AzureDocumentIntelligenceProvider",
    "TesseractOCRProvider",
    "ProviderRegistry",
    "ocr_registry",
]
