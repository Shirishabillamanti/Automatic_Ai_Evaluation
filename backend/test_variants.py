import os
import sys

backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from smarteval.ocr.preprocessing import generate_all_preprocessing_variants, safe_read_image
from smarteval.ocr.providers.windows_ocr import WindowsNativeOCRProvider

pages_dir = os.path.join(backend_dir, "uploads", "pages")
job = "job_c11a4b8bd040"
job_path = os.path.join(pages_dir, job)
test_img_path = os.path.join(job_path, "original_upload.png")
img_bgr = safe_read_image(test_img_path)

variants = generate_all_preprocessing_variants(img_bgr)
win_provider = WindowsNativeOCRProvider()

for name, var_img in variants.items():
    res = win_provider.recognize(var_img, page_number=1)
    txt = res.extracted_text
    print(f"=== VARIANT: {name} ===")
    print(f"Lines: {len(res.lines)}, Words: {len(res.words)}, EstQuality: {res.estimated_quality}")
    print(txt[:300])
    print("------------------------------------------\n")
