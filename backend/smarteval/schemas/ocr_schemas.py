"""
backend/smarteval/schemas/ocr_schemas.py
========================================
Pydantic schemas for SmartEval OCR and Evaluation API.
Fully supports Section 10 structured output format, handwriting tokenization,
question-wise segmented answers, and teacher review workflows.
"""

from __future__ import annotations
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class BoundingBox(BaseModel):
    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0


class WordToken(BaseModel):
    word: str
    confidence: Optional[float] = None
    estimated_quality: float = 0.0
    bbox: BoundingBox = Field(default_factory=BoundingBox)
    is_low_confidence: bool = False


class LineToken(BaseModel):
    line_number: int
    text: str
    confidence: Optional[float] = None
    estimated_quality: float = 0.0
    words: List[WordToken] = []
    is_low_confidence: bool = False


class PreprocessingVariantInfo(BaseModel):
    name: str
    description: str
    selected: bool = False
    quality_score: float = 0.0


class StructuredPageResult(BaseModel):
    """Section 10 compliant single page OCR result."""
    page_number: int
    extracted_text: str = ""
    confidence: Optional[float] = None
    estimated_quality: Optional[float] = None
    ocr_provider: str = "windows_native_ocr"
    low_confidence_regions: List[Dict[str, Any]] = []
    unclear_words: List[str] = []
    status: str = "completed"
    image_url: str = ""


class SegmentedAnswer(BaseModel):
    """Section 10 compliant question-wise segmented student answer."""
    question_number: str
    answer_text: str
    page_numbers: List[int] = [1]
    confidence: Optional[float] = None
    requires_review: bool = False
    unclear_count: int = 0
    word_count: int = 0
    corrected_answer_text: Optional[str] = None


class StructuredDocumentOCRResponse(BaseModel):
    """Section 10 compliant document OCR response."""
    document_id: str
    status: str = "completed"
    pages: List[StructuredPageResult] = []
    answers: List[SegmentedAnswer] = []
    success: bool = True
    extracted_text: str = ""
    confidence: Optional[float] = None
    message: str = "OCR completed successfully"
    total_pages: int = 1
    file_name: str = ""
    engine_used: str = ""


class PageOCRResult(BaseModel):
    page_number: int
    original_text: str = ""
    corrected_text: Optional[str] = None
    average_confidence: Optional[float] = None
    estimated_quality: float = 0.0
    quality_tier: str = "Low Confidence"  # High Confidence, Medium Confidence, Low Confidence
    word_count: int = 0
    low_confidence_words_count: int = 0
    line_count: int = 0
    processing_time_ms: float = 0.0
    selected_preprocessing: str = "clahe"
    available_variants: List[PreprocessingVariantInfo] = []
    lines: List[LineToken] = []
    words: List[WordToken] = []
    low_confidence_regions: List[Dict[str, Any]] = []
    unclear_words: List[str] = []
    image_url: str = ""
    is_blank: bool = False
    error: Optional[str] = None


class OCRJobStatusResponse(BaseModel):
    job_id: str
    status: str  # queued, processing, completed, failed
    progress_pct: int = 0
    total_pages: int = 0
    completed_pages: int = 0
    failed_pages: int = 0
    current_step: str = ""
    error_message: Optional[str] = None


class OCRJobResultResponse(BaseModel):
    job_id: str
    document_id: str = ""
    file_name: str
    file_size_mb: float = 0.0
    total_pages: int = 0
    overall_confidence: Optional[float] = None
    estimated_quality: float = 0.0
    quality_tier: str = "Medium Confidence"
    engine_used: str = "windows_native_ocr"
    tesseract_available: bool = True
    pages: List[PageOCRResult] = []
    structured_pages: List[StructuredPageResult] = []
    answers: List[SegmentedAnswer] = []
    created_at: str = ""
    completed_at: Optional[str] = None


class OCRCorrectionRequest(BaseModel):
    page_number: int
    corrected_text: str
    teacher_uid: str = "teacher"
    teacher_name: str = "Teacher"


class AnswerCorrectionRequest(BaseModel):
    question_number: str
    corrected_answer_text: str
    teacher_uid: str = "teacher"
    teacher_name: str = "Teacher"


class RubricCriterion(BaseModel):
    criterion_id: str
    criterion_text: str
    max_marks: float = 2.0
    status: str = "Met"  # Met, Partially Met, Not Met
    evidence_quote: str = ""
    matched_keywords: List[str] = []
    missing_keywords: List[str] = []
    score_awarded: float = 0.0


