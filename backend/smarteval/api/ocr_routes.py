"""
backend/smarteval/ocr_routes.py -> backend/smarteval/api/ocr_routes.py
======================================================================
FastAPI Router for Real-Time Handwriting OCR Workflow (Sections 1, 2, 6, 7, 8, 10).
Returns structured multi-page results and question-wise segmented student answers.
"""

from __future__ import annotations
import os
import uuid
import time
import shutil
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime

from fastapi import (
    APIRouter,
    UploadFile,
    File,
    Form,
    HTTPException,
    BackgroundTasks,
    status,
    Query,
)
from fastapi.responses import FileResponse, JSONResponse
import cv2

from smarteval.schemas.ocr_schemas import (
    OCRJobStatusResponse,
    OCRJobResultResponse,
    OCRCorrectionRequest,
    AnswerCorrectionRequest,
    PageOCRResult,
    StructuredPageResult,
    SegmentedAnswer,
    StructuredDocumentOCRResponse,
)
from smarteval.ocr.pdf_converter import extract_pages_from_pdf
from smarteval.ocr.engine import ocr_engine
from smarteval.ocr.preprocessing import safe_read_image
from smarteval.ocr.segmentation import answer_segmenter
from smarteval.ocr.providers.registry import ocr_registry

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ocr", tags=["ocr"])

UPLOAD_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "uploads")
)
os.makedirs(UPLOAD_ROOT, exist_ok=True)

# In-Memory & Persisted Job Repository
JOBS_STORE: Dict[str, Dict[str, Any]] = {}


def _get_job_dir(job_id: str) -> str:
    path = os.path.join(UPLOAD_ROOT, "pages", job_id)
    os.makedirs(path, exist_ok=True)
    return path


@router.get("/providers", response_model=Dict[str, Any])
def list_ocr_providers():
    """Returns available and active handwriting OCR providers."""
    all_p = ocr_registry.list_all_providers()
    preferred = ocr_registry.get_preferred_handwriting_provider()
    return {
        "providers": all_p,
        "active_provider": preferred.name if preferred else "none",
        "active_display_name": preferred.display_name if preferred else "None Available",
    }


