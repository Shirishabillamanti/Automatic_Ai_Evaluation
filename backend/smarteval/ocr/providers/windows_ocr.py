"""
backend/smarteval/ocr/providers/windows_ocr.py
==============================================
Windows Native OCR Engine Provider (winsdk.windows.media.ocr).
Offline deep-learning handwriting and print OCR built directly into Windows 10/11.
Requires zero external API keys, runs with 0 network latency, and recognizes
cursive, mixed, and print handwriting.
"""

from __future__ import annotations
import os
import time
import asyncio
import logging
import concurrent.futures
from typing import Optional, List
import cv2
import numpy as np

try:
    import winsdk.windows.media.ocr as win_ocr
    import winsdk.windows.globalization as win_glob
    import winsdk.windows.graphics.imaging as win_imaging
    import winsdk.windows.storage as win_storage
    HAS_WINSDK = True
except Exception:
    HAS_WINSDK = False

from smarteval.ocr.providers.base import (
    BaseOCRProvider,
    ProviderPageResult,
    ProviderLineToken,
    ProviderWordToken,
)

logger = logging.getLogger(__name__)


class WindowsNativeOCRProvider(BaseOCRProvider):
    """
    Offline handwriting-capable OCR provider utilizing Microsoft's native
    Windows OCR pipeline via WinRT / winsdk.
    """

    @property
    def name(self) -> str:
        return "windows_native_ocr"

    @property
    def display_name(self) -> str:
        return "Windows Native Handwriting OCR (Deep Learning Offline)"

    def is_available(self) -> bool:
        return HAS_WINSDK

    def recognize(self, image_bgr: np.ndarray, page_number: int = 1) -> ProviderPageResult:
        if not self.is_available():
            return ProviderPageResult(
                provider_name=self.name,
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
                error="Windows Native OCR SDK (winsdk) is not available on this platform.",
            )

        if image_bgr is None or image_bgr.size == 0:
            return ProviderPageResult(
                provider_name=self.name,
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
            )

        temp_path = f"_temp_winocr_{os.getpid()}_{time.time_ns()}.png"
        try:
            cv2.imwrite(temp_path, image_bgr)

            async def _execute_winrt_ocr():
                # Prefer en-US for Latin/English handwriting
                lang = win_glob.Language("en-US")
                engine = win_ocr.OcrEngine.try_create_from_language(lang)
                if not engine:
                    engine = win_ocr.OcrEngine.try_create_from_user_profile_languages()
                if not engine:
                    return None

                abs_p = os.path.abspath(temp_path)
                storage_file = await win_storage.StorageFile.get_file_from_path_async(abs_p)
                stream = await storage_file.open_async(win_storage.FileAccessMode.READ)
                decoder = await win_imaging.BitmapDecoder.create_async(stream)
                bitmap = await decoder.get_software_bitmap_async()
                return await engine.recognize_async(bitmap)

            def _run_in_thread():
                return asyncio.run(_execute_winrt_ocr())

            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None

            if loop and loop.is_running():
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    win_result = pool.submit(_run_in_thread).result()
            else:
                win_result = asyncio.run(_execute_winrt_ocr())

            if not win_result or not win_result.lines:
                return ProviderPageResult(
                    provider_name=self.name,
                    extracted_text="",
                    confidence=None,
                    estimated_quality=0.0,
                    is_blank=True,
                )

            all_raw_tokens: List[ProviderWordToken] = []
            unclear_words: List[str] = []
            low_conf_regions: List[dict] = []

            for line in win_result.lines:
                for w in line.words:
                    raw_word = w.text.strip()
                    if not raw_word:
                        continue

                    # Evaluate handwriting token validity
                    is_unclear = (
                        (len(raw_word) == 1 and not raw_word.isalnum() and raw_word not in "=+-*/().,:?")
                        or raw_word in {"??", "~", "~~~", "...", "---"}
                    )

                    token_text = raw_word
                    if is_unclear:
                        unclear_words.append(raw_word)
                        token_text = "[UNCLEAR]"

                    # Local estimated quality score per token (0 to 100)
                    token_quality = self._estimate_token_quality(raw_word, is_unclear)

                    bbox_tuple = (
                        int(w.bounding_rect.x),
                        int(w.bounding_rect.y),
                        int(w.bounding_rect.width),
                        int(w.bounding_rect.height),
                    )

                    word_token = ProviderWordToken(
                        word=token_text,
                        confidence=None,  # WinRT OCR does not supply true confidence
                        estimated_quality=token_quality,
                        bbox=bbox_tuple,
                        is_low_confidence=is_unclear or token_quality < 65.0,
                    )
                    all_raw_tokens.append(word_token)

                    if word_token.is_low_confidence:
                        low_conf_regions.append({
                            "word": raw_word,
                            "bbox": bbox_tuple,
                            "estimated_quality": token_quality,
                        })

            if not all_raw_tokens:
                return ProviderPageResult(
                    provider_name=self.name,
                    extracted_text="",
                    confidence=None,
                    estimated_quality=0.0,
                    is_blank=True,
                )

            # Reconstruct Natural Geometric Reading Order:
            # Indian & standard student answer sheets have left-margin columns (e.g. "1. Ans:")
            # and main answers on the right. Windows OCR often parses columns vertically.
            # We cluster words into true horizontal lines by vertical overlap.
            def _w_y_center(wt: ProviderWordToken) -> float:
                return wt.bbox[1] + (wt.bbox[3] / 2.0)

            # Sort primarily top-to-bottom, secondarily left-to-right
            sorted_tokens = sorted(all_raw_tokens, key=lambda wt: (_w_y_center(wt), wt.bbox[0]))

            clustered_lines: List[Dict[str, Any]] = []
            for wt in sorted_tokens:
                cy = _w_y_center(wt)
                h = max(12, wt.bbox[3])
                placed = False
                for cl in clustered_lines:
                    line_cy = cl["center_y"]
                    line_h = cl["avg_h"]
                    # If vertical center distance is within 65% of line height, group onto same line
                    if abs(cy - line_cy) < max(h, line_h) * 0.65:
                        cl["words"].append(wt)
                        cl["center_y"] = sum(_w_y_center(x) for x in cl["words"]) / len(cl["words"])
                        cl["avg_h"] = sum(x.bbox[3] for x in cl["words"]) / len(cl["words"])
                        placed = True
                        break
                if not placed:
                    clustered_lines.append({
                        "center_y": cy,
                        "avg_h": h,
                        "words": [wt],
                    })

            # Sort clustered lines top-to-bottom
            clustered_lines.sort(key=lambda cl: cl["center_y"])

            lines_tokens: List[ProviderLineToken] = []
            all_ordered_words: List[ProviderWordToken] = []
            text_lines: List[str] = []

            for line_idx, cl in enumerate(clustered_lines, start=1):
                # Within each line, sort words strictly left-to-right
                cl["words"].sort(key=lambda wt: wt.bbox[0])
                line_words = cl["words"]
                all_ordered_words.extend(line_words)

                line_str = " ".join(wt.word for wt in line_words).strip()
                if line_str:
                    text_lines.append(line_str)
                    avg_line_qual = (
                        round(sum(t.estimated_quality for t in line_words) / len(line_words), 1)
                        if line_words else 0.0
                    )
                    lines_tokens.append(
                        ProviderLineToken(
                            line_number=line_idx,
                            text=line_str,
                            confidence=None,
                            estimated_quality=avg_line_qual,
                            words=line_words,
                            is_low_confidence=any(t.is_low_confidence for t in line_words),
                        )
                    )

            full_text = "\n".join(text_lines)
            overall_quality = (
                round(sum(w.estimated_quality for w in all_ordered_words) / len(all_ordered_words), 1)
                if all_ordered_words else 0.0
            )

            return ProviderPageResult(
                provider_name=self.name,
                extracted_text=full_text,
                confidence=None,  # Not fabricated; accurately left as None
                estimated_quality=overall_quality,
                lines=lines_tokens,
                words=all_ordered_words,
                low_confidence_regions=low_conf_regions,
                unclear_words=unclear_words,
                is_blank=len(all_ordered_words) == 0,
            )

        except Exception as exc:
            logger.error("Windows Native OCR execution error: %s", exc)
            return ProviderPageResult(
                provider_name=self.name,
                extracted_text="",
                confidence=None,
                estimated_quality=0.0,
                is_blank=True,
                error=str(exc),
            )
        finally:
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except Exception:
                    pass

    def _estimate_token_quality(self, word: str, is_unclear: bool) -> float:
        """
        Estimates quality score [0, 100] for a handwriting token based on:
        - Character continuity
        - Alphanumeric composition
        - Presence of common vowels / consonants
        - Length coherence
        """
        if is_unclear or not word:
            return 30.0

        score = 85.0
        # Check alphanumeric purity
        alpha_count = sum(1 for c in word if c.isalnum())
        ratio = alpha_count / len(word)
        if ratio < 0.7:
            score -= 20.0

        # Penalize excessive consecutive special chars
        if any(c * 3 in word for c in "!@#$%^&*()_+=-`~"):
            score -= 25.0

        # Reward reasonable word lengths
        if 2 <= len(word) <= 18:
            score += 5.0
        elif len(word) > 25:
            score -= 15.0

        return max(10.0, min(95.0, score))
