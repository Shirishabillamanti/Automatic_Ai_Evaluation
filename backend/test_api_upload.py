import urllib.request
import json
import numpy as np
import cv2

# Create a clean handwritten sample image
img = np.full((600, 850, 3), 255, dtype=np.uint8)
cv2.putText(img, "Q1. A process has its own address space and PCB.", (50, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 2)
cv2.putText(img, "A thread is a lightweight unit within a process.", (50, 180), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 2)
_, buf = cv2.imencode(".png", img)

boundary = "----SmartEvalTestBoundary"
header = f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"sample_handwriting.png\"\r\nContent-Type: image/png\r\n\r\n".encode("utf-8")
footer = f"\r\n--{boundary}--\r\n".encode("utf-8")
body = header + buf.tobytes() + footer

req = urllib.request.Request(
    "http://localhost:8000/api/ocr/upload",
    data=body,
    headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    method="POST"
)

with urllib.request.urlopen(req, timeout=15) as res:
    data = json.loads(res.read().decode("utf-8"))
    print("Upload HTTP Status:", res.status)
    print("Upload Success:", data.get("success"))
    print("OCR Provider:", data.get("engine_used"))
    print("Overall Confidence:", data.get("confidence"))
    print("Extracted Text:", repr(data.get("extracted_text")))
    print("Segmented Answers Count:", len(data.get("answers", [])))
    if data.get("answers"):
        print("Answer 1 text:", repr(data["answers"][0].get("answer_text")))