@router.post("/upload", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def upload_answer_sheet(
    file: Optional[UploadFile] = File(None),
    files: Optional[List[UploadFile]] = File(None),
    roll_number: Optional[str] = Form(None),
    student_name: Optional[str] = Form(None),
    exam_id: Optional[str] = Form(None),
    provider: Optional[str] = Form(None),
):
    """
    Upload an answer sheet (single PDF/image via `file` or multiple page images via `files`).
    Processes with advanced preprocessing, recognizes handwriting, segments question-wise,
    and returns Section 10 structured document format.
    """
    upload_list: List[UploadFile] = []
    if files:
        upload_list.extend([f for f in files if f and f.filename])
    if file and file.filename:
        upload_list.append(file)

    if not upload_list:
        raise HTTPException(status_code=400, detail="No file uploaded.")

    allowed_exts = (".jpg", ".jpeg", ".png", ".pdf", ".webp", ".bmp", ".tif", ".tiff")
    for up_f in upload_list:
        fn_lower = up_f.filename.lower()
        if not any(fn_lower.endswith(ext) for ext in allowed_exts):
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file format '{up_f.filename}'. Allowed types: JPG, JPEG, PNG, PDF.",
            )

    job_id = f"job_{uuid.uuid4().hex[:12]}"
    job_dir = _get_job_dir(job_id)

    page_paths: List[str] = []
    total_bytes = 0
    primary_filename = upload_list[0].filename
    primary_suffix = os.path.splitext(primary_filename)[1].lower()
    raw_saved_path = os.path.join(job_dir, f"original_upload{primary_suffix}")

    for f_idx, up_f in enumerate(upload_list):
        content = await up_f.read()
        if not content:
            raise HTTPException(status_code=400, detail=f"Uploaded file '{up_f.filename}' is empty (0 bytes).")
        total_bytes += len(content)
        file_size_mb = round(total_bytes / (1024.0 * 1024.0), 2)
        if file_size_mb > 50.0:
            raise HTTPException(status_code=400, detail="Total upload size exceeds maximum 50 MB limit.")

        up_suffix = os.path.splitext(up_f.filename)[1].lower()
        saved_item_path = raw_saved_path if f_idx == 0 else os.path.join(job_dir, f"original_upload_{f_idx + 1}{up_suffix}")
        with open(saved_item_path, "wb") as f:
            f.write(content)

        is_png = content.startswith(b"\x89PNG")
        is_jpeg = content.startswith(b"\xff\xd8")
        is_direct_image = is_png or is_jpeg or content.startswith(b"RIFF") or content.startswith(b"GIF")

        if up_suffix == ".pdf" and not is_direct_image:
            extracted_pages = extract_pages_from_pdf(saved_item_path, job_dir)
            for p_path in extracted_pages:
                next_num = len(page_paths) + 1
                target_p = os.path.join(job_dir, f"page_{next_num}.png")
                if os.path.abspath(p_path) != os.path.abspath(target_p):
                    shutil.move(p_path, target_p)
                page_paths.append(target_p)
        else:
            next_num = len(page_paths) + 1
            single_page_path = os.path.join(job_dir, f"page_{next_num}.png")
            shutil.copyfile(saved_item_path, single_page_path)
            page_paths.append(single_page_path)

    file_size_mb = round(total_bytes / (1024.0 * 1024.0), 2)
    total_pages = len(page_paths)
    if total_pages == 0:
        raise HTTPException(status_code=400, detail="Could not extract any valid page images from uploaded file(s).")

    logger.info(
        "[OCRUpload] job=%s files=%d primary='%s' size=%.2fMB pages=%d provider_req=%s",
        job_id,
        len(upload_list),
        primary_filename,
        file_size_mb,
        total_pages,
        provider or "auto",
    )

    # Initialize Job State
    JOBS_STORE[job_id] = {
        "job_id": job_id,
        "document_id": job_id,
        "file_name": primary_filename if len(upload_list) == 1 else f"{primary_filename} (+{len(upload_list) - 1} more)",
        "file_size_mb": file_size_mb,
        "file_suffix": primary_suffix,
        "raw_path": raw_saved_path,
        "page_paths": page_paths,
        "total_pages": total_pages,
        "completed_pages": 0,
        "failed_pages": 0,
        "status": "processing",
        "progress_pct": 0,
        "current_step": "Executing handwriting OCR...",
        "roll_number": roll_number or "ST-01",
        "student_name": student_name or "Student",
        "exam_id": exam_id or "",
        "created_at": datetime.utcnow().isoformat(),
        "completed_at": None,
        "page_results": {},
        "segmented_answers": [],
        "preferred_provider": provider,
        "error_message": None,
    }

    # Execute OCR pipeline synchronously for immediate frontend feedback
    t_start = time.time()
    _run_ocr_pipeline_task(job_id)
    total_dur = round(time.time() - t_start, 2)
    job = JOBS_STORE[job_id]

    page_texts = []
    confs = []
    structured_pages = []
    for p_num in sorted(job["page_results"].keys()):
        p_res = job["page_results"][p_num]
        txt = p_res.get("original_text", "").strip()
        if txt:
            page_texts.append(txt)
        if p_res.get("average_confidence") is not None:
            confs.append(p_res["average_confidence"])

        structured_pages.append({
            "page_number": p_num,
            "extracted_text": txt,
            "confidence": p_res.get("average_confidence"),
            "estimated_quality": p_res.get("estimated_quality"),
            "ocr_provider": job.get("engine_used", "windows_native_ocr"),
            "selected_preprocessing": p_res.get("selected_preprocessing", "original"),
            "low_confidence_regions": p_res.get("low_confidence_regions", []),
            "unclear_words": p_res.get("unclear_words", []),
            "status": "completed" if not p_res.get("error") else "error",
            "error": p_res.get("error"),
            "image_url": f"/api/ocr/page-image/{job_id}/{p_num}",
        })

    extracted_text = "\n\n".join(page_texts)
    overall_conf = round(sum(confs) / len(confs), 1) if confs else None
    segmented_answers = job.get("segmented_answers", [])
    active_engine = job.get("engine_used", "windows_native_ocr")

    logger.info(
        "[OCRUpload] Completed job=%s in %.2fs | engine=%s | pages=%d | chars=%d | answers=%d",
        job_id,
        total_dur,
        active_engine,
        total_pages,
        len(extracted_text),
        len(segmented_answers),
    )

    return {
        "success": bool(extracted_text),
        "document_id": job_id,
        "job_id": job_id,
        "status": job["status"],
        "extracted_text": extracted_text,
        "confidence": overall_conf,
        "processing_time_sec": total_dur,
        "message": "OCR completed successfully" if extracted_text else (job.get("error_message") or "No recognizable handwriting detected."),
        "file_name": job["file_name"],
        "total_pages": total_pages,
        "engine_used": active_engine,
        "pages": structured_pages,
        "answers": segmented_answers,
    }


