"""
backend/smarteval/api/evaluation_routes.py
==========================================
FastAPI Router for Rubric-Aligned Answer Evaluation & Teacher Review.
"""

from __future__ import annotations
import os
import uuid
import logging
from typing import Dict, Any, Optional
from datetime import datetime

from fastapi import APIRouter, HTTPException, status, UploadFile, File, Form

from smarteval.schemas.ocr_schemas import (
    EvaluationRequest,
    EvaluationResponse,
    EvaluationReviewRequest,
    ParseDocumentResponse,
    SemanticSimilarityRequest,
    SemanticSimilarityResult,
    BatchSimilarityRequest,
    BatchSimilarityResponse,
)
from smarteval.evaluation.engine import evaluate_submission
from smarteval.evaluation.similarity import (
    compute_semantic_similarity,
    compute_batch_similarity,
)
from smarteval.ocr.document_parser import (
    parse_question_paper_text,
    parse_rubric_data,
    extract_text_from_pdf_bytes,
    extract_text_from_docx_bytes,
    extract_text_from_image_bytes,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])

# In-Memory & Persisted Evaluation Repository
EVALUATIONS_STORE: Dict[str, Dict[str, Any]] = {}


@router.post("/similarity", response_model=SemanticSimilarityResult, status_code=status.HTTP_200_OK)
def calculate_semantic_similarity_endpoint(payload: SemanticSimilarityRequest):
    """
    Compares the semantic meaning of student answer with the expected answer
    using Sentence-BERT (all-MiniLM-L6-v2) dense embeddings and cosine similarity.
    """
    try:
        return compute_semantic_similarity(
            student_answer=payload.student_answer,
            expected_answer=payload.expected_answer,
            question_number=payload.question_number,
            question_text=payload.question_text,
        )
    except Exception as exc:
        logger.error("Error computing semantic similarity: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to compute semantic similarity: {str(exc)}",
        )


@router.post("/batch-similarity", response_model=BatchSimilarityResponse, status_code=status.HTTP_200_OK)
def calculate_batch_similarity_endpoint(payload: BatchSimilarityRequest):
    """
    Calculates semantic similarity for multiple answer pairs in batch.
    """
    try:
        return compute_batch_similarity(payload)
    except Exception as exc:
        logger.error("Error computing batch semantic similarity: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to compute batch semantic similarity: {str(exc)}",
        )


@router.post("/evaluate", response_model=EvaluationResponse, status_code=status.HTTP_200_OK)
def evaluate_answers(req: EvaluationRequest):
    """
    Evaluates student answer text against question model answers and keywords.
    Uses 70% semantic similarity + 30% keyword coverage, rounded to 0.5 marks.
    """
    if not req.questions or len(req.questions) == 0:
        raise HTTPException(status_code=400, detail="At least one question rubric must be provided.")

    if not req.student_answers_text and not req.per_question_answers:
        raise HTTPException(
            status_code=400,
            detail="Student answer text must be provided for evaluation.",
        )

    # Execute evaluation pipeline
    response = evaluate_submission(req)
    response.evaluated_at = datetime.utcnow().isoformat()

    # Store in repository
    EVALUATIONS_STORE[response.evaluation_id] = response.dict()

    return response


@router.get("/{evaluation_id}", response_model=EvaluationResponse)
def get_evaluation(evaluation_id: str):
    """Retrieves an existing evaluation by ID."""
    eval_data = EVALUATIONS_STORE.get(evaluation_id)
    if not eval_data:
        raise HTTPException(status_code=404, detail=f"Evaluation '{evaluation_id}' not found.")
    return EvaluationResponse(**eval_data)


