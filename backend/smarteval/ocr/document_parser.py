"""
backend/smarteval/ocr/document_parser.py
========================================
Robust Multi-Format Document Parser for Question Papers & Answer Keys / Rubrics.
Supports PDF (digital and scanned), DOCX (paragraphs & tables), Images (PNG, JPG, WEBP via OCR),
XLSX, and plain text.
Extracts questions, sub-questions, maximum marks, model answers, rubric points, and keywords.
"""

from __future__ import annotations
import io
import os
import re
import zipfile
import logging
import xml.etree.ElementTree as ET
from typing import List, Dict, Any, Optional, Tuple

import cv2
import numpy as np
import openpyxl

logger = logging.getLogger(__name__)

# Common institution, exam, and section headers that should not be treated as question text
HEADER_FILTER = re.compile(
    r"^(?:.*\b(?:university|college|school|institute|department|faculty|board\s+of|"
    r"examination|mid[- ]?term|end[- ]?term|final\s+exam|internal\s+assessment|class\s+test|quiz)\b.*|"
    r"\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|\d{4}\s*[-–]\s*\d{2,4}|"
    r"(?:subject|course\s+code|course|branch|semester|date|duration|time\s*:|time\s+allowed|"
    r"max(?:imum)?\s+marks|total\s+marks|class\s*:|roll\s+no|"
    r"instructions?|note\s*:|all\s+questions\s+carry|answer\s+all|attempt\s+any|"
    r"section\s*[-–—]?\s*[a-z0-9]|part\s*[-–—]?\s*[a-z0-9]|"
    r"q\.?\s*no\.?\s*\||sl\.?\s*no\.?\s*\|))",
    re.IGNORECASE,
)

# Marks detection patterns
MARKS_PATTERNS = [
    re.compile(r"(?:\[|\()\s*(\d+(?:\.\d+)?)\s*(?:marks?|pts?|m)?\s*(?:\]|\))\s*$", re.IGNORECASE),
    re.compile(r"(?:\[|\()\s*(?:CO\d+|BL\d+|\bL\d\b)?[\s,]*(\d+(?:\.\d+)?)\s*(?:marks?|m)?[\s,]*(?:CO\d+|BL\d+|\bL\d\b)?\s*(?:\]|\))\s*$", re.IGNORECASE),
    re.compile(r"(?:marks?|points?)\s*[:=\-]\s*(\d+(?:\.\d+)?)\s*$", re.IGNORECASE),
    re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:marks?|pts?)\s*$", re.IGNORECASE),
    re.compile(r"\|\s*(\d+(?:\.\d+)?)\s*\|?\s*$", re.IGNORECASE),
]


def extract_marks(line: str) -> Tuple[float, str]:
    """Extracts marks from the end of a line or table cell and returns (marks, clean_text)."""
    for pat in MARKS_PATTERNS:
        m = pat.search(line)
        if m:
            try:
                marks = float(m.group(1))
                clean_line = line[:m.start()].strip()
                clean_line = re.sub(r"[\s\|\(\[\-\:]+$", "", clean_line).strip()
                return marks, clean_line
            except ValueError:
                pass
    return 10.0, line