@router.post("/extract", response_model=Dict[str, Any])
async def extract_ocr_text_direct(
    file: UploadFile = File(...),
    provider: Optional[str] = Form(None),
):
    """Direct upload & extract endpoint."""
    return await upload_answer_sheet(file=file, provider=provider)


def _run_ocr_pipeline_task(job_id: str):
    """Processes all pages with handwriting OCR and performs answer segmentation."""
    job = JOBS_STORE.get(job_id)
    if not job:
        return

    job["status"] = "processing"
    job["current_step"] = "Executing OpenCV image preprocessing and OCR..."
    page_paths = job["page_paths"]
    total = len(page_paths)
    job_dir = _get_job_dir(job_id)
    pref_provider = job.get("preferred_provider")

    page_results_list: List[PageOCRResult] = []

    for idx, page_path in enumerate(page_paths):
        page_num = idx + 1
        job["current_step"] = f"Processing page {page_num} of {total}..."
        job["progress_pct"] = int(((idx) / float(total)) * 100)

        try:
            img = safe_read_image(page_path)
            if img is None:
                raise ValueError(f"Failed to load image from {page_path}")

            res = ocr_engine.process_page_image(
                img,
                page_number=page_num,
                save_dir=job_dir,
                force_provider=pref_provider,
            )
            res.image_url = f"/api/ocr/page-image/{job_id}/{page_num}"
            page_results_list.append(res)
            job["page_results"][page_num] = res.dict()
            job["completed_pages"] += 1

        except Exception as exc:
            logger.error("Error processing page %d for job %s: %s", page_num, job_id, exc)
            job["failed_pages"] += 1
            err_res = PageOCRResult(
                page_number=page_num,
                original_text="",
                average_confidence=None,
                quality_tier="Low Confidence",
                error=str(exc),
                image_url=f"/api/ocr/page-image/{job_id}/{page_num}",
            )
            page_results_list.append(err_res)
            job["page_results"][page_num] = err_res.dict()

    # Segment answers across multi-page sheets
    try:
        segmented = answer_segmenter.segment_document(page_results_list)
        job["segmented_answers"] = segmented
    except Exception as exc:
        logger.error("Answer segmentation failed for job %s: %s", job_id, exc)
        job["segmented_answers"] = []

    preferred = ocr_registry.get_preferred_handwriting_provider(pref_provider)
    job["engine_used"] = preferred.name if preferred else "windows_native_ocr"

    job["status"] = "completed" if job["failed_pages"] < total else "failed"
    job["progress_pct"] = 100
    job["completed_at"] = datetime.utcnow().isoformat()
    job["current_step"] = "OCR Processing Complete"


@router.get("/status/{job_id}", response_model=OCRJobStatusResponse)
def get_ocr_status(job_id: str):
    """Retrieves real-time progress and page completion status."""
    job = JOBS_STORE.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")

    return OCRJobStatusResponse(
        job_id=job["job_id"],
        status=job["status"],
        progress_pct=job["progress_pct"],
        total_pages=job["total_pages"],
        completed_pages=job["completed_pages"],
        failed_pages=job["failed_pages"],
        current_step=job["current_step"],
        error_message=job["error_message"],
    )


