import pypdf
import os

pdf_path = r"backend/uploads/pages/job_167625fa6668/original_upload.pdf"
reader = pypdf.PdfReader(pdf_path)
print(f"Total pages: {len(reader.pages)}")

for idx, page in enumerate(reader.pages):
    text = page.extract_text()
    images = list(page.images)
    print(f"Page {idx+1}: text length = {len(text) if text else 0}, images count = {len(images)}")
    if text:
        print(f"  Sample text: {text[:150]!r}")
    for img_idx, img in enumerate(images):
        print(f"  Image {img_idx+1}: name={img.name}, length={len(img.data)}")
