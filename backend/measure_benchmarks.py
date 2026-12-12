"""
backend/measure_benchmarks.py
=============================
Empirical latency, accuracy, and metric measurement script for SmartEval research paper.
Executes repeated runs to gather rigorous statistical distributions without hardcoded values.
"""

import os
import sys
import time
import json
import statistics
import numpy as np

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from smarteval.ocr.preprocessing import generate_all_preprocessing_variants, safe_read_image
from smarteval.evaluation.similarity import compute_semantic_similarity
from smarteval.evaluation.engine import evaluate_submission
from smarteval.schemas.ocr_schemas import EvaluationRequest, QuestionModelAnswer

print("=" * 80)
print("MEASURING RIGOROUS PERFORMANCE METRICS ACROSS SYSTEM SUBSYSTEMS")
print("=" * 80)

results = {}

# 1. Preprocessing Pipeline Timing (Repeated runs across real answer images)
test_images = [
    r"_test_pdf_extract\page_1.png",
    r"backend\uploads\pages\job_f855d239aadb\page_1.png",
    r"backend\uploads\pages\job_740e8c67fbea\page_1.png",
    r"backend\uploads\pages\job_c77cc6ab2394\page_1.png",
]

prep_times = []
for p in test_images:
    if os.path.exists(p):
        img = safe_read_image(p)
        if img is not None:
            # 3 runs per image
            for _ in range(3):
                t0 = time.perf_counter()
                _ = generate_all_preprocessing_variants(img)
                prep_times.append(time.perf_counter() - t0)

if prep_times:
    mean_prep = statistics.mean(prep_times)
    std_prep = statistics.stdev(prep_times) if len(prep_times) > 1 else 0.0
    median_prep = statistics.median(prep_times)
    results["preprocessing_latency"] = {
        "runs": len(prep_times),
        "mean_seconds": round(mean_prep, 4),
        "median_seconds": round(median_prep, 4),
        "std_seconds": round(std_prep, 4),
        "min_seconds": round(min(prep_times), 4),
        "max_seconds": round(max(prep_times), 4),
    }
    print(f"1. Preprocessing Latency (N={len(prep_times)}): Mean={mean_prep:.4f}s, Median={median_prep:.4f}s, Std={std_prep:.4f}s")

# 2. Semantic Similarity Score Distribution & Latency
sem_test_pairs = [
    # Category 1: Exact matches
    ("A process is an active executing program with its own isolated memory address space, PCB, stack, and heap. A thread is a lightweight unit of execution within a process that shares the code, data, and address space while having its own registers and stack.",
     "A process is an active executing program with its own isolated memory address space, PCB, stack, and heap. A thread is a lightweight unit of execution within a process that shares the code, data, and address space while having its own registers and stack.", "Exact"),
    # Category 2: Paraphrased answers
    ("An executing program instance is called a process, which holds independent virtual memory, its control block (PCB), and dedicated system resources. Threads operate inside this process as lightweight schedulable entities that share memory and code sections but maintain private stacks.",
     "A process is an active executing program with its own isolated memory address space, PCB, stack, and heap. A thread is a lightweight unit of execution within a process that shares the code, data, and address space while having its own registers and stack.", "Paraphrased"),
    ("Java is a high-level, object-oriented language. Its features include Simple, Object-Oriented (classes and objects), Platform Independent (runs on any OS via bytecode), Secure (security features), and Robust (error and exception handling).",
     "Java is a high-level object-oriented programming language. Its features are: Simple, Object-oriented, Platform Independent, Secure, and Robust.", "Paraphrased"),
    ("Inheritance is the mechanism in which one class acquires the properties and methods of another class. Types include Single inheritance, Multilevel inheritance, and Hierarchical inheritance. Example: class Dog extends Animal.",
     "Inheritance is the process of acquiring the properties and methods of one class into another class. Example: Single Inheritance, Multilevel Inheritance, Hierarchical Inheritance.", "Paraphrased"),
    # Category 3: Partially correct answers
    ("A process is a program in execution that has its own address space, memory, and PCB managed by the operating system.",
     "A process is an active executing program with its own isolated memory address space, PCB, stack, and heap. A thread is a lightweight unit of execution within a process that shares the code, data, and address space while having its own registers and stack.", "Partial"),
    ("JDK is used to develop Java programs. JRE provides runtime environment.",
     "JDK is used to develop and compile Java programs. JRE provides libraries and runtime to execute programs. JVM executes bytecode.", "Partial"),
    # Category 4: Off-topic / Irrelevant answers
    ("Database transactions must satisfy ACID properties: Atomicity, Consistency, Isolation, and Durability. Relational tables use primary keys and foreign keys for indexing and normalization.",
     "A process is an active executing program with its own isolated memory address space, PCB, stack, and heap. A thread is a lightweight unit of execution within a process that shares the code, data, and address space while having its own registers and stack.", "Irrelevant"),
    ("QuickSort is a divide and conquer sorting algorithm that partitions arrays around a pivot element with average time complexity O(n log n).",
     "Inheritance is the mechanism in which one class acquires the properties and methods of another class.", "Irrelevant"),
    # Category 5: Empty / Blank answers
    ("", "A process is an active executing program with its own isolated memory address space, PCB, stack, and heap.", "Empty"),
]