@router.get("/result/{job_id}", response_model=Dict[str, Any])
def get_ocr_result(job_id: str):
    """Retrieves full extracted OCR text, pages, confidences, and segmented answers."""
    job = JOBS_STORE.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")

    pages_data = [PageOCRResult(**data) for data in job["page_results"].values()]
    pages_data = sorted(pages_data, key=lambda p: p.page_number)

    valid_confs = [p.average_confidence for p in pages_data if p.average_confidence is not None]
    overall_conf = round(sum(valid_confs) / len(valid_confs), 1) if valid_confs else None

    page_texts = [p.original_text.strip() for p in pages_data if p.original_text and p.original_text.strip()]
    extracted_text = "\n\n".join(page_texts)

    structured_pages = [
        {
            "page_number": p.page_number,
            "extracted_text": p.original_text,
            "confidence": p.average_confidence,
            "estimated_quality": p.estimated_quality,
            "ocr_provider": job.get("engine_used", "windows_native_ocr"),
            "low_confidence_regions": p.low_confidence_regions,
            "unclear_words": p.unclear_words,
            "status": "completed" if not p.error else "error",
            "image_url": f"/api/ocr/page-image/{job_id}/{p.page_number}",
        }
        for p in pages_data
    ]

    return {
        "document_id": job["job_id"],
        "job_id": job["job_id"],
        "status": job["status"],
        "success": bool(extracted_text),
        "extracted_text": extracted_text,
        "confidence": overall_conf,
        "message": "OCR completed successfully" if extracted_text else "No recognizable text detected",
        "file_name": job["file_name"],
        "file_size_mb": job["file_size_mb"],
        "total_pages": job["total_pages"],
        "engine_used": job.get("engine_used", "windows_native_ocr"),
        "pages": structured_pages,
        "answers": job.get("segmented_answers", []),
        "created_at": job["created_at"],
        "completed_at": job["completed_at"],
    }


@router.put("/correct-answer/{job_id}", response_model=Dict[str, Any])
def save_answer_correction(job_id: str, payload: AnswerCorrectionRequest):
    """
    Saves teacher-corrected answer text for a specific question number (Section 8).
    Updates the segmented answer, clears review flag, and ensures evaluation receives corrected text.
    """
    job = JOBS_STORE.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")

    answers = job.get("segmented_answers", [])
    matched = False
    for ans in answers:
        if str(ans.get("question_number")) == str(payload.question_number):
            ans["corrected_answer_text"] = payload.corrected_answer_text
            ans["answer_text"] = payload.corrected_answer_text
            ans["requires_review"] = False
            ans["corrected_by_uid"] = payload.teacher_uid
            ans["corrected_by_name"] = payload.teacher_name
            matched = True
            break

    if not matched:
        # Create a new entry if question didn't exist
        answers.append({
            "question_number": str(payload.question_number),
            "answer_text": payload.corrected_answer_text,
            "corrected_answer_text": payload.corrected_answer_text,
            "page_numbers": [1],
            "confidence": 100.0,
            "requires_review": False,
            "unclear_count": 0,
            "word_count": len(payload.corrected_answer_text.split()),
        })

    job["segmented_answers"] = answers

    return {
        "success": True,
        "job_id": job_id,
        "question_number": payload.question_number,
        "message": f"Answer for Question {payload.question_number} updated successfully.",
        "corrected_text": payload.corrected_answer_text,
    }


@router.put("/correct/{job_id}", response_model=Dict[str, Any])
def save_ocr_correction(job_id: str, payload: OCRCorrectionRequest):
    """Saves teacher-corrected OCR text for a specific page."""
    job = JOBS_STORE.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")

    p_num = payload.page_number
    if p_num not in job["page_results"]:
        raise HTTPException(status_code=404, detail=f"Page {p_num} not found in job results.")

    page = job["page_results"][p_num]
    page["corrected_text"] = payload.corrected_text
    page["corrected_at"] = datetime.utcnow().isoformat()
    page["corrected_by_uid"] = payload.teacher_uid
    page["corrected_by_name"] = payload.teacher_name

    return {
        "success": True,
        "job_id": job_id,
        "page_number": p_num,
        "message": f"Corrected OCR text for Page {p_num} saved successfully.",
        "corrected_text": payload.corrected_text,
    }


@router.get("/page-image/{job_id}/{page_num}")
def get_page_image(
    job_id: str,
    page_num: int,
    variant: Optional[str] = Query(None, description="Preprocessing variant name e.g. clahe, illumination_normalized"),
):
    """Serves the page image or requested preprocessing variant."""
    job_dir = _get_job_dir(job_id)
    if variant and variant != "original":
        var_path = os.path.join(job_dir, f"page_{page_num}_{variant}.png")
        if os.path.exists(var_path):
            return FileResponse(var_path, media_type="image/png")

    page_path = os.path.join(job_dir, f"page_{page_num}.png")
    if not os.path.exists(page_path):
        raise HTTPException(status_code=404, detail=f"Image for page {page_num} not found.")

    return FileResponse(page_path, media_type="image/png")
