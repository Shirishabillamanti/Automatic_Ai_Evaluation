import os
import sys

backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from smarteval.ocr.engine import ocr_engine
from smarteval.ocr.preprocessing import safe_read_image
from smarteval.ocr.segmentation import answer_segmenter

pages_dir = os.path.join(backend_dir, "uploads", "pages")
job = "job_c11a4b8bd040"
job_path = os.path.join(pages_dir, job)
test_img_path = os.path.join(job_path, "original_upload.png")
img_bgr = safe_read_image(test_img_path)
res = ocr_engine.process_page_image(img_bgr, page_number=1)
segmented = answer_segmenter.segment_document([res])

print(f"Segmented Answers Count: {len(segmented)}")
for ans in segmented:
    print(f"Q: '{ans.get('question_number')}' | Page: {ans.get('page_numbers')}:")
    print("--- CONTENT ---")
    print(ans.get('answer_text'))
    print("---------------")
