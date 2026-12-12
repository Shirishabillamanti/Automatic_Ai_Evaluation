import os
import sys

backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from smarteval.ocr.preprocessing import safe_read_image
from smarteval.ocr.engine import ocr_engine
from smarteval.ocr.segmentation import answer_segmenter
from smarteval.schemas.ocr_schemas import EvaluationRequest, QuestionModelAnswer
from smarteval.evaluation.engine import evaluate_submission

print("=== STEP 1: OCR Processing with Updated Geometric Line Reconstruction ===")
test_img_path = os.path.join(backend_dir, "uploads", "pages", "job_c11a4b8bd040", "original_upload.png")
if not os.path.exists(test_img_path):
    print("Test image not found!")
    sys.exit(1)

img = safe_read_image(test_img_path)
page_res = ocr_engine.process_page_image(img, page_number=1)

print(f"Selected Preprocessing Variant: {page_res.selected_preprocessing}")
print(f"Line Count: {page_res.line_count}, Word Count: {page_res.word_count}")
print(f"Confidence/Estimated Quality: {page_res.average_confidence or page_res.estimated_quality}")
print("\n--- SAMPLE EXTRACTED TEXT (First 350 chars) ---")
print(page_res.original_text[:350])
print("----------------------------------------------")

print("\n=== STEP 2: Segmentation with Expected Questions [1, 2, 3, 4] ===")
segmented = answer_segmenter.segment_document([page_res], expected_questions=[1, 2, 3, 4])
print(f"Total Segmented Questions: {len(segmented)}")
for s in segmented:
    q_num = s.get("question_number")
    text_preview = s.get("answer_text", "").replace("\n", " ")[:90]
    print(f"  Q{q_num}: {text_preview}...")

assert len(segmented) >= 4, f"Expected at least 4 segmented questions, got {len(segmented)}"
q_nums = [s.get("question_number") for s in segmented]
assert "1" in q_nums and "2" in q_nums and "3" in q_nums and "4" in q_nums, f"Missing core questions: {q_nums}"

print("\n=== STEP 3: Automated Evaluation with 70% Sentence-BERT & 30% Keywords ===")
questions = [
    QuestionModelAnswer(
        question_number=1,
        question_text="Explain the features of Java.",
        model_answer="Java is a high-level, object-oriented programming language. Features include simple, object-oriented, platform independent, secure, and robust.",
        max_marks=5.0,
        keywords=["object-oriented", "platform independent", "simple", "secure", "robust"]
    ),
    QuestionModelAnswer(
        question_number=2,
        question_text="What is inheritance? Explain its types with an example.",
        model_answer="Inheritance is the mechanism in which one class acquires the properties and methods of another class. Types: Single, Multilevel, Hierarchical. Example: class Dog extends Animal.",
        max_marks=5.0,
        keywords=["inheritance", "properties", "single", "multilevel", "hierarchical", "animal", "dog"]
    ),
    QuestionModelAnswer(
        question_number=3,
        question_text="Explain the difference between JDK, JRE and JVM.",
        model_answer="JDK is for developing and compiling programs. JRE provides runtime environment. JVM executes bytecode.",
        max_marks=5.0,
        keywords=["jdk", "jre", "jvm", "development kit", "runtime environment", "virtual machine", "bytecode"]
    ),
    QuestionModelAnswer(
        question_number=4,
        question_text="Explain method overloading and method overriding with suitable examples.",
        model_answer="Method Overloading: same method name with different parameters. Method Overriding: child class provides its own specific implementation of a parent method.",
        max_marks=5.0,
        keywords=["method overloading", "method overriding", "parameters", "child class", "implementation"]
    ),
]

per_q_dict = {str(s["question_number"]): s["answer_text"] for s in segmented}
eval_req = EvaluationRequest(
    submission_id="sub_test_verified",
    exam_id="exam_java_final",
    roll_number="CS-01",
    student_name="Ramya",
    questions=questions,
    per_question_answers=per_q_dict,
    student_answers_text=page_res.original_text,
)

eval_res = evaluate_submission(eval_req)
print(f"Overall Evaluation: {eval_res.total_suggested_marks}/{eval_res.total_max_marks} ({eval_res.overall_percentage}%)")
for q in eval_res.questions:
    print(f"  Q{q.question_number}: {q.suggested_marks}/{q.max_marks} Marks (S-BERT: {q.semantic_similarity_percentage}%, Kw: {q.keyword_score})")
    assert q.suggested_marks > 0.0, f"Question {q.question_number} should have been awarded marks!"

print("\n>>> ALL OCR EXTRACTION, SEGMENTATION, AND EVALUATION TESTS PASSED! <<<")