def extract_text_from_image_bytes(content: bytes) -> str:
    """Decodes image bytes (with EXIF orientation) and runs OCR to extract text."""
    import tempfile
    from smarteval.ocr.preprocessing import safe_read_image
    from smarteval.ocr.engine import ocr_engine

    img = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp.write(content)
            tmp_path = tmp.name
        img = safe_read_image(tmp_path)
    finally:
        if "tmp_path" in locals() and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass

    if img is None:
        arr = np.frombuffer(content, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Could not decode image bytes.")

    # Use fast printed-capable WinRT OCR first for question papers, fallback to default if empty
    res = ocr_engine.process_page_image(img, 1, force_provider="windows_native_ocr")
    if res and res.original_text and res.original_text.strip():
        return res.original_text
    res_fb = ocr_engine.process_page_image(img, 1)
    if res_fb and res_fb.original_text:
        return res_fb.original_text
    return ""


def extract_text_from_docx_bytes(content: bytes) -> str:
    """Extracts text paragraphs and tables from a DOCX file byte stream."""
    text_pieces = []

    # Strategy 1: python-docx with full paragraph and table cell support
    try:
        import docx
        doc = docx.Document(io.BytesIO(content))
        # Paragraphs
        for p in doc.paragraphs:
            if p.text and p.text.strip():
                text_pieces.append(p.text.strip())
        # Tables
        for table in doc.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()]
                unique = []
                for c in cells:
                    if not unique or c != unique[-1]:
                        unique.append(c)
                if unique:
                    text_pieces.append(" | ".join(unique))
        if text_pieces:
            return "\n".join(text_pieces)
    except Exception as exc:
        logger.warning("python-docx parsing note: %s. Falling back to XML.", exc)

    # Strategy 2: Raw XML zipfile fallback
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            if "word/document.xml" in z.namelist():
                xml_content = z.read("word/document.xml")
                root = ET.fromstring(xml_content)
                ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
                for p in root.findall(".//w:p", ns):
                    p_texts = [node.text for node in p.findall(".//w:t", ns) if node.text]
                    if p_texts:
                        text_pieces.append("".join(p_texts))
    except Exception as exc:
        raise ValueError(f"Failed to read DOCX contents: {exc}")

    return "\n".join(text_pieces)


