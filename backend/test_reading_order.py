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

# Group all words into lines by Y-coordinate proximity
all_words = res.words[:]
# Sort all words primarily by vertical center (y + h/2)
def word_y_center(w):
    return w.bbox[1] + (w.bbox[3] / 2.0)

all_words.sort(key=lambda w: (word_y_center(w), w.bbox[0]))

# Cluster into lines: two words belong to the same line if their vertical overlap or delta is small
lines = []
for w in all_words:
    cy = word_y_center(w)
    h = max(12, w.bbox[3])
    placed = False
    for line in lines:
        line_cy = line["center_y"]
        line_h = line["avg_h"]
        # If vertical distance between centers is less than 0.6 * max line height
        if abs(cy - line_cy) < max(h, line_h) * 0.65:
            line["words"].append(w)
            # Update running average center_y and avg_h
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

# Sort lines from top to bottom
lines.sort(key=lambda l: l["center_y"])

# Within each line, sort words from left to right (by bbox x)
reconstructed_text_lines = []
for l in lines:
    l["words"].sort(key=lambda w: w.bbox[0])
    line_str = " ".join(w.word for w in l["words"]).strip()
    if line_str:
        reconstructed_text_lines.append(line_str)

reconstructed_doc = "\n".join(reconstructed_text_lines)
print("=== RECONSTRUCTED NATURAL READING ORDER TEXT ===")
print(reconstructed_doc)
