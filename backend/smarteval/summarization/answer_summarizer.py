"""
backend/smarteval/summarization/answer_summarizer.py
===================================================
AI-Based Student Answer Summarization Engine.

Key Requirements:
1. Takes OCR-extracted student answer as input.
2. Generates a concise summary containing main concepts, keywords, definitions,
   explanations, steps, and examples mentioned by the student.
3. Preserves original OCR text without modifying it.
4. Does NOT invent facts, concepts, or explanations the student did not write.
5. Does NOT treat harmless grammar or spelling mistakes as incorrect concepts.
6. Identifies:
   - Main concepts present
   - Important keywords
   - Correct concepts
   - Missing concepts (compared with expected answer)
   - Incorrect concepts (only when clearly identifiable)
7. Safely handles blank or insufficient answers without fake summaries.
8. Reuses existing cloud AI (Gemini) with robust offline academic NLP fallback.
"""

from __future__ import annotations
import os
import re
import json
import logging
from typing import Dict, Any, List, Optional
from rapidfuzz import fuzz

from smarteval.schemas.ocr_schemas import (
    AnswerSummarizeRequest,
    AnswerSummaryResult,
    BatchSummarizeRequest,
    BatchSummarizeResponse,
)
from smarteval.evaluation.expected_answers import DOMAIN_KNOWLEDGE_BASE

logger = logging.getLogger(__name__)

# Stopwords for keyword filtering
STOPWORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are",
    "as", "at", "be", "because", "been", "before", "being", "below", "between", "both", "but",
    "by", "could", "did", "do", "does", "doing", "down", "during", "each", "few", "for", "from",
    "further", "had", "has", "have", "having", "he", "her", "here", "hers", "herself", "him",
    "himself", "his", "how", "i", "if", "in", "into", "is", "it", "its", "itself", "just", "me",
    "more", "most", "my", "myself", "no", "nor", "not", "now", "of", "off", "on", "once", "only",
    "or", "other", "ought", "our", "ours", "ourselves", "out", "over", "own", "same", "she",
    "should", "so", "some", "such", "than", "that", "the", "their", "theirs", "them", "themselves",
    "then", "there", "these", "they", "this", "those", "through", "to", "too", "under", "until",
    "up", "very", "was", "we", "were", "what", "when", "where", "which", "while", "who", "whom",
    "why", "with", "would", "you", "your", "yours", "yourself", "yourselves",
    "also", "therefore", "thus", "hence", "moreover", "called", "known", "means"
}

# Known common misconception / contradictory assertions
KNOWN_MISCONCEPTIONS = [
    (
        re.compile(r"\bthreads?\b[^.\n;]*?\b(?:do(?:es)?\s*not|don'?t|never)\s+share\b", re.IGNORECASE),
        "Incorrect assertion: Threads within the same process do share the code, data, and memory address space.",
    ),
    (
        re.compile(r"\bthreads?\b[^.\n;]*?\b(?:isolated|separate)\s+address\s+space\b", re.IGNORECASE),
        "Incorrect assertion: Threads share their parent process's address space; they do not have separate isolated address spaces.",
    ),
    (
        re.compile(r"\b(?:a\s+)?process\b[^.\n;]*?\b(?:is|as)\s+(?:a\s+)?lightweight\b|\bprocess\b[^.\n;]*?\blighter\s+than\s+thread\b", re.IGNORECASE),
        "Incorrect assertion: A process is a heavyweight execution unit; a thread is the lightweight unit.",
    ),
    (
        re.compile(r"\bpaging\b[^.\n;]*?\b(?:causes|leads\s+to|creates)\s+external\s+fragmentation\b", re.IGNORECASE),
        "Incorrect assertion: Paging eliminates external fragmentation; it is internal fragmentation that can occur in paging.",
    ),
    (
        re.compile(r"\bdeadlock\s+prevention\b[^.\n;]*?\b(?:same\s+as|is|equals)\s+(?:deadlock\s+)?avoidance\b", re.IGNORECASE),
        "Incorrect assertion: Deadlock prevention (invalidating Coffman conditions statically) is distinct from avoidance (dynamic runtime safety checks like Banker's Algorithm).",
    ),
    (
        re.compile(r"\b(?:udp)\b[^.\n;]*?\b(?:connection[- ]oriented|reliable)\b", re.IGNORECASE),
        "Incorrect assertion: UDP is a connectionless, best-effort protocol, not connection-oriented.",
    ),
    (
        re.compile(r"\b(?:tcp)\b[^.\n;]*?\b(?:connectionless|unreliable)\b", re.IGNORECASE),
        "Incorrect assertion: TCP is connection-oriented and reliable, not connectionless.",
    ),
]


