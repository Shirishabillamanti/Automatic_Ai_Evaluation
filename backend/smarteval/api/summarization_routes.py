"""
backend/smarteval/api/summarization_routes.py
=============================================
FastAPI Router for Student Answer Summarization and Concept Extraction.
"""

from __future__ import annotations
import logging
from typing import Dict, Any

from fastapi import APIRouter, HTTPException, status

from smarteval.schemas.ocr_schemas import (
    AnswerSummarizeRequest,
    AnswerSummaryResult,
    BatchSummarizeRequest,
    BatchSummarizeResponse,
)
from smarteval.summarization.answer_summarizer import (
    summarize_student_answer,
    summarize_answers_batch,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/summarize", tags=["summarization"])


@router.post("/answer", response_model=AnswerSummaryResult, status_code=status.HTTP_200_OK)
def summarize_single_answer_endpoint(payload: AnswerSummarizeRequest):
    """
    Summarizes a single OCR-extracted student answer.
    Extracts main concepts, keywords, correct concepts, missing concepts,
    and any clearly identifiable incorrect concepts.
    """
    try:
        return summarize_student_answer(payload)
    except Exception as exc:
        logger.error("Error summarizing answer: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate summary: {str(exc)}",
        )


@router.post("/batch", response_model=BatchSummarizeResponse, status_code=status.HTTP_200_OK)
def summarize_batch_answers_endpoint(payload: BatchSummarizeRequest):
    """
    Batch summarizes multiple student answers across an examination.
    """
    try:
        return summarize_answers_batch(payload)
    except Exception as exc:
        logger.error("Error batch summarizing answers: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate batch summaries: {str(exc)}",
        )
