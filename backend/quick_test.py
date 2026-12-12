import os
import sys

backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from smarteval.ocr.preprocessing import safe_read_image
from smarteval.ocr.providers.windows_ocr import WindowsNativeOCRProvider

print("Loading test image...", flush=True)
test_img_path = os.path.join(backend_dir, "uploads", "pages", "job_c11a4b8bd040", "original_upload.png")
img = safe_read_image(test_img_path)
print(f"Image shape: {img.shape}", flush=True)

win_prov = WindowsNativeOCRProvider()
print("Calling win_prov.recognize...", flush=True)
res = win_prov.recognize(img, page_number=1)
print(f"Recognized {len(res.lines)} lines, {len(res.words)} words!", flush=True)
print("First 3 lines:", flush=True)
for l in res.lines[:3]:
    print(" ", l.text, flush=True)
