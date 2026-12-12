"""
backend/test_e2e_ingestion_ocr.py
=================================
Comprehensive End-to-End Test Suite for:
1. Question Paper Ingestion (Image, Scanned PDF, Multi-page PDF, Text Re-parse)
2. Answer Sheet Ingestion & OCR (Real uploaded handwritten image, Multi-image upload, Multi-page PDF, Continuation)
3. Before vs After OCR comparison on real handwritten sheet (job_117cce0a9f53/page_1.png)
"""
import os
import sys
import time
import io
import json
import urllib.request
import urllib.error
import mimetypes
import uuid
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

BASE_URL = "http://127.0.0.1:8000"

def multipart_post(url: str, fields: dict, file_tuples: list, timeout: int = 300):
    """
    file_tuples: list of (field_name, filename, content_bytes, content_type)
    """
    boundary = f"----SmartEvalBoundary{uuid.uuid4().hex}"
    body = bytearray()

    for k, v in fields.items():
        if v is None:
            continue
        body.extend(f"--{boundary}\r\n".encode())
        body.extend(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode())
        body.extend(f"{v}\r\n".encode())

    for field_name, filename, content_bytes, content_type in file_tuples:
        body.extend(f"--{boundary}\r\n".encode())
        body.extend(
            f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'.encode()
        )
        body.extend(f"Content-Type: {content_type}\r\n\r\n".encode())
        body.extend(content_bytes)
        body.extend(b"\r\n")

    body.extend(f"--{boundary}--\r\n".encode())

    req = urllib.request.Request(url, data=bytes(body), method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def make_text_image_bytes(lines, width=1400, height=1100, fmt="PNG"):
    img = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 28)
    except Exception:
        font = ImageFont.load_default()
    y = 70
    for line in lines:
        draw.text((70, y), line, fill=(20, 20, 20), font=font)
        y += 52
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue(), img


