import os
import shutil
import glob

print("Checking Tesseract locations:")
candidates = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    os.path.expanduser(r"~\AppData\Local\Programs\Tesseract-OCR\tesseract.exe"),
    r"C:\tesseract\tesseract.exe",
    r"C:\tools\tesseract\tesseract.exe",
]
for c in candidates:
    print(f"  {c} -> {os.path.exists(c)}")

print(f"PATH tesseract: {shutil.which('tesseract')}")

# Also check if easyocr or any other package is installed in venv
try:
    import easyocr
    print("easyocr is installed!")
except ImportError:
    print("easyocr is NOT installed")

try:
    import pytesseract
    print("pytesseract is installed!")
except ImportError:
    print("pytesseract is NOT installed")
