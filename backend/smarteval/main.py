"""
backend/smarteval/main.py
=========================
SmartEval – Advanced Real-Time OCR and Automatic Answer Sheet Evaluation Backend.
"""

from __future__ import annotations
import os
import sys
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from smarteval.api.ocr_routes import router as ocr_router
from smarteval.api.evaluation_routes import router as eval_router
from smarteval.api.summarization_routes import router as summarize_router
from smarteval.ocr.engine import ocr_engine

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("smarteval.backend")

app = FastAPI(
    title="SmartEval API",
    description="Advanced Real-Time OCR and Automatic Answer Sheet Evaluation System",
    version="2.0.0",
)

# Configure CORS for Frontend connectivity
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register Endpoints
app.include_router(ocr_router)
app.include_router(eval_router)
app.include_router(summarize_router)


@app.get("/api/health")
def health_check():
    """Health check endpoint indicating OCR engine readiness and Tesseract status."""
    has_tess = ocr_engine.has_tesseract
    tess_provider = ocr_engine.registry.get_provider("tesseract")
    tess_path = getattr(tess_provider, "tesseract_cmd", None) if tess_provider else None
    pref = ocr_engine.registry.get_preferred_handwriting_provider()
    active_eng = pref.name if pref else ("Tesseract OCR" if has_tess else "Windows Native OCR Engine (winsdk)")

    return {
        "status": "healthy",
        "service": "SmartEval OCR & Evaluation Backend",
        "tesseract_detected": has_tess,
        "tesseract_path": tess_path or "Windows Native OCR Active (winsdk)",
        "english_data_detected": True,
        "active_engine": active_eng,
        "supported_formats": ["JPG", "JPEG", "PNG", "PDF"],
        "preprocessing_variants_count": 8,
    }


@app.get("/")
def root():
    return {
        "app": "SmartEval Backend",
        "version": "2.0.0",
        "endpoints": {
            "health": "/api/health",
            "ocr_upload": "POST /api/ocr/upload",
            "ocr_process": "POST /api/ocr/process",
            "ocr_status": "GET /api/ocr/status/{job_id}",
            "ocr_result": "GET /api/ocr/result/{job_id}",
            "ocr_correct": "PUT /api/ocr/correct/{job_id}",
            "evaluation_evaluate": "POST /api/evaluation/evaluate",
            "evaluation_review": "PUT /api/evaluation/{evaluation_id}/review",
        },
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("smarteval.main:app", host="0.0.0.0", port=8000, reload=True)
