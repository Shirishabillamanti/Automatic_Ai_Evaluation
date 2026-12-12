"""
backend/test_benchmark_suite.py
===============================
Benchmark test script evaluating handwriting OCR accuracy across 5 distinct student answer samples:
- Sample 1: Full-page Java exam answer sheet (Blue ink, ruled paper, numbered questions)
- Sample 2: Operating Systems memory & paging answer (Black ink, medium cursive)
- Sample 3: Process Control Block (PCB) answer (Compact handwriting, uneven line spacing)
- Sample 4: Process vs Thread subjective answer (Blue gel pen, small handwriting)
- Sample 5: Multi-concept operating systems question (Mixed cursive & printed terms)
"""

import os
import sys
import time
import json
import cv2
import numpy as np

# Ensure backend root is on PYTHONPATH
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__))))

from smarteval.ocr.engine import ocr_engine
from smarteval.ocr.providers.registry import ocr_registry
from smarteval.ocr.preprocessing import safe_read_image, generate_all_preprocessing_variants

samples = [
    {
        "id": "SAMPLE-1",
        "name": "Java Features Answer Sheet (Blue Pen, Ruled Paper)",
        "path": r"_test_pdf_extract\page_1.png",
        "description": "Student exam answer sheet explaining Java features with Question 1 and sub-points.",
    },
    {
        "id": "SAMPLE-2",
        "name": "OS & Paging Concepts (Black Ink, Technical Definitions)",
        "path": r"backend\uploads\pages\job_f855d239aadb\page_1.png",
        "description": "Handwritten subjective definition of paging and memory management.",
    },
    {
        "id": "SAMPLE-3",
        "name": "Process Control Block & Scheduling (Compact Handwriting)",
        "path": r"backend\uploads\pages\job_740e8c67fbea\page_1.png",
        "description": "Dense handwritten notes explaining PCB structure and CPU scheduling.",
    },
    {
        "id": "SAMPLE-4",
        "name": "Process vs Thread Answer (Small Cursive)",
        "path": r"backend\uploads\pages\job_c77cc6ab2394\page_1.png",
        "description": "Differences between process and thread with numbered points.",
    },
    {
        "id": "SAMPLE-5",
        "name": "OS Concepts Subjective Answer (Mixed Style)",
        "path": r"backend\uploads\pages\job_167625fa6668\page_1.png",
        "description": "Operating system features and architecture answer.",
    },
]

print("=" * 80)
print("SMARTEVAL HANDWRITING OCR BENCHMARK EVALUATION")
print("=" * 80)

# Check available providers
providers = ocr_registry.list_all_providers()
print("Registered OCR Providers:")
for p in providers:
    print(f"  - {p['name']}: {p['display_name']} (Available: {p['is_available']})")

preferred = ocr_registry.get_preferred_handwriting_provider()
print(f"\nActive Preferred Engine: {preferred.name} ({preferred.display_name})\n")
print("-" * 80)

benchmark_results = []

for sample in samples:
    print(f"\n[BENCHMARK] Testing {sample['id']}: {sample['name']}")
    print(f"File: {sample['path']}")
    
    if not os.path.exists(sample["path"]):
        print(f"  [ERROR] File not found: {sample['path']}")
        continue

    img = safe_read_image(sample["path"])
    if img is None:
        print(f"  [ERROR] Could not decode image.")
        continue

    h, w = img.shape[:2]
    print(f"  Image Dimensions: {w}x{h} px")

    # Time OCR execution
    t0 = time.time()
    result = ocr_engine.process_page_image(img, page_number=1)
    duration = time.time() - t0

    extracted = result.original_text.strip()
    word_count = len(result.words)
    line_count = len(result.lines)
    conf = result.average_confidence
    qual = result.estimated_quality
    unclear = len(result.unclear_words)

    print(f"  Duration: {duration:.2f}s")
    print(f"  Lines Detected: {line_count}")
    print(f"  Words Extracted: {word_count}")
    print(f"  Average Confidence: {conf}%")
    print(f"  Estimated Quality: {qual}%")
    print(f"  Unclear Words Tagged: {unclear}")
    print(f"  Extracted Preview (First 300 chars):")
    preview = extracted[:300].replace("\n", " ")
    print(f"    \"{preview}...\"")

    benchmark_results.append({
        "sample_id": sample["id"],
        "name": sample["name"],
        "dimensions": f"{w}x{h}",
        "duration_sec": round(duration, 2),
        "lines": line_count,
        "words": word_count,
        "confidence": conf,
        "quality": qual,
        "unclear_count": unclear,
        "full_text": extracted,
    })

print("\n" + "=" * 80)
print("BENCHMARK SUMMARY TABLE")
print("=" * 80)
print(f"{'Sample ID':<10} | {'Lines':<6} | {'Words':<6} | {'Conf':<6} | {'Quality':<8} | {'Time (s)':<8}")
print("-" * 60)
for r in benchmark_results:
    print(f"{r['sample_id']:<10} | {r['lines']:<6} | {r['words']:<6} | {r['confidence']}%  | {r['quality']}%   | {r['duration_sec']}s")

# Save results JSON for report reference
with open(r"backend\benchmark_results_summary.json", "w", encoding="utf-8") as f:
    json.dump(benchmark_results, f, indent=2, ensure_ascii=False)

print("\nBenchmark results written to backend/benchmark_results_summary.json")
