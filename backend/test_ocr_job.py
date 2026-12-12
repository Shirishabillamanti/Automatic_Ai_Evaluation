import os
import sys

backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from smarteval.ocr.providers.registry import ocr_registry
from smarteval.ocr.engine import ocr_engine
from smarteval.ocr.preprocessing import safe_read_image
from smarteval.ocr.segmentation import answer_segmenter

print("=== OCR REGISTRY STATUS ===")
for p in ocr_registry.list_all_providers():
    print(f"Provider: {p.get('name')}, Display: {p.get('display_name')}, Available: {p.get('is_available')}")
active = ocr_registry.get_preferred_handwriting_provider()
print(f"Active Preferred Provider: {active.name if active else None}")

# Check files in uploads
pages_dir = os.path.join(backend_dir, "uploads", "pages")
if os.path.exists(pages_dir):
    jobs = os.listdir(pages_dir)
    print(f"\nFound {len(jobs)} jobs in {pages_dir}")
    # Inspect the last 4 jobs
    for job in jobs[-4:]:
        job_path = os.path.join(pages_dir, job)
        if os.path.isdir(job_path):
            files = os.listdir(job_path)
            print(f"\n==========================================")
            print(f"--- Job {job} ---")
            print(f"Files: {files}")
            test_img_path = None
            for cand in ["original_upload.png", "page_1.png", "page_1_original.png"]:
                if cand in files:
                    test_img_path = os.path.join(job_path, cand)
                    break
            if test_img_path:
                print(f"Reading image {test_img_path}...")
                img_bgr = safe_read_image(test_img_path)
                if img_bgr is None:
                    print("Could not load image!")
                    continue
                print(f"Loaded image shape: {img_bgr.shape}")
                res = ocr_engine.process_page_image(img_bgr, page_number=1)
                print(f"Confidence: {res.average_confidence}, Quality: {res.estimated_quality}, Tier: {res.quality_tier}")
                print(f"Selected Variant: {res.selected_preprocessing}")
                print("Extracted Text:")
                print("--------------------------------------------------")
                print(res.original_text)
                print("--------------------------------------------------")
                
                # Test segmentation
                segmented = answer_segmenter.segment_document([res])
                print(f"Segmented Answers Count: {len(segmented)}")
                for ans in segmented:
                    print(f"  Q: '{ans.get('question_number')}' (Certain: {ans.get('is_certain')}, Conf: {ans.get('confidence')}):")
                    snippet = ans.get('student_answer_text', '').replace('\n', ' ')
                    print(f"    Text: {snippet}")
