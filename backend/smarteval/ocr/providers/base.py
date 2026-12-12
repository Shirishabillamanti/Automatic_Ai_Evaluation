"""
backend/smarteval/ocr/providers/base.py
=======================================
Base abstractions and standardized data structures for OCR engines and handwriting providers.
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any, Tuple
import numpy as np


@dataclass
class ProviderWordToken:
    """Individual word recognized by an OCR provider."""
    word: str
    confidence: Optional[float] = None  # Provider true confidence (0-100), or None if not reported
    estimated_quality: float = 0.0      # Local feature-based quality estimation
    bbox: Tuple[int, int, int, int] = (0, 0, 0, 0)  # x, y, width, height
    is_low_confidence: bool = False


@dataclass
class ProviderLineToken:
    """Single line of recognized handwriting or text."""
    line_number: int
    text: str
    confidence: Optional[float] = None
    estimated_quality: float = 0.0
    words: List[ProviderWordToken] = field(default_factory=list)
    is_low_confidence: bool = False


@dataclass
class ProviderPageResult:
    """Standardized output from an OCR provider for a single answer page."""
    provider_name: str
    extracted_text: str
    confidence: Optional[float] = None  # None if provider does not report true confidence
    estimated_quality: float = 0.0      # Estimated score [0, 100] based on image/lexical features
    lines: List[ProviderLineToken] = field(default_factory=list)
    words: List[ProviderWordToken] = field(default_factory=list)
    low_confidence_regions: List[Dict[str, Any]] = field(default_factory=list)
    unclear_words: List[str] = field(default_factory=list)
    is_blank: bool = False
    error: Optional[str] = None
    raw_response: Optional[Dict[str, Any]] = None
    selected_variant: str = "original"


class BaseOCRProvider(ABC):
    """Abstract interface that all handwriting and document OCR providers must implement."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier string (e.g., 'windows_native_ocr', 'google_vision', 'tesseract')."""
        pass

    @property
    @abstractmethod
    def display_name(self) -> str:
        """Human-readable provider title for UI display."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Returns True if the engine, binaries, or credentials are valid and ready."""
        pass

    @abstractmethod
    def recognize(self, image_bgr: np.ndarray, page_number: int = 1) -> ProviderPageResult:
        """Processes an image and returns a standardized ProviderPageResult."""
        pass