class QuestionModelAnswer(BaseModel):
    question_number: int
    question_text: str = ""
    model_answer: str
    keywords: List[str] = []
    max_marks: float = 10.0
    sub_question: Optional[str] = None
    rubric_points: List[Dict[str, Any]] = []
    alternative_answers: List[str] = []


class QuestionEvaluationResult(BaseModel):
    question_number: int
    question_text: str = ""
    student_answer: str
    model_answer: str
    max_marks: float
    semantic_score: float  # [0, 1] (70% weight)
    semantic_similarity_percentage: float = 0.0  # [0, 100] %
    similarity_model: str = "all-MiniLM-L6-v2"
    similarity_status: str = "completed"
    keyword_score: float   # [0, 1] (30% weight)
    combined_score: float  # [0, 1]
    suggested_marks: float # rounded to 0.5, capped
    teacher_final_marks: float
    matched_keywords: List[str] = []
    missing_keywords: List[str] = []
    criteria: List[RubricCriterion] = []
    explanation: str = ""
    confidence: float = 90.0
    ai_feedback: str = ""
    teacher_feedback: str = ""
    teacher_override_reason: str = ""
    is_overridden: bool = False


class EvaluationRequest(BaseModel):
    submission_id: str
    exam_id: str
    roll_number: str = "ST-01"
    student_name: str = "Student"
    questions: List[QuestionModelAnswer]
    student_answers_text: str  # Full or per-question corrected OCR text
    per_question_answers: Optional[Dict[str, str]] = None
    weight_semantic: float = 0.70
    weight_keyword: float = 0.30


class EvaluationResponse(BaseModel):
    evaluation_id: str
    submission_id: str
    exam_id: str
    roll_number: str
    student_name: str
    total_max_marks: float
    total_suggested_marks: float
    total_final_marks: float
    overall_percentage: float
    overall_confidence: float
    status: str = "pending_review"  # pending_review, approved, published
    questions: List[QuestionEvaluationResult] = []
    overall_feedback: str = ""
    private_notes: str = ""
    evaluated_at: str = ""


class EvaluationReviewRequest(BaseModel):
    teacher_uid: str
    teacher_name: str
    teacher_total_score: Optional[float] = None
    question_scores: Optional[Dict[int, float]] = None
    override_reasons: Optional[Dict[int, str]] = None
    teacher_feedback: Optional[str] = None
    private_notes: Optional[str] = None
    publish_to_portal: bool = False


class ParseDocumentResponse(BaseModel):
    success: bool
    filename: str
    questions: List[Dict[str, Any]] = []
    raw_text_preview: str = ""
    extracted_text: str = ""
    page_count: int = 1
    ocr_engine: str = ""
    is_scanned: bool = False
    total_marks: float = 0.0
    detected_count: int = 0
    message: str = ""


class AnswerSummarizeRequest(BaseModel):
    question_number: Optional[Any] = 1
    student_answer: str
    question_text: Optional[str] = ""
    expected_answer: Optional[str] = ""
    keywords: Optional[List[str]] = []


class AnswerSummaryResult(BaseModel):
    question_number: Any = 1
    original_student_answer: str = ""
    summary: str = ""
    main_concepts: List[str] = []
    keywords: List[str] = []
    correct_concepts: List[str] = []
    missing_concepts: List[str] = []
    incorrect_concepts: List[str] = []
    summary_status: str = "completed"  # completed, insufficient_content, blank_answer, error


class BatchSummarizeRequest(BaseModel):
    answers: List[AnswerSummarizeRequest]


class BatchSummarizeResponse(BaseModel):
    success: bool = True
    summaries: List[AnswerSummaryResult] = []
    message: str = ""


class SemanticSimilarityRequest(BaseModel):
    student_answer: str
    expected_answer: str
    question_number: Optional[Any] = 1
    question_text: Optional[str] = ""


class SemanticSimilarityResult(BaseModel):
    question_number: Optional[Any] = 1
    student_answer: str = ""
    expected_answer: str = ""
    cosine_similarity: float = 0.0
    similarity_percentage: float = 0.0
    similarity_status: str = "completed"  # completed, empty_answer, insufficient_content, error
    model_name: str = "all-MiniLM-L6-v2"
    embedding_dimension: int = 384
    explanation: str = ""


class BatchSimilarityRequest(BaseModel):
    pairs: List[SemanticSimilarityRequest]


class BatchSimilarityResponse(BaseModel):
    success: bool = True
    results: List[SemanticSimilarityResult] = []
    message: str = ""

