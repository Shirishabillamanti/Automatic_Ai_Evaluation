import os
import sys
import cv2

backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from smarteval.ocr.preprocessing import safe_read_image
from smarteval.ocr.providers.windows_ocr import WindowsNativeOCRProvider

img_path = "backend/uploads/pages/job_c11a4b8bd040/original_upload.png"
raw = safe_read_image(img_path)

# LAB Bilateral Smooth
lab = cv2.cvtColor(raw, cv2.COLOR_BGR2LAB)
l, a, b = cv2.split(lab)
filtered_l = cv2.bilateralFilter(l, d=5, sigmaColor=40, sigmaSpace=40)
lab_bilat = cv2.cvtColor(cv2.merge([filtered_l, a, b]), cv2.COLOR_LAB2BGR)

provider = WindowsNativeOCRProvider()
res = provider.recognize(lab_bilat, page_number=1)

all_words = res.words[:]
def word_y_center(w):
    return w.bbox[1] + (w.bbox[3] / 2.0)

all_words.sort(key=lambda w: (word_y_center(w), w.bbox[0]))

lines = []
for w in all_words:
    cy = word_y_center(w)
    h = max(12, w.bbox[3])
    placed = False
    for line in lines:
        line_cy = line["center_y"]
        line_h = line["avg_h"]
        if abs(cy - line_cy) < max(h, line_h) * 0.65:
            line["words"].append(w)
            line["center_y"] = sum(word_y_center(x) for x in line["words"]) / len(line["words"])
            line["avg_h"] = sum(x.bbox[3] for x in line["words"]) / len(line["words"])
            placed = True
            break
    if not placed:
        lines.append({
            "center_y": cy,
            "avg_h": h,
            "words": [w]
        })

lines.sort(key=lambda l: l["center_y"])
for l in lines:
    l["words"].sort(key=lambda w: w.bbox[0])
    line_str = " ".join(w.word for w in l["words"]).strip()
    if line_str:
        print(line_str)
