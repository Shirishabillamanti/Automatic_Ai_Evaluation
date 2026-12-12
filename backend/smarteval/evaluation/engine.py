"""
backend/app/evaluation/engine.py
================================
Automatic Subjective Answer Evaluation Engine.
Meets Section 9 Requirements:
- Semantic similarity: 70% weight
- Keyword coverage: 30% weight
- combined_score = (0.70 * semantic_score) + (0.30 * keyword_coverage)
- suggested_marks = round_to_0.5(combined_score * maximum_marks)
- Capped at maximum marks
- Matched and missing keyword tracking
- Explanation of marks calculation
- Configurable weights
"""

from __future__ import annotations
import math
import re
import logging
from typing import List, Tuple, Dict, Any, Optional
from rapidfuzz import fuzz

from smarteval.schemas.ocr_schemas import (
    QuestionModelAnswer,
    QuestionEvaluationResult,
    RubricCriterion,
    EvaluationRequest,
    EvaluationResponse,
)
from smarteval.evaluation.similarity import (
    compute_semantic_similarity as compute_sbert_similarity,
    calculate_cosine_similarity,
)

logger = logging.getLogger(__name__)


def clean_and_tokenize(text: str) -> List[str]:
    """Tokenize and normalize text while preserving alphanumeric tokens."""
    if not text:
        return []
    cleaned = re.sub(r"[^\w\s\-\.]", " ", text.lower())
    tokens = [t.strip() for t in cleaned.split() if len(t.strip()) > 1]
    return tokens


def extract_keywords_from_text(text: str) -> List[str]:
    """Extract key technical terms or concepts from question text when no answer key is provided."""
    stop_words = {
        "what", "is", "are", "explain", "describe", "discuss", "define", "the", "a", "an",
        "and", "or", "in", "of", "to", "for", "with", "between", "versus", "vs", "using",
        "by", "from", "at", "on", "as", "how", "why", "which", "give", "state", "list",
        "compare", "contrast", "differentiate", "briefly", "short", "note", "notes",
        "write", "detail", "details", "illustrate", "calculate", "determine"
    }
    tokens = clean_and_tokenize(text)
    meaningful = [t for t in tokens if len(t) > 2 and t not in stop_words]
    seen = set()
    result = []
    for m in meaningful:
        if m not in seen:
            seen.add(m)
            result.append(m)
    return result


def compute_semantic_similarity(student_text: str, model_text: str) -> float:
    """
    Computes semantic similarity between student text and model answer in [0, 1].
    Uses Sentence-BERT (all-MiniLM-L6-v2) dense sentence embeddings and cosine similarity.
    Captures conceptual paraphrasing and synonymy accurately.
    """
    res = compute_sbert_similarity(student_answer=student_text, expected_answer=model_text)
    return float(res.cosine_similarity)


def evaluate_keyword_coverage(student_text: str, keywords: List[str]) -> Tuple[float, List[str], List[str]]:
    """
    Computes keyword coverage fraction in [0, 1].
    Permits harmless spelling and morphological inflection differences (e.g. 'allocating' vs 'allocation')
    using partial ratio threshold >= 82.
    Returns: (coverage_ratio, matched_keywords, missing_keywords).
    """
    if not keywords:
        return 1.0, [], []

    s_clean = student_text.lower()
    matched: List[str] = []
    missing: List[str] = []

    for kw in keywords:
        clean_kw = kw.strip().lower()
        if not clean_kw:
            continue

        # Check exact presence first
        if clean_kw in s_clean:
            matched.append(kw)
            continue

        # Check fuzzy token presence for spelling/morphological tolerance
        found = False
        words = clean_and_tokenize(s_clean)
        for w in words:
            if fuzz.ratio(clean_kw, w) >= 82 or fuzz.partial_ratio(clean_kw, w) >= 88:
                matched.append(kw)
                found = True
                break

        if not found:
            missing.append(kw)

    total_valid = len(matched) + len(missing)
    coverage = (len(matched) / total_valid) if total_valid > 0 else 1.0

    return round(coverage, 3), matched, missing


