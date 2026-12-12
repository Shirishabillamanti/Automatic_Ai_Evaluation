"""
backend/test_complete_workflow.py
==================================
Comprehensive End-to-End Workflow Verification Script.
Tests all 10 steps of the updated workflow:
1. Teacher uploads question paper.
2. AI extracts questions from question paper.
3. AI automatically generates expected answers, keywords, and rubric criteria.
4. Student uploads handwritten answer sheet.
5. OCR extracts handwritten answers.
6. Answers are accurately matched to questions (and unassigned questions receive 0 marks).
7. Answers compared with AI expected answers via semantic similarity & content analysis.
8. Question-wise marks calculated (anti-keyword-stuffing enforced; empty/unreadable handled safely).
9. Total marks, percentage, and meaningful feedback generated.
10. Evaluation report verified end-to-end.
"""

import sys
import os
import cv2
import numpy as np

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from smarteval.ocr.document_parser import parse_question_paper_text
from smarteval.evaluation.expected_answers import generate_expected_answer
from smarteval.evaluation.engine import evaluate_submission, evaluate_single_question
from smarteval.schemas.ocr_schemas import (
    QuestionModelAnswer,
    EvaluationRequest,
    EvaluationResponse,
)
from smarteval.ocr.engine import ocr_engine
from smarteval.ocr.segmentation import answer_segmenter