@router.put("/{evaluation_id}/review", response_model=Dict[str, Any])
def review_and_override_evaluation(evaluation_id: str, payload: EvaluationReviewRequest):
    """
    Saves teacher score overrides, qualitative feedback, and optional publishing status.
    AI-generated marks are never final until approved by the teacher (Section 9).
    """
    eval_data = EVALUATIONS_STORE.get(evaluation_id)
    if not eval_data:
        raise HTTPException(status_code=404, detail=f"Evaluation '{evaluation_id}' not found.")

    # Apply question-level overrides if supplied
    if payload.question_scores:
        total_override = 0.0
        for q in eval_data["questions"]:
            q_num = q["question_number"]
            if q_num in payload.question_scores or str(q_num) in payload.question_scores:
                new_mark = float(payload.question_scores.get(q_num, payload.question_scores.get(str(q_num))))
                # Cap at question max_marks
                new_mark = min(q["max_marks"], max(0.0, new_mark))
                if new_mark != q["suggested_marks"]:
                    q["is_overridden"] = True
                q["teacher_final_marks"] = new_mark
            total_override += q["teacher_final_marks"]

        eval_data["total_final_marks"] = total_override
        eval_data["overall_percentage"] = round((total_override / eval_data["total_max_marks"]) * 100.0, 1)

    if payload.teacher_total_score is not None:
        eval_data["total_final_marks"] = payload.teacher_total_score
        eval_data["overall_percentage"] = round((payload.teacher_total_score / eval_data["total_max_marks"]) * 100.0, 1)

    if payload.override_reasons:
        for q in eval_data["questions"]:
            q_num = q["question_number"]
            if q_num in payload.override_reasons:
                q["teacher_override_reason"] = payload.override_reasons[q_num]
            elif str(q_num) in payload.override_reasons:
                q["teacher_override_reason"] = payload.override_reasons[str(q_num)]

    if payload.teacher_feedback:
        eval_data["overall_feedback"] = payload.teacher_feedback

    if payload.private_notes:
        eval_data["private_notes"] = payload.private_notes

    eval_data["reviewed_by_uid"] = payload.teacher_uid
    eval_data["reviewed_by_name"] = payload.teacher_name
    eval_data["reviewed_at"] = datetime.utcnow().isoformat()
    eval_data["status"] = "published" if payload.publish_to_portal else "approved"

    return {
        "success": True,
        "evaluation_id": evaluation_id,
        "status": eval_data["status"],
        "total_final_marks": eval_data["total_final_marks"],
        "overall_percentage": eval_data["overall_percentage"],
        "message": "Teacher evaluation review recorded successfully.",
    }