def find_best_evidence_sentence(student_text: str, criterion_text: str) -> Tuple[str, float]:
    """Finds the most relevant sentence or phrase in the student text demonstrating a rubric point."""
    if not student_text.strip():
        return "[No answer provided for this question]", 0.0

    # Split into sentences or lines
    sentences = [s.strip() for s in re.split(r"(?:[\.\n\r]+|\band\b)", student_text) if len(s.strip()) > 5]
    if not sentences:
        return student_text.strip()[:160], 0.4

    best_s = sentences[0]
    best_score = 0.0

    c_clean = criterion_text.lower()
    for s in sentences:
        s_clean = s.lower()
        score = fuzz.token_set_ratio(c_clean, s_clean) / 100.0
        if score > best_score:
            best_score = score
            best_s = s

    if best_score < 0.25:
        return "[Criterion not directly addressed in student response]", best_score

    # Return clean sentence as evidence quote
    return f'"{best_s.strip()}"', best_score


def evaluate_rubric_criteria(
    rubric_points: List[Dict[str, Any]],
    student_answer_text: str,
    question_max_marks: float,
    model_answer: str,
    keywords: List[str],
) -> List[RubricCriterion]:
    """Evaluates point-by-point rubric criteria, matching evidence quotes and calculating status."""
    criteria_results: List[RubricCriterion] = []

    # If no predefined rubric points, generate from model answer / keywords
    active_points = rubric_points
    if not active_points:
        # Create 2-3 logical criteria based on question max marks
        if question_max_marks <= 5.0:
            active_points = [
                {"criterion_id": "c1", "criterion_text": f"Core Definition & Concepts ({', '.join(keywords[:2]) if keywords else 'Foundations'})", "max_marks": round_to_half_step(question_max_marks * 0.6)},
                {"criterion_id": "c2", "criterion_text": f"Explanation & Application ({', '.join(keywords[2:4]) if len(keywords) > 2 else 'Details'})", "max_marks": round_to_half_step(question_max_marks * 0.4)},
            ]
        else:
            active_points = [
                {"criterion_id": "c1", "criterion_text": f"Conceptual Definition & Principles ({', '.join(keywords[:2]) if keywords else 'Principles'})", "max_marks": round_to_half_step(question_max_marks * 0.4)},
                {"criterion_id": "c2", "criterion_text": f"Technical Elaboration & Methodology ({', '.join(keywords[2:4]) if len(keywords) > 2 else 'Methodology'})", "max_marks": round_to_half_step(question_max_marks * 0.35)},
                {"criterion_id": "c3", "criterion_text": f"Examples, Architecture & Practical Analysis", "max_marks": round_to_half_step(question_max_marks * 0.25)},
            ]

    # Normalize total criteria marks so they do not exceed question_max_marks
    total_pts = sum(float(p.get("max_marks", 2.0)) for p in active_points)
    scale = (question_max_marks / total_pts) if total_pts > question_max_marks and total_pts > 0 else 1.0

    for idx, p in enumerate(active_points, start=1):
        c_id = p.get("criterion_id", f"crit_{idx}")
        c_text = p.get("criterion_text", f"Criterion {idx}")
        c_marks = round_to_half_step(float(p.get("max_marks", 2.0)) * scale)
        p_keywords = p.get("keywords", []) or [k for k in keywords if k.lower() in c_text.lower()]

        # Evaluate against student text
        evidence, sim_score = find_best_evidence_sentence(student_answer_text, c_text)
        kw_cov, matched_kws, missing_kws = evaluate_keyword_coverage(student_answer_text, p_keywords) if p_keywords else (1.0, [], [])

        combined_crit = (0.65 * sim_score) + (0.35 * kw_cov)

        if combined_crit >= 0.65 or sim_score >= 0.72:
            status = "Met"
            score_awarded = c_marks
        elif combined_crit >= 0.32 or sim_score >= 0.38:
            status = "Partially Met"
            score_awarded = round_to_half_step(c_marks * 0.5)
        else:
            status = "Not Met"
            score_awarded = 0.0

        criteria_results.append(
            RubricCriterion(
                criterion_id=c_id,
                criterion_text=c_text,
                max_marks=c_marks,
                status=status,
                evidence_quote=evidence,
                matched_keywords=matched_kws,
                missing_keywords=missing_kws,
                score_awarded=score_awarded,
            )
        )

    return criteria_results


