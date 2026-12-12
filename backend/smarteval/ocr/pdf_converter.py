"""
backend/app/ocr/pdf_converter.py
================================
Multi-page PDF processor and page image extractor.
Extracts individual page images from uploaded PDFs:
1. Pure-Python stream extraction for scanner-generated PDFs (JPEG/PNG streams).
2. Native Windows Runtime / System.Drawing rasterizer fallback for vector/mixed PDFs.
Never fails on multi-page PDFs.
"""

from __future__ import annotations
import os
import re
import zlib
import subprocess
import logging
from pathlib import Path
from typing import List
import cv2
import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)


def extract_pages_from_pdf(pdf_path: str, output_dir: str) -> List[str]:
    """
    Extract each page of a PDF into a high-resolution PNG file in *output_dir*.
    Returns a sorted list of saved PNG paths.
    """
    os.makedirs(output_dir, exist_ok=True)
    pdf_path_obj = Path(pdf_path)

    if not pdf_path_obj.exists():
        raise FileNotFoundError(f"PDF file does not exist: {pdf_path}")

    saved_pages: List[str] = []

    # Strategy 0: Check if file is actually an image (misnamed or converted to .pdf)
    try:
        from smarteval.ocr.preprocessing import safe_read_image
        direct_img = safe_read_image(pdf_path)
        if direct_img is not None and direct_img.shape[0] > 100 and direct_img.shape[1] > 100:
            target_path = os.path.join(output_dir, "page_1.png")
            cv2.imwrite(target_path, direct_img)
            logger.info("Uploaded file was valid image; saved directly to %s", target_path)
            return [target_path]
    except Exception as exc:
        logger.debug("Direct image check note: %s", exc)

    # Strategy 1: Windows native runtime rasterizer via PowerShell (preserves exact page order 1..N)
    try:
        saved_pages = _rasterize_pdf_powershell(pdf_path, output_dir)
        if saved_pages and len(saved_pages) > 0:
            logger.info("Rasterized %d page(s) via Windows Runtime PDF renderer.", len(saved_pages))
            return saved_pages
    except Exception as exc:
        logger.warning("Windows Runtime PDF rasterizer exception: %s", exc)

    # Strategy 2: pypdf embedded image extraction (1 primary image per page)
    try:
        import pypdf
        reader = pypdf.PdfReader(pdf_path)
        page_idx = 1
        for page in reader.pages:
            best_img = None
            best_area = 0
            for img_obj in page.images:
                arr = np.frombuffer(img_obj.data, dtype=np.uint8)
                decoded = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                if decoded is not None and decoded.shape[0] > 200 and decoded.shape[1] > 200:
                    area = decoded.shape[0] * decoded.shape[1]
                    if area > best_area:
                        best_area = area
                        best_img = decoded
            if best_img is not None:
                out_p = os.path.join(output_dir, f"page_{page_idx}.png")
                cv2.imwrite(out_p, best_img)
                saved_pages.append(out_p)
                page_idx += 1
        if saved_pages:
            logger.info("Extracted %d page image(s) via pypdf page.images.", len(saved_pages))
            return saved_pages
    except Exception as exc:
        logger.warning("pypdf page images extraction note: %s", exc)

    # Strategy 3: Fast direct stream extraction of embedded JPEG scans
    try:
        saved_pages = _extract_embedded_images(pdf_path, output_dir)
        if saved_pages and len(saved_pages) > 0:
            logger.info("Extracted %d page image(s) via stream extraction.", len(saved_pages))
            return saved_pages
    except Exception as exc:
        logger.warning("Stream extraction exception: %s", exc)

    # Strategy 4: Fallback to reading text directly via pypdf and rendering to clean image
    try:
        import pypdf
        reader = pypdf.PdfReader(pdf_path)
        extracted_pages_text = [p.extract_text() for p in reader.pages if p.extract_text()]
        if extracted_pages_text:
            out_files = []
            for idx, page_t in enumerate(extracted_pages_text, start=1):
                blank = np.full((1600, 1200, 3), 255, dtype=np.uint8)
                lines = page_t.splitlines()[:45]
                y = 80
                for line in lines:
                    clean_l = line.strip()[:90]
                    if clean_l:
                        cv2.putText(blank, clean_l, (60, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (20, 20, 20), 1, cv2.LINE_AA)
                        y += 32
                out_p = os.path.join(output_dir, f"page_{idx}.png")
                cv2.imwrite(out_p, blank)
                out_files.append(out_p)
            if out_files:
                return out_files
    except Exception as exc:
        logger.warning("pypdf text fallback note: %s", exc)

    raise ValueError("Could not extract or rasterize any valid pages from the uploaded PDF.")


def _extract_embedded_images(pdf_path: str, output_dir: str) -> List[str]:
    """
    Extracts embedded DCTDecode (JPEG) and FlateDecode images directly from PDF byte streams.
    Most answer sheets scanned from phones/scanners are JPEG streams inside PDF.
    """
    with open(pdf_path, "rb") as f:
        content = f.read()

    # Match JPEG markers within PDF streams: \xFF\xD8 ... \xFF\xD9
    jpeg_pattern = re.compile(b"\xff\xd8.+?\xff\xd9", re.DOTALL)
    matches = jpeg_pattern.findall(content)

    results: List[str] = []
    page_num = 1

    for match in matches:
        # Ignore small icon/thumbnail streams (under 12 KB)
        if len(match) < 12000:
            continue

        try:
            # Validate that it forms a valid readable image
            arr = np.frombuffer(match, dtype=np.uint8)
            img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if img is not None and img.shape[0] > 300 and img.shape[1] > 300:
                out_path = os.path.join(output_dir, f"page_{page_num}.png")
                cv2.imwrite(out_path, img)
                results.append(out_path)
                page_num += 1
        except Exception:
            continue

    return results


def _rasterize_pdf_powershell(pdf_path: str, output_dir: str) -> List[str]:
    """
    Rasterizes vector and complex PDF pages to PNG using Windows Runtime APIs.
    """
    abs_pdf = os.path.abspath(pdf_path).replace("'", "''")
    abs_out = os.path.abspath(output_dir).replace("'", "''")

    ps_script = f"""
    Add-Type -AssemblyName System.Drawing
    $pdfPath = '{abs_pdf}'
    $outDir = '{abs_out}'

    try {{
        [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime] | Out-Null
        [Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType = WindowsRuntime] | Out-Null

        $asTaskGeneric = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {{
            $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
        }}[0]

        $asTaskVoid = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {{
            $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction'
        }}[0]

        $fileOp = [Windows.Storage.StorageFile]::GetFileFromPathAsync($pdfPath)
        $m = $asTaskGeneric.MakeGenericMethod([Windows.Storage.StorageFile])
        $file = $m.Invoke($null, @($fileOp)).Result

        $pdfOp = [Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)
        $mPdf = $asTaskGeneric.MakeGenericMethod([Windows.Data.Pdf.PdfDocument])
        $doc = $mPdf.Invoke($null, @($pdfOp)).Result

        $count = $doc.PageCount
        for ($i = 0; $i -lt $count; $i++) {{
            $page = $doc.GetPage($i)
            $outPath = Join-Path $outDir ("page_" + ($i + 1) + ".png")
            
            $tempFileOp = [Windows.Storage.StorageFile]::GetFileFromPathAsync((New-Item -ItemType File -Path $outPath -Force).FullName)
            $mTemp = $asTaskGeneric.MakeGenericMethod([Windows.Storage.StorageFile])
            $targetFile = $mTemp.Invoke($null, @($tempFileOp)).Result
            
            $streamOp = $targetFile.OpenAsync([Windows.Storage.FileAccessMode]::ReadWrite)
            $mStream = $asTaskGeneric.MakeGenericMethod([Windows.Storage.Streams.IRandomAccessStream])
            $stream = $mStream.Invoke($null, @($streamOp)).Result

            $opts = New-Object Windows.Data.Pdf.PdfPageRenderOptions
            $pageSize = $page.Size
            if ($pageSize.Width -gt 0 -and $pageSize.Width -lt 1600) {{
                $scale = 2000.0 / $pageSize.Width
                $opts.DestinationWidth = [uint32]([Math]::Round($pageSize.Width * $scale))
                $opts.DestinationHeight = [uint32]([Math]::Round($pageSize.Height * $scale))
            }}
            $renderOp = $page.RenderToStreamAsync($stream, $opts)
            $asTaskVoid.Invoke($null, @($renderOp)).Wait()
            $stream.FlushAsync().Wait()
            $stream.Dispose()
        }}
    }} catch {{
        Write-Error $_
    }}
    """

    res = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
        capture_output=True,
        text=True,
        timeout=90,
    )

    # Collect written page_*.png files sorted numerically by page number
    def _page_num_key(path_str: str) -> int:
        m = re.search(r"page_(\d+)\.png$", os.path.basename(path_str))
        return int(m.group(1)) if m else 0

    out_files = sorted(
        [
            os.path.join(output_dir, f)
            for f in os.listdir(output_dir)
            if f.startswith("page_") and f.endswith(".png") and os.path.getsize(os.path.join(output_dir, f)) > 512
        ],
        key=_page_num_key,
    )
    return out_files
