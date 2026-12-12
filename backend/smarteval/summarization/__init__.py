"""
backend/smarteval/summarization/__init__.py
===========================================
Student Answer Summarization Package.
"""
from smarteval.summarization.answer_summarizer import summarize_student_answer, summarize_answers_batch

__all__ = ["summarize_student_answer", "summarize_answers_batch"]