def round_to_half_step(val: float) -> float:
    """Rounds a float to the nearest 0.5 step."""
    return round(val * 2.0) / 2.0


def evaluate_single_question(
    q: QuestionModelAnswer,
    student_answer_text: str,
    weight_semantic: float = 0.70,
    weight_keyword: float = 0.30,
) -> QuestionEvaluationResult:
    """
    Evaluates one student answer against the model answer or question prompt and concepts.
    Works seamlessly without an answer key by analyzing question concepts and student answer.
    Computes semantic score, keyword coverage, combined score, and rounded marks.
    Also produces point-by-point criteria with evidence quotes.

    Safely handles:
    - Empty or omitted answers -> 0 marks with explicit explanation.
    - Illegible or [UNCLEAR] handwritten content -> 0 marks, flagged for review.
    - Anti-keyword stuffing -> Prevents full marks from pure keyword dumping without semantic structure.
    """
    reference_text = q.model_answer.strip() if q.model_answer and q.model_answer.strip() else q.question_text
    keywords = q.keywords if q.keywords else extract_keywords_from_text(q.question_text)
    student_clean = (student_answer_text or "").strip()

    # Case 1: Empty or omitted answer
    if not student_clean:
        logger.info("Question %s evaluated with EMPTY answer -> 0.0 marks", q.question_number)
        return QuestionEvaluationResult(
            question_number=q.question_number,
            question_text=q.question_text,
            student_answer="[No answer provided for this question]",
            model_answer=reference_text,
            max_marks=q.max_marks,
            semantic_score=0.0,
            semantic_similarity_percentage=0.0,
            similarity_model="all-MiniLM-L6-v2",
            similarity_status="empty_answer",
            keyword_score=0.0,
            combined_score=0.0,
            suggested_marks=0.0,
            teacher_final_marks=0.0,
            matched_keywords=[],
            missing_keywords=keywords,
            criteria=[
                RubricCriterion(
                    criterion_id="crit_empty",
                    criterion_text="Attempted Question Content & Technical Concepts",
                    max_marks=q.max_marks,
                    status="Not Met",
                    evidence_quote="[No response found for this question]",
                    matched_keywords=[],
                    missing_keywords=keywords,
                    score_awarded=0.0,
                )
            ],
            explanation=f"Question {q.question_number} was unattempted or no matching answer was found in script. Awarded 0.0 / {q.max_marks} Marks.",
            confidence=95.0,
            ai_feedback="Unattempted question. No handwritten response identified.",
            teacher_feedback="",
            teacher_override_reason="",
            is_overridden=False,
        )

    # Case 2: Unclear or largely illegible answer (e.g. mostly [UNCLEAR] tokens)
    tokens = clean_and_tokenize(student_clean)
    unclear_matches = re.findall(r"\[UNCLEAR\]", student_clean, re.IGNORECASE)
    unclear_count = len(unclear_matches)
    is_mostly_unclear = unclear_count > 0 and (unclear_count >= max(1, len(tokens) * 0.5) or len(tokens) <= 2)

    if is_mostly_unclear:
        logger.info("Question %s evaluated with UNREADABLE handwriting (%d unclear tokens) -> 0.0 marks", q.question_number, unclear_count)
        return QuestionEvaluationResult(
            question_number=q.question_number,
            question_text=q.question_text,
            student_answer=student_clean,
            model_answer=reference_text,
            max_marks=q.max_marks,
            semantic_score=0.0,
            semantic_similarity_percentage=0.0,
            similarity_model="all-MiniLM-L6-v2",
            similarity_status="insufficient_content",
            keyword_score=0.0,
            combined_score=0.0,
            suggested_marks=0.0,
            teacher_final_marks=0.0,
            matched_keywords=[],
            missing_keywords=keywords,
            criteria=[
                RubricCriterion(
                    criterion_id="crit_unclear",
                    criterion_text="Legible Technical Handwriting & Explanation",
                    max_marks=q.max_marks,
                    status="Not Met",
                    evidence_quote="[Handwritten text flagged as illegible or unclear]",
                    matched_keywords=[],
                    missing_keywords=keywords,
                    score_awarded=0.0,
                )
            ],
            explanation=f"Answer is largely unreadable ({unclear_count} [UNCLEAR] tokens detected). Awarded 0.0 / {q.max_marks} Marks. Teacher verification required.",
            confidence=78.0,
            ai_feedback="Handwriting was illegible or degraded. Flagged for teacher manual review.",
            teacher_feedback="",
            teacher_override_reason="",
            is_overridden=False,
        )

    # Case 3: Standard evaluation with semantic and content analysis
    sim_res = compute_sbert_similarity(
        student_answer=student_clean,
        expected_answer=reference_text,
        question_number=q.question_number,
        question_text=q.question_text,
    )
    sem_score = float(sim_res.cosine_similarity)
    sem_pct = float(sim_res.similarity_percentage)
    similarity_model = sim_res.model_name
    similarity_status = sim_res.similarity_status

    if not q.model_answer or not q.model_answer.strip():
        sem_score = max(sem_score, min(1.0, sem_score * 1.25))

    kw_score, matched_kws, missing_kws = evaluate_keyword_coverage(student_clean, keywords)

    combined_score = (weight_semantic * sem_score) + (weight_keyword * kw_score)

    # Anti-Keyword Stuffing / Structure Integrity Guard:
    # A student who just dumps keywords without coherent explanations cannot receive full marks.
    cap_note = ""
    if sem_score < 0.35 and kw_score > 0.40:
        combined_score = min(combined_score, 0.35)
        cap_note = " (Score capped at 35% due to keyword listing without semantic explanation)"
    elif sem_score < 0.50 and kw_score > 0.65:
        combined_score = min(combined_score, 0.50)
        cap_note = " (Score capped at 50% due to incomplete conceptual reasoning)"

    combined_score = max(0.0, min(1.0, combined_score))
    raw_marks = combined_score * q.max_marks
    suggested = min(q.max_marks, max(0.0, round_to_half_step(raw_marks)))

    # Point-by-point criteria evaluation
    criteria = evaluate_rubric_criteria(
        rubric_points=q.rubric_points or [],
        student_answer_text=student_clean,
        question_max_marks=q.max_marks,
        model_answer=reference_text,
        keywords=keywords,
    )

    explanation = (
        f"Score Formula: ({weight_semantic*100:.0f}% × {sem_score:.2f} Semantic [{sem_pct:.1f}% Sentence-BERT]) + "
        f"({weight_keyword*100:.0f}% × {kw_score:.2f} Keywords: {len(matched_kws)}/{len(keywords)}) = "
        f"{combined_score:.2f} × {q.max_marks} = {raw_marks:.2f} → {suggested:.1f} Marks.{cap_note}"
    )

    feedback = (
        f"Demonstrated good conceptual alignment ({sem_pct:.1f}%). "
        f"Matched {len(matched_kws)}/{len(keywords)} key concepts."
        if suggested >= (q.max_marks * 0.7)
        else f"Partial response. Missing key concepts: {', '.join(missing_kws[:3]) if missing_kws else 'Detail expansion needed'}."
    )

    logger.info("Question %s evaluated -> Suggested %.1f/%.1f (Sem: %.2f, Kw: %.2f)",
                q.question_number, suggested, q.max_marks, sem_score, kw_score)

    return QuestionEvaluationResult(
        question_number=q.question_number,
        question_text=q.question_text,
        student_answer=student_clean,
        model_answer=reference_text,
        max_marks=q.max_marks,
        semantic_score=round(sem_score, 4),
        semantic_similarity_percentage=sem_pct,
        similarity_model=similarity_model,
        similarity_status=similarity_status,
        keyword_score=kw_score,
        combined_score=round(combined_score, 3),
        suggested_marks=suggested,
        teacher_final_marks=suggested,
        matched_keywords=matched_kws,
        missing_keywords=missing_kws,
        criteria=criteria,
        explanation=explanation,
        confidence=round(max(75.0, min(97.0, 80.0 + sem_score * 16.0)), 1),
        ai_feedback=feedback,
        teacher_feedback="",
        teacher_override_reason="",
        is_overridden=False,
    )