@router.post("/parse-question-paper", response_model=ParseDocumentResponse)
async def parse_question_paper_endpoint(file: UploadFile = File(...)):
    """
    Parses an uploaded Question Paper (PDF, DOCX, Images, TXT) and extracts
    question numbers, sub-questions, question text, and maximum marks.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided.")

    ext = os.path.splitext(file.filename)[1].lower() if file.filename else ""
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    logger.info(
        "[ParseQP] Received file='%s', ext='%s', size=%d bytes",
        file.filename,
        ext,
        len(content),
    )

    raw_text = ""
    is_scanned = False
    ocr_engine_used = "digital_pdf"
    page_count = 1
    IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}

    if ext in IMAGE_EXTS:
        is_scanned = True
        ocr_engine_used = "windows_native_ocr"
        try:
            raw_text = extract_text_from_image_bytes(content)
        except Exception as exc:
            logger.error("Image OCR parsing error: %s", exc)
            raise HTTPException(status_code=400, detail=f"Failed to extract text from question paper image: {exc}")
    elif ext == ".docx":
        ocr_engine_used = "python-docx"
        try:
            raw_text = extract_text_from_docx_bytes(content)
        except Exception as exc:
            logger.error("DOCX parsing error: %s", exc)
            raise HTTPException(status_code=400, detail=f"Failed to parse DOCX: {exc}")
    elif ext == ".pdf":
        try:
            import io
            import pypdf
            reader = pypdf.PdfReader(io.BytesIO(content))
            page_count = len(reader.pages)
            digital_chars = sum(len((p.extract_text() or "").strip()) for p in reader.pages)
            is_scanned = digital_chars <= 30
            ocr_engine_used = "windows_native_ocr" if is_scanned else "pypdf_digital"
        except Exception:
            pass
        try:
            raw_text = extract_text_from_pdf_bytes(content)
        except Exception as exc:
            logger.error("PDF parsing error: %s", exc)
            raise HTTPException(status_code=400, detail=f"Failed to parse PDF: {exc}")
    else:
        ocr_engine_used = "plain_text"
        try:
            raw_text = content.decode("utf-8")
        except UnicodeDecodeError:
            try:
                raw_text = content.decode("latin-1")
            except Exception:
                raw_text = content.decode("utf-8", errors="ignore")

    if not raw_text or not raw_text.strip():
        raise HTTPException(
            status_code=422,
            detail=f"Could not extract any readable text from '{file.filename}'. Please check image clarity or try another file.",
        )

    questions = parse_question_paper_text(raw_text)
    total_marks = sum(q.get("max_marks", 0.0) for q in questions)

    logger.info(
        "[ParseQP] Completed file='%s': pages=%d, engine=%s, chars=%d, questions=%d, total_marks=%.1f",
        file.filename,
        page_count,
        ocr_engine_used,
        len(raw_text),
        len(questions),
        total_marks,
    )

    return ParseDocumentResponse(
        success=True,
        filename=file.filename,
        questions=questions,
        raw_text_preview=raw_text[:600],
        extracted_text=raw_text,
        page_count=page_count,
        ocr_engine=ocr_engine_used,
        is_scanned=is_scanned,
        total_marks=total_marks,
        detected_count=len(questions),
        message=f"Successfully extracted {len(questions)} question(s) ({total_marks} Total Marks).",
    )


@router.post("/parse-question-paper-text", response_model=ParseDocumentResponse)
def parse_question_paper_raw_text_endpoint(payload: Dict[str, Any]):
    """Re-parses teacher-corrected question paper text into structured questions."""
    raw_text = (payload.get("extracted_text") or "").strip()
    filename = payload.get("filename") or "edited_question_paper.txt"
    if not raw_text:
        raise HTTPException(status_code=400, detail="Question paper text cannot be empty.")

    questions = parse_question_paper_text(raw_text)
    total_marks = sum(q.get("max_marks", 0.0) for q in questions)
    return ParseDocumentResponse(
        success=True,
        filename=filename,
        questions=questions,
        raw_text_preview=raw_text[:600],
        extracted_text=raw_text,
        page_count=1,
        ocr_engine="manual_edit",
        is_scanned=False,
        total_marks=total_marks,
        detected_count=len(questions),
        message=f"Re-parsed {len(questions)} question(s) ({total_marks} Total Marks) from edited text.",
    )


@router.post("/parse-rubric", response_model=ParseDocumentResponse)
async def parse_rubric_endpoint(file: UploadFile = File(...)):
    """
    Parses an uploaded Answer Key / Rubric file (XLSX, DOCX, PDF, TXT)
    and extracts question model answers, rubric points, and keywords.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided.")

    content = await file.read()
    questions = parse_rubric_data(content, file.filename)
    total_marks = sum(q.get("max_marks", 0.0) for q in questions)

    return ParseDocumentResponse(
        success=True,
        filename=file.filename,
        questions=questions,
        raw_text_preview=f"Extracted {len(questions)} rubric questions from {file.filename}",
        total_marks=total_marks,
        detected_count=len(questions),
        message=f"Successfully extracted {len(questions)} rubric question(s).",
    )


@router.post("/generate-expected-answers")
def generate_expected_answers_endpoint(payload: Dict[str, Any]):
    """
    Workflow Step 3: Automatically generates AI Expected Answers,
    Keywords, and Rubric Criteria for any list of questions.
    """
    from smarteval.evaluation.expected_answers import generate_expected_answer

    questions = payload.get("questions", [])
    if not questions:
        raise HTTPException(status_code=400, detail="No questions provided in payload.")

    results = []
    for q in questions:
        q_text = q.get("question_text") or q.get("questionText") or ""
        q_marks = float(q.get("max_marks") or q.get("maxMarks") or 10.0)
        q_num = q.get("question_number") or q.get("questionNumber") or 1
        ai_meta = generate_expected_answer(q_text, q_marks)
        results.append({
            "question_number": q_num,
            "question_text": q_text,
            "max_marks": q_marks,
            "expected_answer": ai_meta["expected_answer"],
            "model_answer": ai_meta["expected_answer"],
            "keywords": ai_meta["keywords"],
            "rubric_points": ai_meta["rubric_points"],
        })

    logger.info("Generated AI expected answers for %d questions.", len(results))
    return {
        "success": True,
        "questions": results,
        "message": f"Generated AI expected answers for {len(results)} question(s)."
    }
