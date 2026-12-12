import os
import sys

backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from smarteval.ocr.preprocessing import safe_read_image
from smarteval.ocr.providers.windows_ocr import WindowsNativeOCRProvider

img_path = "backend/uploads/pages/job_c11a4b8bd040/original_upload.png"
img = safe_read_image(img_path)
provider = WindowsNativeOCRProvider()
res = provider.recognize(img, page_number=1)

print(f"Total lines: {len(res.lines)}")
for idx, l in enumerate(res.lines[:25]):
    # Compute line bounding box from its words
    if l.words:
        min_x = min(w.bbox[0] for w in l.words)
        min_y = min(w.bbox[1] for w in l.words)
        max_x = max(w.bbox[0] + w.bbox[2] for w in l.words)
        max_y = max(w.bbox[1] + w.bbox[3] for w in l.words)
        print(f"Line {idx+1:2d} [y={min_y:4d}, x={min_x:4d}, w={max_x-min_x:4d}, h={max_y-min_y:3d}]: {l.text}")
    else:
        print(f"Line {idx+1:2d}: {l.text}")