def main():
    print("=" * 75)
    print("SMARTEVAL END-TO-END INGESTION & OCR VERIFICATION")
    print("=" * 75)

    # ---------------------------------------------------------
    # TEST 1: Question Paper Image Upload
    # ---------------------------------------------------------
    qp_p1_lines = [
        "GIET UNIVERSITY - MID TERM EXAMINATION",
        "Part A",
        "Q1. Explain the primary functions of an Operating System. [5]",
        "1(a) Define Process Control Block (PCB). [5]",
        "1(b) Differentiate between Paging and Segmentation. [5]",
    ]
    qp_p2_lines = [
        "Part B",
        "Q2. Explain Deadlock Prevention and Bankers Algorithm. [10]",
        "Q3. Contrast TCP and UDP protocols with examples. [10]",
    ]
    qp_img1_bytes, qp_pil1 = make_text_image_bytes(qp_p1_lines)
    _, qp_pil2 = make_text_image_bytes(qp_p2_lines)

    t0 = time.time()
    res_qp_img = multipart_post(
        f"{BASE_URL}/api/evaluation/parse-question-paper",
        {},
        [("file", "qp_page1.png", qp_img1_bytes, "image/png")],
    )
    print(f"\n[TEST 1] QP Image Upload ({time.time()-t0:.2f}s):")
    print(f"  success={res_qp_img['success']}, detected={res_qp_img['detected_count']}, total_marks={res_qp_img['total_marks']}, engine={res_qp_img.get('ocr_engine')}")
    for q in res_qp_img["questions"]:
        sub = f"({q['sub_question']})" if q.get("sub_question") else ""
        print(f"    Q{q['question_number']}{sub} [{q['max_marks']}m]: {q['question_text']}")

    # ---------------------------------------------------------
    # TEST 2: Multi-page Scanned Question Paper PDF Upload
    # ---------------------------------------------------------
    pdf_buf = io.BytesIO()
    qp_pil1.save(pdf_buf, format="PDF", save_all=True, append_images=[qp_pil2])
    qp_pdf_bytes = pdf_buf.getvalue()

    t0 = time.time()
    res_qp_pdf = multipart_post(
        f"{BASE_URL}/api/evaluation/parse-question-paper",
        {},
        [("file", "qp_multipage_scanned.pdf", qp_pdf_bytes, "application/pdf")],
    )
    print(f"\n[TEST 2] Multi-Page Scanned QP PDF Upload ({time.time()-t0:.2f}s):")
    print(f"  success={res_qp_pdf['success']}, pages={res_qp_pdf.get('page_count')}, detected={res_qp_pdf['detected_count']}, total_marks={res_qp_pdf['total_marks']}, is_scanned={res_qp_pdf.get('is_scanned')}")
    for q in res_qp_pdf["questions"]:
        sub = f"({q['sub_question']})" if q.get("sub_question") else ""
        print(f"    Q{q['question_number']}{sub} [{q['max_marks']}m] (sec={q.get('section','')}): {q['question_text']}")

    # ---------------------------------------------------------
    # TEST 3: Re-Parse Edited Question Paper Text
    # ---------------------------------------------------------
    req_body = json.dumps({
        "extracted_text": "Q1. What is Virtual Memory? [5]\nQ2. Explain Semaphore and Mutex. [10]",
        "filename": "edited_qp.txt"
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE_URL}/api/evaluation/parse-question-paper-text",
        data=req_body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        res_reparse = json.loads(resp.read().decode("utf-8"))
    print(f"\n[TEST 3] Re-Parse Edited QP Text: detected={res_reparse['detected_count']}, total_marks={res_reparse['total_marks']}")

    # ---------------------------------------------------------
    # TEST 4: Real Handwritten Answer Sheet OCR (job_117cce0a9f53/page_1.png)
    # ---------------------------------------------------------
    real_img_path = os.path.join(os.path.dirname(__file__), "uploads", "pages", "job_117cce0a9f53", "page_1.png")
    with open(real_img_path, "rb") as f:
        real_img_bytes = f.read()

    t0 = time.time()
    res_real_winrt = multipart_post(
        f"{BASE_URL}/api/ocr/upload",
        {"roll_number": "CS2026-01", "student_name": "Real Handwritten Test", "provider": "windows_native_ocr"},
        [("file", "real_handwritten.png", real_img_bytes, "image/png")],
    )
    print(f"\n[TEST 4a] Real Handwritten Sheet (WinRT on improved preprocessing) ({time.time()-t0:.2f}s):")
    print(f"  success={res_real_winrt['success']}, engine={res_real_winrt['engine_used']}, pages={res_real_winrt['total_pages']}, chars={len(res_real_winrt['extracted_text'])}")
    print(f"  variant={res_real_winrt['pages'][0].get('selected_preprocessing')}, answers_segmented={len(res_real_winrt.get('answers', []))}")
    print(f"  preview: {res_real_winrt['extracted_text'][:300]!r}")

    # ---------------------------------------------------------
    # TEST 5: Multi-Image Answer Sheet Upload (2 pages + continuation)
    # ---------------------------------------------------------
    ans_p1_bytes, ans_pil1 = make_text_image_bytes([
        "Q1. Explain Operating System.",
        "An Operating System manages hardware resources like CPU and memory.",
        "It schedules processes and handles I/O devices.",
    ], fmt="JPEG")
    ans_p2_bytes, ans_pil2 = make_text_image_bytes([
        "(cont.) It also provides file system management and security.",
        "Q2. Define PCB.",
        "A Process Control Block stores process state and program counter.",
    ], fmt="JPEG")

    t0 = time.time()
    res_multi_img = multipart_post(
        f"{BASE_URL}/api/ocr/upload",
        {"roll_number": "CS2026-02", "student_name": "Multi Image Test", "provider": "windows_native_ocr"},
        [
            ("files", "page1.jpg", ans_p1_bytes, "image/jpeg"),
            ("files", "page2.jpg", ans_p2_bytes, "image/jpeg"),
        ],
    )
    print(f"\n[TEST 5] Multi-Image Answer Sheet Upload (2 JPGs -> 1 Job) ({time.time()-t0:.2f}s):")
    print(f"  success={res_multi_img['success']}, total_pages={res_multi_img['total_pages']}, answers={len(res_multi_img.get('answers', []))}")
    for ans in res_multi_img.get("answers", []):
        print(f"    Q{ans['question_number']} (pages={ans['page_numbers']}): {ans['answer_text'][:120]!r}")

    # ---------------------------------------------------------
    # TEST 6: Multi-Page PDF Answer Sheet Upload
    # ---------------------------------------------------------
    ans_pdf_buf = io.BytesIO()
    ans_pil1.save(ans_pdf_buf, format="PDF", save_all=True, append_images=[ans_pil2])
    ans_pdf_bytes = ans_pdf_buf.getvalue()

    t0 = time.time()
    res_ans_pdf = multipart_post(
        f"{BASE_URL}/api/ocr/upload",
        {"roll_number": "CS2026-03", "student_name": "Multi Page PDF Test", "provider": "windows_native_ocr"},
        [("file", "student_script_2pages.pdf", ans_pdf_bytes, "application/pdf")],
    )
    print(f"\n[TEST 6] Multi-Page PDF Answer Sheet Upload ({time.time()-t0:.2f}s):")
    print(f"  success={res_ans_pdf['success']}, total_pages={res_ans_pdf['total_pages']}, answers={len(res_ans_pdf.get('answers', []))}")
    for ans in res_ans_pdf.get("answers", []):
        print(f"    Q{ans['question_number']} (pages={ans['page_numbers']}): {ans['answer_text'][:120]!r}")

    print("\n[✓] ALL E2E TESTS COMPLETED!")


if __name__ == "__main__":
    main()