sem_scores = []
sem_times_ms = []
category_scores = {}

for s_ans, e_ans, cat in sem_test_pairs:
    t0 = time.perf_counter()
    res = compute_semantic_similarity(s_ans, e_ans, 1, "Question")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    sem_times_ms.append(elapsed_ms)
    sem_scores.append(res.cosine_similarity)
    category_scores.setdefault(cat, []).append(res.cosine_similarity)

results["semantic_similarity"] = {
    "sample_count": len(sem_scores),
    "mean_similarity": round(statistics.mean(sem_scores), 4),
    "median_similarity": round(statistics.median(sem_scores), 4),
    "std_similarity": round(statistics.stdev(sem_scores), 4),
    "min_similarity": round(min(sem_scores), 4),
    "max_similarity": round(max(sem_scores), 4),
    "mean_inference_time_ms": round(statistics.mean(sem_times_ms), 2),
    "category_distributions": {
        k: {
            "count": len(v),
            "mean": round(statistics.mean(v), 4),
            "min": round(min(v), 4),
            "max": round(max(v), 4)
        } for k, v in category_scores.items()
    }
}
print(f"2. Semantic Similarity Latency: Mean={statistics.mean(sem_times_ms):.2f}ms per pair")
print(f"   Distribution across {len(sem_scores)} pairs: Mean={statistics.mean(sem_scores):.4f}, Std={statistics.stdev(sem_scores):.4f}, Min={min(sem_scores):.4f}, Max={max(sem_scores):.4f}")

# 3. Complete Evaluation Pipeline Latency (Post-OCR: Embedding + Rubrics + Scoring)
eval_questions = [
    QuestionModelAnswer(
        question_number=1,
        question_text="Explain the features of Java.",
        model_answer="Java is a high-level, object-oriented language with simple, robust, secure, and platform independent features.",
        max_marks=5.0,
        keywords=["object-oriented", "platform independent", "simple", "secure", "robust"]
    ),
    QuestionModelAnswer(
        question_number=2,
        question_text="What is inheritance?",
        model_answer="Inheritance is the mechanism in which one class acquires properties of another class.",
        max_marks=5.0,
        keywords=["inheritance", "properties", "class"]
    ),
    QuestionModelAnswer(
        question_number=3,
        question_text="Explain JDK, JRE and JVM.",
        model_answer="JDK develops programs, JRE provides runtime libraries, and JVM executes bytecode.",
        max_marks=5.0,
        keywords=["jdk", "jre", "jvm", "bytecode"]
    ),
    QuestionModelAnswer(
        question_number=4,
        question_text="Explain method overloading.",
        model_answer="Method overloading is multiple methods with the same name and different parameters.",
        max_marks=5.0,
        keywords=["overloading", "parameters", "name"]
    ),
]

eval_req = EvaluationRequest(
    submission_id="sub_perf_test",
    exam_id="exam_perf",
    student_name="Benchmark Student",
    roll_number="ST-999",
    questions=eval_questions,
    per_question_answers={
        "1": "Java is a high-level, object-oriented language. It is simple, secure, robust, and platform independent.",
        "2": "Inheritance is acquiring properties from parent class to child class.",
        "3": "JDK is for development, JRE is runtime, JVM runs bytecode.",
        "4": "Method overloading has same method name with different parameters."
    },
    student_answers_text="Sample answer text",
)

eval_times_ms = []
for _ in range(5):
    t0 = time.perf_counter()
    _ = evaluate_submission(eval_req)
    eval_times_ms.append((time.perf_counter() - t0) * 1000.0)

results["evaluation_pipeline_latency"] = {
    "runs": len(eval_times_ms),
    "questions_evaluated_per_run": len(eval_questions),
    "mean_ms": round(statistics.mean(eval_times_ms), 2),
    "median_ms": round(statistics.median(eval_times_ms), 2),
    "std_ms": round(statistics.stdev(eval_times_ms), 2),
    "min_ms": round(min(eval_times_ms), 2),
    "max_ms": round(max(eval_times_ms), 2),
}
print(f"3. Full Evaluation Pipeline Latency (4 Questions, 5 runs): Mean={statistics.mean(eval_times_ms):.2f}ms, Median={statistics.median(eval_times_ms):.2f}ms")

# Save results for use by compute_paper_metrics.py
out_path = os.path.join(BASE_DIR, "empirical_subsystem_timings.json")
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2)

print(f"\nEmpirical timings successfully saved to: {out_path}")