def evaluate_submission(req: EvaluationRequest) -> EvaluationResponse:
    """
    Evaluates an entire submission across all examination questions.
    Ensures every student answer is matched with the correct question.
    Never falls back to assigning the whole document text to unmatched questions.
    """
    q_results: List[QuestionEvaluationResult] = []
    total_max = 0.0
    total_suggested = 0.0

    logger.info("Starting evaluation for submission: %s (Exam: %s, Student: %s)",
                req.submission_id, req.exam_id, req.student_name)

    # Pre-segment student text using handwritten answer segmenter
    segmented_map = {}
    expected_q_nums = [q.question_number for q in req.questions]
    if req.student_answers_text:
        try:
            from smarteval.ocr.segmentation import answer_segmenter
            segmented_map = answer_segmenter.segment_text(
                req.student_answers_text,
                expected_questions=expected_q_nums,
            )
        except Exception as exc:
            logger.warning("Error in answer_segmenter.segment_text: %s", exc)

    for q_idx, q in enumerate(req.questions):
        q_ans = ""
        q_str = str(q.question_number)

        # 1. Check explicit per_question_answers
        if req.per_question_answers and q.question_number in req.per_question_answers:
            q_ans = req.per_question_answers[q.question_number]
        elif req.per_question_answers and q_str in req.per_question_answers:
            q_ans = req.per_question_answers[q_str]
        # 2. Check segmented map from handwritten segmenter
        elif q_str in segmented_map and segmented_map[q_str].strip():
            q_ans = segmented_map[q_str].strip()
        else:
            # 3. Fallback regex supporting Roman numerals and common OCR character substitutions
            num_pattern = rf"{q.question_number}"
            if q.question_number == 1:
                num_pattern = r"(?:1|[IVXivx]+|[Il\|])"
            elif q.question_number == 2:
                num_pattern = r"(?:2|II|ii)"
            elif q.question_number == 3:
                num_pattern = r"(?:3|III|iii)"

            # Lookahead should target other questions in this exam
            other_q_nums = [str(x) for x in expected_q_nums if x != q.question_number]
            if other_q_nums:
                lookahead_nums = "|".join(other_q_nums)
                lookahead = rf"(?=(?:(?:Q|Question|Que|Ques|Ans|Answer)\s*(?:{lookahead_nums})[:\.\)\-\s]|\b(?:{lookahead_nums})[\.\)]\s*(?:[A-Z]|\?))|$)"
            else:
                lookahead = r"$"

            pattern = rf"(?:(?:Q|Question|Que|Ques|Ans|Answer)\s*{num_pattern}[:\.\)\-\s]|\b{num_pattern}[\.\)\-\s])(.*?){lookahead}"
            match = re.search(pattern, req.student_answers_text, re.DOTALL | re.IGNORECASE)
            if match and match.group(1).strip():
                q_ans = match.group(1).strip()
            elif len(req.questions) == 1:
                # Single-question exam: full text is candidate's answer
                q_ans = req.student_answers_text.strip()
            else:
                # Multi-question exam: question header was not found
                q_ans = ""
                logger.warning("Question %s not matched in student text for submission %s; assigning empty answer.",
                               q.question_number, req.submission_id)

        res = evaluate_single_question(
            q,
            q_ans,
            weight_semantic=req.weight_semantic,
            weight_keyword=req.weight_keyword,
        )
        q_results.append(res)
        total_max += res.max_marks
        total_suggested += res.suggested_marks

    pct = round((total_suggested / total_max * 100.0), 1) if total_max > 0 else 0.0
    avg_conf = (
        round(sum(r.confidence for r in q_results) / len(q_results), 1)
        if q_results
        else 90.0
    )

    eval_id = f"eval_{req.submission_id}_{int(math.floor(total_suggested))}"
    logger.info("Evaluation complete for %s: Total %.1f/%.1f (%.1f%%)",
                req.submission_id, total_suggested, total_max, pct)

    return EvaluationResponse(
        evaluation_id=eval_id,
        submission_id=req.submission_id,
        exam_id=req.exam_id,
        roll_number=req.roll_number,
        student_name=req.student_name,
        total_max_marks=total_max,
        total_suggested_marks=total_suggested,
        total_final_marks=total_suggested,
        overall_percentage=pct,
        overall_confidence=avg_conf,
        status="pending_review",
        questions=q_results,
        overall_feedback=f"AI Evaluated via 70/30 Semantic-Keyword Rubric. Total: {total_suggested}/{total_max} ({pct}%). Review and moderate marks before publishing.",
        evaluated_at="",
    )
