import os
import sys
import cv2
import numpy as np

backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from smarteval.ocr.preprocessing import safe_read_image, to_grayscale
from smarteval.ocr.providers.windows_ocr import WindowsNativeOCRProvider

img_path = "backend/uploads/pages/job_c11a4b8bd040/original_upload.png"
raw = safe_read_image(img_path)
provider = WindowsNativeOCRProvider()

def test_pipeline(name, img):
    res = provider.recognize(img, page_number=1)
    txt = res.extracted_text
    words_count = len(res.words)
    # Check key words in Java answer
    keywords = ["programming", "language", "features", "inheritance", "polymorphism", "classes", "objects", "independent", "security", "robust", "overloading", "overriding", "platform", "methods", "animal", "single"]
    found = [k for k in keywords if k in txt.lower()]
    print(f"\n[{name}] Words: {words_count}, Keywords found ({len(found)}/{len(keywords)}): {found}")
    return txt

# 1. Raw original
test_pipeline("1. Raw Original", raw)

# 2. Resized 1.5x + Unsharp Mask
h, w = raw.shape[:2]
up = cv2.resize(raw, (int(w * 1.5), int(h * 1.5)), interpolation=cv2.INTER_LANCZOS4)
gaussian = cv2.GaussianBlur(up, (0, 0), 2.0)
unsharp = cv2.addWeighted(up, 1.5, gaussian, -0.5, 0)
test_pipeline("2. 1.5x Upscaled + Unsharp Mask", unsharp)

# 3. LAB Luminance CLAHE (Gentle clipLimit 1.5)
lab = cv2.cvtColor(raw, cv2.COLOR_BGR2LAB)
l, a, b = cv2.split(lab)
clahe = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(8, 8))
cl = clahe.apply(l)
lab_clahe = cv2.cvtColor(cv2.merge([cl, a, b]), cv2.COLOR_LAB2BGR)
test_pipeline("3. LAB Gentle CLAHE", lab_clahe)

# 4. Grayscale with slight contrast stretch
gray = to_grayscale(raw)
norm = cv2.normalize(gray, None, alpha=10, beta=245, norm_type=cv2.NORM_MINMAX)
test_pipeline("4. Grayscale Normalized", norm)

# 5. Bilateral filter on LAB
filtered_l = cv2.bilateralFilter(l, d=5, sigmaColor=40, sigmaSpace=40)
lab_bilat = cv2.cvtColor(cv2.merge([filtered_l, a, b]), cv2.COLOR_LAB2BGR)
test_pipeline("5. LAB Bilateral Smooth", lab_bilat)