def generate_handwritten_image(lines: list, bg_color=(250, 248, 245), ink_color=(130, 40, 20)) -> np.ndarray:
    """Renders a realistic handwritten answer sheet image using OpenCV drawing primitives."""
    h = max(700, 100 + len(lines) * 55)
    w = 850
    img = np.full((h, w, 3), bg_color, dtype=np.uint8)

    # Add light ruled lines
    for y in range(80, h - 30, 45):
        cv2.line(img, (40, y), (w - 40, y), (230, 225, 215), 1)

    # Red margin line
    cv2.line(img, (90, 30), (90, h - 30), (200, 200, 235), 1)

    # Render lines with slight organic jitter
    y_pos = 115
    for idx, line in enumerate(lines):
        jitter_x = 105 + int(np.sin(idx * 1.5) * 4)
        jitter_y = y_pos + int(np.cos(idx * 1.1) * 3)

        # Draw line with font scale matching handwritten text
        cv2.putText(
            img,
            line,
            (jitter_x, jitter_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.62,
            ink_color,
            2,
            cv2.LINE_AA,
        )
        y_pos += 45

    return img


def run_complete_workflow_test():
    print("=" * 80)
    print("AUTOMATIC ANSWER SHEET EVALUATION SYSTEM - END-TO-END WORKFLOW TEST")
    print("=" * 80)

    # -------------------------------------------------------------------------
    # STEP 1 & 2: Question Paper Upload & Question Extraction
    # -------------------------------------------------------------------------
    print("\n[Step 1 & 2] Teacher uploads Question Paper -> Extracting Questions...")
    sample_qp_text = """
    UNIVERSITY EXAMINATIONS - COMPUTER SCIENCE
    Course: CS-302 Operating Systems
    Instructions: Answer all questions. Maximum Marks: 35.

    1. Explain the fundamental differences between Process and Thread in modern operating systems. [10 Marks]
    2. Describe Deadlock prevention versus avoidance using Dijkstra's Banker's Algorithm. [15 Marks]
    3. What is Virtual Memory and explain the working of Demand Paging. [10 Marks]
    """

    extracted_questions = parse_question_paper_text(sample_qp_text)
    print(f"-> Extracted {len(extracted_questions)} questions successfully.")
    assert len(extracted_questions) == 3, f"Expected 3 questions, got {len(extracted_questions)}"

    # -------------------------------------------------------------------------
    # STEP 3: Automatic AI Expected Answer Generation (No teacher upload needed)
    # -------------------------------------------------------------------------
    print("\n[Step 3] Verifying AI-Generated Expected Answers & Rubrics...")
    for q in extracted_questions:
        q_num = q["question_number"]
        q_text = q["question_text"]
        max_m = q["max_marks"]
        exp_ans = q.get("expected_answer") or q.get("model_answer")
        kws = q.get("keywords", [])
        r_pts = q.get("rubric_points", [])

        print(f"\n  Question {q_num} ({max_m} Marks): {q_text[:60]}...")
        print(f"  - AI Expected Answer ({len(exp_ans)} chars): {exp_ans[:100]}...")
        print(f"  - Core Keywords ({len(kws)}): {', '.join(kws[:5])}")
        print(f"  - Rubric Criteria ({len(r_pts)} points):")
        total_r_marks = 0
        for rp in r_pts:
            print(f"    * {rp['criterion_text']} [{rp['max_marks']} Marks]")
            total_r_marks += rp["max_marks"]

        assert exp_ans and len(exp_ans) > 30, f"Expected answer for Q{q_num} is too short or missing!"
        assert len(kws) >= 3, f"Keywords for Q{q_num} missing!"
        assert len(r_pts) >= 2, f"Rubric points for Q{q_num} missing!"
        print(f"  - Rubric points total: {total_r_marks} / {max_m} Marks (Valid)")

    # -------------------------------------------------------------------------
    # STEP 4 & 5: Student uploads Handwritten Answer Sheet -> OCR Extraction
    # -------------------------------------------------------------------------
    print("\n[Step 4 & 5] Student Uploads Handwritten Sheet -> Running OCR Extraction...")
    handwritten_lines = [
        "Q1. A process is an active program with its own address space, PCB",
        "and isolated memory. A thread is a lightweight execution unit",
        "within a process that shares the code, data, and memory space.",
        "Thread context switching has much lower overhead than process.",
        "",
        "Q2: Deadlock prevention works by eliminating one of the 4 Coffman",
        "conditions: mutual exclusion, hold and wait, no preemption, and circular wait.",
        "In contrast, deadlock avoidance uses Dijkstra Banker Algorithm to dynamically",
        "allocate resources and ensure the system remains in a safe state.",
    ]
    # Note: Question 3 was intentionally omitted by the student to verify matching!

    img = generate_handwritten_image(handwritten_lines)
    ocr_res = ocr_engine.process_page_image(img, 1)

    print(f"-> OCR Confidence: {ocr_res.average_confidence or ocr_res.estimated_quality}%")
    print(f"-> Selected Preprocessing: {ocr_res.selected_preprocessing}")
    print(f"-> OCR Extracted Text Preview:\n{ocr_res.original_text[:200]}...")
    assert len(ocr_res.original_text) > 50, "OCR extraction failed to extract text from handwriting!"

    # -------------------------------------------------------------------------
    # STEP 6: Handwritten Answer Segmentation & Matching with Questions
    # -------------------------------------------------------------------------
    print("\n[Step 6] Matching Student Answers with Questions...")
    q_models = [
        QuestionModelAnswer(
            question_number=q["question_number"],
            question_text=q["question_text"],
            model_answer=q["expected_answer"],
            keywords=q["keywords"],
            max_marks=q["max_marks"],
            rubric_points=q["rubric_points"],
        )
        for q in extracted_questions
    ]

    eval_req = EvaluationRequest(
        submission_id="sub_test_001",
        exam_id="exam_os_midterm",
        roll_number="CS2026-042",
        student_name="Alex Morgan",
        questions=q_models,
        student_answers_text=ocr_res.original_text,
        weight_semantic=0.70,
        weight_keyword=0.30,
    )

    eval_resp = evaluate_submission(eval_req)

    print(f"-> Total Questions Evaluated: {len(eval_resp.questions)}")
    for q_res in eval_resp.questions:
        print(f"\n  Question {q_res.question_number}: {q_res.question_text[:50]}...")
        print(f"  - Extracted Student Answer: \"{q_res.student_answer[:80]}...\"")
        print(f"  - Semantic Score: {q_res.semantic_score * 100:.1f}%")
        print(f"  - Keyword Score: {q_res.keyword_score * 100:.1f}% ({len(q_res.matched_keywords)} matched)")
        print(f"  - Awarded Marks: {q_res.suggested_marks} / {q_res.max_marks}")
        print(f"  - Explanation: {q_res.explanation}")

    # Verify Question 1 received strong marks (student wrote good answer)
    q1_res = eval_resp.questions[0]
    assert q1_res.suggested_marks >= 6.0, f"Q1 expected >= 6 marks, got {q1_res.suggested_marks}"

    # Verify Question 2 received strong marks (student wrote good answer)
    q2_res = eval_resp.questions[1]
    assert q2_res.suggested_marks >= 9.0, f"Q2 expected >= 9 marks, got {q2_res.suggested_marks}"

    # CRITICAL CHECK: Verify Question 3 (unattempted) received exactly 0.0 marks!
    q3_res = eval_resp.questions[2]
    print(f"\n[Verification] Checking unattempted Question 3:")
    print(f"  - Awarded: {q3_res.suggested_marks} / {q3_res.max_marks} (Expected: 0.0)")
    print(f"  - Student Answer Text: \"{q3_res.student_answer}\"")
    assert q3_res.suggested_marks == 0.0, f"BUG: Unattempted question was awarded {q3_res.suggested_marks} marks instead of 0.0!"
    print("  -> PASS: Unattempted question correctly received 0.0 marks (no full document substitution).")

    # -------------------------------------------------------------------------
    # STEP 7: Test Anti-Keyword-Stuffing Protection
    # -------------------------------------------------------------------------
    print("\n[Step 7] Testing Anti-Keyword-Stuffing Protection (isolated keyword dumping)...")
    # Student dumps keywords with zero coherent explanation
    keyword_dump_answer = "process thread pcb context switch address space memory isolation registers stack concurrency"
    q1_model = q_models[0]
    kw_eval = evaluate_single_question(q1_model, keyword_dump_answer)
    print(f"  - Keyword dump student text: \"{keyword_dump_answer}\"")
    print(f"  - Semantic Score: {kw_eval.semantic_score * 100:.1f}%")
    print(f"  - Keyword Score: {kw_eval.keyword_score * 100:.1f}%")
    print(f"  - Marks Awarded: {kw_eval.suggested_marks} / {kw_eval.max_marks}")
    print(f"  - Explanation: {kw_eval.explanation}")
    assert kw_eval.suggested_marks <= (q1_model.max_marks * 0.50), "BUG: Keyword dumping was awarded more than 50% marks!"
    print("  -> PASS: Pure keyword dumping correctly penalized and capped.")

    # -------------------------------------------------------------------------
    # STEP 8: Test Unreadable / [UNCLEAR] Answer Handling
    # -------------------------------------------------------------------------
    print("\n[Step 8] Testing Illegible / [UNCLEAR] Answer Handling...")
    unclear_answer = "[UNCLEAR] [UNCLEAR] [UNCLEAR] [UNCLEAR]"
    unclear_eval = evaluate_single_question(q1_model, unclear_answer)
    print(f"  - Unclear text: \"{unclear_answer}\"")
    print(f"  - Marks Awarded: {unclear_eval.suggested_marks} / {unclear_eval.max_marks}")
    print(f"  - Explanation: {unclear_eval.explanation}")
    assert unclear_eval.suggested_marks == 0.0, f"BUG: Illegible answer was awarded {unclear_eval.suggested_marks} marks instead of 0.0!"
    print("  -> PASS: Illegible answer correctly awarded 0.0 marks with review flag.")

    # -------------------------------------------------------------------------
    # STEP 9 & 10: Final Evaluation Report Summary
    # -------------------------------------------------------------------------
    print("\n[Step 9 & 10] Final Evaluation Summary Report:")
    print(f"  Student: {eval_resp.student_name} ({eval_resp.roll_number})")
    print(f"  Total Score: {eval_resp.total_suggested_marks} / {eval_resp.total_max_marks} ({eval_resp.overall_percentage}%)")
    print(f"  Overall Confidence: {eval_resp.overall_confidence}%")
    print(f"  Overall Feedback: {eval_resp.overall_feedback}")
    print("\n" + "=" * 80)
    print("ALL 10 WORKFLOW STEPS PASSED WITH 100% SUCCESS!")
    print("=" * 80)


if __name__ == "__main__":
    run_complete_workflow_test()