def extract_text_from_pdf_bytes(content: bytes) -> str:
    """
    Extracts text from PDF byte streams.
    Supports digital PDFs via pypdf and scanned/mixed PDFs via page rasterization + OCR.
    """
    extracted: List[str] = []
    num_pages = 0

    # Strategy 1: Digital PDF extraction with pypdf
    try:
        import pypdf
        reader = pypdf.PdfReader(io.BytesIO(content))
        num_pages = len(reader.pages)
        for page in reader.pages:
            t = page.extract_text()
            if t and t.strip():
                extracted.append(t.strip())
        total_chars = len("\n".join(extracted).strip())
        # Only short-circuit as digital PDF if most pages have meaningful text
        if extracted and total_chars > 30 and (num_pages <= 1 or len(extracted) >= max(1, num_pages // 2)):
            logger.info("Extracted digital PDF text (%d chars across %d/%d pages).", total_chars, len(extracted), num_pages)
            return "\n\n".join(extracted)
    except Exception as exc:
        logger.warning("pypdf extraction error: %s", exc)

    # Strategy 2: Scanned PDF fallback - rasterize pages in order and run OCR
    tmp_pdf_path = ""
    try:
        import tempfile
        from smarteval.ocr.pdf_converter import extract_pages_from_pdf
        from smarteval.ocr.preprocessing import safe_read_image
        from smarteval.ocr.engine import ocr_engine

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp_pdf:
            tmp_pdf.write(content)
            tmp_pdf_path = tmp_pdf.name

        with tempfile.TemporaryDirectory() as tmp_dir:
            page_pngs = extract_pages_from_pdf(tmp_pdf_path, tmp_dir)
            logger.info("Rasterized %d scanned PDF page(s) for OCR.", len(page_pngs))
            ocr_texts = []
            for idx, png in enumerate(page_pngs, start=1):
                img = safe_read_image(png)
                if img is not None:
                    res = ocr_engine.process_page_image(img, idx, force_provider="windows_native_ocr")
                    if not (res and res.original_text and res.original_text.strip()):
                        res = ocr_engine.process_page_image(img, idx)
                    if res and res.original_text and res.original_text.strip():
                        ocr_texts.append(res.original_text.strip())

            if ocr_texts:
                return "\n\n".join(ocr_texts)
    except Exception as exc:
        logger.warning("Scanned PDF OCR fallback note: %s", exc)
    finally:
        if tmp_pdf_path and os.path.exists(tmp_pdf_path):
            try:
                os.remove(tmp_pdf_path)
            except Exception:
                pass

    # Strategy 3: Stream string regex fallback
    for match in re.finditer(rb"\((.*?)\)\s*Tj", content):
        raw = match.group(1)
        try:
            extracted.append(raw.decode("utf-8", errors="ignore"))
        except Exception:
            pass

    return "\n".join(extracted)


def extract_rows_from_xlsx_bytes(content: bytes) -> List[List[Any]]:
    """Extracts cell rows from an XLSX workbook using openpyxl."""
    wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
    sheet = wb.active
    rows = []
    for row in sheet.iter_rows(values_only=True):
        if any(cell is not None for cell in row):
            rows.append(list(row))
    return rows


def parse_question_paper_text(text: str) -> List[Dict[str, Any]]:
    """
    Parses plain text of a question paper to extract question numbers,
    sub-questions, question body, and maximum marks.
    Handles tables (with pipes), numbered questions, question prefixes, and subquestions.
    """
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return []

    questions: List[Dict[str, Any]] = []
    current_q: Optional[Dict[str, Any]] = None
    current_section: str = ""
    section_pattern = re.compile(r"^(?:section|part)\s*[-–—:]?\s*([a-z0-9]+)\b(.*)$", re.IGNORECASE)

    # Pattern 1: Table row with pipe delimiter (e.g. "1 | What is OS? | 5" or "Q1 | What is OS | 10")
    pipe_pattern = re.compile(
        r"^(?:(?:Q|Question|Que|Ques|Qn)\.?\s*)?(\d+)\s*\|\s*(.*?)(?:\|\s*(\d+(?:\.\d+)?)\s*)?(?:\|.*)?$",
        re.IGNORECASE,
    )

    # Pattern 2: Standard question headers (Q1..Q50, 1., 1), 1(a), etc.)
    # Excludes dates/years/decimals (e.g. 2026-27, 2.5) and standalone marks like (10)
    std_pattern = re.compile(
        r"^(?:(?:Q|Question|Que|Ques|Qn|Problem|Prob)\.?\s*[-:]?\s*([1-4]?\d|50|[Il\|])(?=\s|[\.\:\-\(\[]|$)|"
        r"\b([1-4]?\d|50)\s*(?=[\(\[])|"
        r"\b([1-4]?\d|50)[\.\)](?=\s|$)|"
        r"\b([1-4]?\d|50)\s*-\s+(?=\S)|"
        r"\(([1-4]?\d|50)\)\s+(?=\S)|"
        r"\[([1-4]?\d|50)\]\s+(?=\S))\s*"
        r"(?:\(?([a-hA-H])[\.\)]|\(\s*([a-hA-H])\s*\))?[\:\.\-\s]*(.*)",
        re.IGNORECASE,
    )

    # Pattern 3: Sub-question line on its own (e.g. "a) What is PCB? [5]", "(b) Explain Process State...")
    # Excludes abbreviations like "e.g." or "i.e."
    subq_pattern = re.compile(
        r"^(?!e\.g\.|i\.e\.)(?:\(([a-hA-H])\)|\b([a-hA-H])[\.\)])[\:\.\-\s]+(.*)",
        re.IGNORECASE,
    )

    standalone_marks_pattern = re.compile(
        r"^(?:\[|\()\s*(\d+(?:\.\d+)?)\s*(?:marks?|pts?|m)?\s*(?:\]|\))\.?$",
        re.IGNORECASE,
    )

    for line in lines:
        sec_match = section_pattern.match(line)
        if sec_match:
            current_section = f"{line.strip()}"
            continue

        # Check if line is standalone marks (e.g. "(10)" or "[5 marks]" wrapped by OCR)
        sm_match = standalone_marks_pattern.match(line)
        if sm_match and current_q is not None:
            try:
                current_q["max_marks"] = float(sm_match.group(1))
            except ValueError:
                pass
            continue

        # Check if line is a general header/instructions to skip before any question starts
        if current_q is None and HEADER_FILTER.match(line):
            continue

        # Check pipe / table format
        pipe_match = pipe_pattern.match(line)
        if pipe_match:
            if current_q:
                questions.append(current_q)
            q_num = int(pipe_match.group(1))
            body = pipe_match.group(2).strip()
            marks = 10.0
            if pipe_match.group(3):
                try:
                    marks = float(pipe_match.group(3))
                except ValueError:
                    pass
            else:
                marks, body = extract_marks(body)

            current_q = {
                "question_number": q_num,
                "sub_question": "",
                "question_text": body,
                "max_marks": marks,
                "keywords": [],
                "model_answer": "",
                "rubric_points": [],
            }
            continue

        # Check standard question pattern
        std_match = std_pattern.match(line)
        if std_match:
            if current_q:
                questions.append(current_q)

            q_num_str = (
                std_match.group(1)
                or std_match.group(2)
                or std_match.group(3)
                or std_match.group(4)
                or std_match.group(5)
                or std_match.group(6)
            )
            if q_num_str in ("I", "l", "i", "|"):
                q_num_str = "1"
            sub_q = std_match.group(7) or std_match.group(8) or ""
            remainder = std_match.group(9) or ""

            marks, remainder = extract_marks(remainder)

            current_q = {
                "question_number": int(q_num_str),
                "sub_question": sub_q,
                "section": current_section,
                "question_text": remainder,
                "max_marks": marks,
                "keywords": [],
                "model_answer": "",
                "rubric_points": [],
            }
            continue

        # Check subquestion pattern
        subq_match = subq_pattern.match(line)
        if subq_match and current_q:
            sub_letter = subq_match.group(1) or subq_match.group(2) or ""
            sub_body = subq_match.group(3) or ""
            sub_marks, sub_body = extract_marks(sub_body)

            if not current_q["question_text"] or current_q["question_text"].strip() == "":
                current_q["sub_question"] = sub_letter
                current_q["question_text"] = sub_body
                current_q["max_marks"] = sub_marks
            else:
                questions.append(current_q)
                # Preserve parent question number when splitting 1(a) -> 1(b)
                parent_num = current_q["question_number"]
                current_q = {
                    "question_number": parent_num,
                    "sub_question": sub_letter,
                    "section": current_section,
                    "question_text": sub_body,
                    "max_marks": sub_marks,
                    "keywords": [],
                    "model_answer": "",
                    "rubric_points": [],
                }
            continue

        # Continuation of current question
        if current_q:
            if HEADER_FILTER.match(line):
                continue
            marks, remainder = extract_marks(line)
            if marks != 10.0 and len(remainder) == 0:
                current_q["max_marks"] = marks
            else:
                current_q["question_text"] += " " + line

    if current_q:
        questions.append(current_q)

    # Renumber sequentially and clean up texts
    cleaned_questions: List[Dict[str, Any]] = []
    seen_nums = set()
    for idx, q in enumerate(questions, start=1):
        marks, cleaned_text = extract_marks(q["question_text"])
        if marks != 10.0:
            q["max_marks"] = marks
        q["question_text"] = cleaned_text.strip()
        if not q["question_text"]:
            q["question_text"] = f"Question {idx}"

        q_num = q["question_number"]
        q_key = (q_num, (q.get("sub_question") or "").lower())
        if q_key in seen_nums or q_num <= 0:
            q_num = idx
            q_key = (q_num, (q.get("sub_question") or "").lower())
        seen_nums.add(q_key)
        q["question_number"] = q_num
        cleaned_questions.append(q)

    # Fallback if no questions detected with patterns
    if not cleaned_questions:
        filtered_lines = [l for l in lines if not HEADER_FILTER.match(l) and len(l) > 10]
        for idx, line in enumerate(filtered_lines[:15], start=1):
            marks, body = extract_marks(line)
            cleaned_questions.append({
                "question_number": idx,
                "sub_question": "",
                "question_text": body if body else f"Question {idx}",
                "max_marks": marks,
                "keywords": [],
                "model_answer": "",
                "rubric_points": [],
            })

    # Workflow Step 3: Automatically generate AI Expected Answers, Keywords, and Rubric Criteria
    try:
        from smarteval.evaluation.expected_answers import generate_expected_answer
        for q in cleaned_questions:
            ai_data = generate_expected_answer(q["question_text"], q["max_marks"])
            q["expected_answer"] = ai_data.get("expected_answer", "")
            q["model_answer"] = ai_data.get("model_answer", "")
            q["keywords"] = ai_data.get("keywords", [])
            q["rubric_points"] = ai_data.get("rubric_points", [])
    except Exception as exc:
        logger.warning("Could not auto-generate expected answers: %s", exc)

    return cleaned_questions


def parse_rubric_data(content: bytes, filename: str) -> List[Dict[str, Any]]:
    """
    Parses Answer Key or Evaluation Scheme from XLSX, DOCX, or text.
    Returns list of questions with model answer, rubric points, and keywords.
    """
    ext = os.path.splitext(filename)[1].lower()

    if ext == ".xlsx":
        rows = extract_rows_from_xlsx_bytes(content)
        if not rows:
            return []

        header = [str(c or "").lower() for c in rows[0]]
        q_col = -1
        criteria_col = -1
        marks_col = -1
        kw_col = -1
        answer_col = -1

        for i, h in enumerate(header):
            if "question" in h or "q.no" in h or "qno" in h or "q #" in h:
                q_col = i
            elif "criteria" in h or "point" in h or "rubric" in h or "step" in h:
                criteria_col = i
            elif "mark" in h or "score" in h or "weight" in h:
                marks_col = i
            elif "keyword" in h or "key term" in h:
                kw_col = i
            elif "answer" in h or "model" in h or "solution" in h:
                answer_col = i

        questions_dict: Dict[int, Dict[str, Any]] = {}
        for row in rows[1:]:
            q_val = row[q_col] if q_col != -1 and q_col < len(row) else None
            if q_val is None:
                continue

            q_num_match = re.search(r"\d+", str(q_val))
            if not q_num_match:
                continue
            q_num = int(q_num_match.group(0))

            if q_num not in questions_dict:
                questions_dict[q_num] = {
                    "question_number": q_num,
                    "question_text": f"Question {q_num}",
                    "model_answer": str(row[answer_col]) if answer_col != -1 and answer_col < len(row) and row[answer_col] else "",
                    "max_marks": 0.0,
                    "keywords": [],
                    "rubric_points": [],
                }

            crit_text = str(row[criteria_col]) if criteria_col != -1 and criteria_col < len(row) and row[criteria_col] else f"Point {len(questions_dict[q_num]['rubric_points']) + 1}"
            pt_marks = 2.0
            if marks_col != -1 and marks_col < len(row) and row[marks_col]:
                try:
                    pt_marks = float(re.findall(r"\d+(?:\.\d+)?", str(row[marks_col]))[0])
                except Exception:
                    pass

            kws = []
            if kw_col != -1 and kw_col < len(row) and row[kw_col]:
                kws = [k.strip() for k in str(row[kw_col]).split(",") if k.strip()]
                questions_dict[q_num]["keywords"].extend(kws)

            questions_dict[q_num]["rubric_points"].append({
                "criterion_id": f"crit_{q_num}_{len(questions_dict[q_num]['rubric_points']) + 1}",
                "criterion_text": crit_text,
                "max_marks": pt_marks,
                "keywords": kws,
            })
            questions_dict[q_num]["max_marks"] += pt_marks

        for q in questions_dict.values():
            q["keywords"] = list(dict.fromkeys(q["keywords"]))
            if q["max_marks"] == 0.0:
                q["max_marks"] = 10.0

        return list(questions_dict.values())

    # For DOCX, PDF, or text
    IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
    if ext in IMAGE_EXTS:
        raw_text = extract_text_from_image_bytes(content)
    elif ext == ".docx":
        raw_text = extract_text_from_docx_bytes(content)
    elif ext == ".pdf":
        raw_text = extract_text_from_pdf_bytes(content)
    else:
        try:
            raw_text = content.decode("utf-8")
        except UnicodeDecodeError:
            try:
                raw_text = content.decode("latin-1")
            except Exception:
                raw_text = content.decode("utf-8", errors="ignore")

    return parse_question_paper_text(raw_text)