def clean_tokens(text: str) -> List[str]:
    """Tokenize and normalize while stripping punctuation."""
    cleaned = re.sub(r"[^\w\s\-\.]", " ", text.lower())
    return [t.strip(".,;:?!") for t in cleaned.split() if len(t.strip(".,;:?!")) > 1]


def extract_meaningful_keywords(text: str, max_count: int = 10) -> List[str]:
    """Extracts distinctive technical terms from answer text, filtering common stopwords."""
    tokens = clean_tokens(text)
    meaningful = [t for t in tokens if len(t) > 2 and t not in STOPWORDS and not t.isdigit()]
    counts: Dict[str, int] = {}
    for t in meaningful:
        counts[t] = counts.get(t, 0) + 1

    # Preserve order of appearance while sorting by relevance
    seen = set()
    ordered = []
    for t in meaningful:
        if t not in seen:
            seen.add(t)
            ordered.append(t)
    return ordered[:max_count]


def try_summarize_with_gemini(
    student_answer: str,
    question_text: str,
    expected_answer: str,
    keywords: List[str],
) -> Optional[Dict[str, Any]]:
    """
    Calls Google Gemini API (if GEMINI_API_KEY or GOOGLE_API_KEY is available)
    to generate an academically objective, hallucination-free summary and concept analysis.
    """
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        return None

    try:
        import urllib.request

        prompt = (
            f"You are an academic examination assistant analyzing a student's handwritten answer.\n"
            f"Question Prompt: \"{question_text or 'Subjective Examination Question'}\"\n"
            f"Expected Reference Concepts: \"{expected_answer or 'Standard curriculum criteria'}\"\n"
            f"Original OCR Student Answer:\n\"\"\"{student_answer}\"\"\"\n\n"
            f"Strict Instructions:\n"
            f"1. Generate a concise 1-3 sentence summary of ONLY what the student actually wrote.\n"
            f"2. DO NOT invent facts, concepts, or details the student did not write.\n"
            f"3. DO NOT rewrite into flowery prose or alter the student's core meaning.\n"
            f"4. Do NOT penalize minor grammar/spelling errors unless they alter conceptual correctness.\n"
            f"5. Extract:\n"
            f"   - 'main_concepts': Array of key concepts/points written by student.\n"
            f"   - 'keywords': Array of technical keywords used by student.\n"
            f"   - 'correct_concepts': Array of concepts student correctly articulated.\n"
            f"   - 'missing_concepts': Array of expected concepts from reference that student omitted.\n"
            f"   - 'incorrect_concepts': Array of clearly wrong assertions (empty if none).\n"
            f"6. Return ONLY valid JSON with keys: summary, main_concepts, keywords, correct_concepts, missing_concepts, incorrect_concepts."
        )

        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
        }

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=12) as response:
            if response.status == 200:
                data = json.loads(response.read().decode("utf-8"))
                text_content = data["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(text_content)
                if "summary" in parsed:
                    logger.info("Successfully generated student answer summary via Gemini API.")
                    return parsed
    except Exception as exc:
        logger.warning("Gemini answer summarization note: %s. Using academic NLP engine.", exc)

    return None


def synthesize_nlp_summary(
    student_answer: str,
    question_text: str,
    expected_answer: str,
    provided_keywords: List[str],
) -> Dict[str, Any]:
    """
    Deterministic, offline academic NLP summarization and concept analysis engine.
    Extracts core points, identifies keywords, matches concepts with expected answer,
    and detects common technical contradictions without external network dependencies.
    """
    clean_student = student_answer.strip()

    # 1. Split into individual sentences
    raw_sentences = [
        s.strip()
        for s in re.split(r"(?:[\.\n\r]+(?:\s+|$))", clean_student)
        if len(s.strip()) > 8
    ]

    # 2. Extract technical keywords from student answer
    student_kws = extract_meaningful_keywords(clean_student, max_count=10)

    # 3. Identify main concepts present in student answer
    main_concepts: List[str] = []
    for s in raw_sentences[:5]:
        # Formulate concept phrases
        s_clean = re.sub(r"^(?:(?:q|ans|answer|question)\.?\s*\d+[\:\.\-]?\s*)", "", s, flags=re.IGNORECASE).strip()
        if len(s_clean) > 10:
            main_concepts.append(s_clean[:90] + ("..." if len(s_clean) > 90 else ""))

    if not main_concepts and student_kws:
        main_concepts = [f"Discussion of {kw.title()}" for kw in student_kws[:4]]

    # 4. Formulate Concise Summary based ONLY on student text
    if len(raw_sentences) == 1:
        summary = f"Student explains that {raw_sentences[0]}."
    elif len(raw_sentences) >= 2:
        # Combine first 2-3 key sentences
        summary = ". ".join(raw_sentences[:3]).strip()
        if not summary.endswith("."):
            summary += "."
    else:
        summary = f"Student response highlights {', '.join(student_kws[:5])}."

    # 5. Extract expected concepts from expected_answer / domain knowledge
    expected_clean = (expected_answer or "").strip()
    exp_tokens = set(extract_meaningful_keywords(expected_clean, max_count=16)) if expected_clean else set()
    if not exp_tokens and provided_keywords:
        exp_tokens = set(k.lower() for k in provided_keywords)

    correct_concepts: List[str] = []
    missing_concepts: List[str] = []

    # Check which expected concepts are present vs missing
    student_lower = clean_student.lower()
    for exp_kw in list(exp_tokens)[:8]:
        if exp_kw in student_lower or any(fuzz.ratio(exp_kw, skw) >= 85 for skw in student_kws):
            correct_concepts.append(f"Correctly addressed: {exp_kw.title()}")
        else:
            missing_concepts.append(f"Omitted concept: {exp_kw.title()}")

    # If domain knowledge contains key concepts, check them
    for topic, info in DOMAIN_KNOWLEDGE_BASE.items():
        if topic in (question_text or "").lower() or topic in expected_clean.lower():
            for kc in info.get("key_concepts", []):
                kc_lower = kc.lower()
                kc_terms = clean_tokens(kc_lower)
                overlap = sum(1 for t in kc_terms if t in student_lower)
                if overlap >= max(1, len(kc_terms) // 2):
                    entry = f"Articulated principle: {kc}"
                    if entry not in correct_concepts:
                        correct_concepts.append(entry)
                else:
                    entry = f"Missing discussion: {kc}"
                    if entry not in missing_concepts:
                        missing_concepts.append(entry)

    # 6. Detect Incorrect Concepts (Common Misconceptions / Inverted Logic)
    incorrect_concepts: List[str] = []
    for pattern, explanation in KNOWN_MISCONCEPTIONS:
        if pattern.search(clean_student):
            incorrect_concepts.append(explanation)

    return {
        "summary": summary,
        "main_concepts": main_concepts[:6],
        "keywords": student_kws,
        "correct_concepts": correct_concepts[:6],
        "missing_concepts": missing_concepts[:6],
        "incorrect_concepts": incorrect_concepts,
    }


def summarize_student_answer(req: AnswerSummarizeRequest) -> AnswerSummaryResult:
    """
    Main entry point for summarizing a single student's handwritten answer.
    Preserves original OCR text and returns structured conceptual breakdown.
    """
    raw_answer = (req.student_answer or "").strip()
    q_num = req.question_number or 1

    # Case 1: Empty or omitted answer
    if not raw_answer:
        exp_tokens = extract_meaningful_keywords(req.expected_answer or req.question_text or "", max_count=5)
        return AnswerSummaryResult(
            question_number=q_num,
            original_student_answer="",
            summary="No answer provided for this question.",
            main_concepts=[],
            keywords=[],
            correct_concepts=[],
            missing_concepts=[f"Omitted topic: {t.title()}" for t in exp_tokens],
            incorrect_concepts=[],
            summary_status="blank_answer",
        )

    # Case 2: Insufficient or mostly illegible content
    unclear_count = len(re.findall(r"\[UNCLEAR\]", raw_answer, re.IGNORECASE))
    tokens = clean_tokens(raw_answer)

    if unclear_count > 0 and len(tokens) <= (unclear_count + 3):
        exp_tokens = extract_meaningful_keywords(req.expected_answer or req.question_text or "", max_count=5)
        return AnswerSummaryResult(
            question_number=q_num,
            original_student_answer=raw_answer,
            summary="Handwritten text is largely unreadable [UNCLEAR] and insufficient for summarization.",
            main_concepts=[],
            keywords=[],
            correct_concepts=[],
            missing_concepts=[f"Unverified concept: {t.title()}" for t in exp_tokens],
            incorrect_concepts=[],
            summary_status="insufficient_content",
        )

    if len(tokens) < 4:
        return AnswerSummaryResult(
            question_number=q_num,
            original_student_answer=raw_answer,
            summary=f"Response is too brief ({len(tokens)} words) to generate a full conceptual summary: \"{raw_answer}\"",
            main_concepts=tokens,
            keywords=tokens,
            correct_concepts=[],
            missing_concepts=[f"Expected elaboration on: {t.title()}" for t in extract_meaningful_keywords(req.expected_answer or "", 4)],
            incorrect_concepts=[],
            summary_status="insufficient_content",
        )

    # Case 3: Standard Valid Answer
    # 1. Try Gemini Cloud AI
    cloud_data = try_summarize_with_gemini(
        student_answer=raw_answer,
        question_text=req.question_text or "",
        expected_answer=req.expected_answer or "",
        keywords=req.keywords or [],
    )

    if cloud_data and "summary" in cloud_data:
        return AnswerSummaryResult(
            question_number=q_num,
            original_student_answer=raw_answer,
            summary=cloud_data.get("summary", ""),
            main_concepts=cloud_data.get("main_concepts", []),
            keywords=cloud_data.get("keywords", []),
            correct_concepts=cloud_data.get("correct_concepts", []),
            missing_concepts=cloud_data.get("missing_concepts", []),
            incorrect_concepts=cloud_data.get("incorrect_concepts", []),
            summary_status="completed",
        )

    # 2. Local Academic NLP Engine
    nlp_data = synthesize_nlp_summary(
        student_answer=raw_answer,
        question_text=req.question_text or "",
        expected_answer=req.expected_answer or "",
        provided_keywords=req.keywords or [],
    )

    return AnswerSummaryResult(
        question_number=q_num,
        original_student_answer=raw_answer,
        summary=nlp_data["summary"],
        main_concepts=nlp_data["main_concepts"],
        keywords=nlp_data["keywords"],
        correct_concepts=nlp_data["correct_concepts"],
        missing_concepts=nlp_data["missing_concepts"],
        incorrect_concepts=nlp_data["incorrect_concepts"],
        summary_status="completed",
    )


def summarize_answers_batch(req: BatchSummarizeRequest) -> BatchSummarizeResponse:
    """
    Summarizes an entire submission or list of student answers in batch.
    """
    results: List[AnswerSummaryResult] = []
    for item in req.answers:
        res = summarize_student_answer(item)
        results.append(res)

    return BatchSummarizeResponse(
        success=True,
        summaries=results,
        message=f"Successfully summarized {len(results)} student answer(s).",
    )
