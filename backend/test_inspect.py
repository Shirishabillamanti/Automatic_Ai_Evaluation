import os
import cv2

paths = [
    r"_test_pdf_extract\page_1.png",
    r"_test_pdf_extract\page_2.png",
    r"backend\uploads\pages\job_f855d239aadb\page_1.png",
    r"backend\uploads\pages\job_740e8c67fbea\page_1.png",
    r"backend\uploads\pages\job_c77cc6ab2394\page_1.png",
    r"backend\uploads\pages\job_0b5e863347ec\page_1.png",
    r"backend\uploads\pages\job_23556ef85904\page_1.png",
    r"backend\uploads\pages\job_167625fa6668\page_1.png",
]

for p in paths:
    if os.path.exists(p):
        img = cv2.imread(p)
        if img is not None:
            print(f"{p}: Shape={img.shape}, Size={os.path.getsize(p)} bytes")
        else:
            with open(p, "rb") as f:
                header = f.read(16)
            print(f"{p}: cv2.imread returned None, Header={header}")
    else:
        print(f"{p}: Not found")
