"""
backend/test_semantic_similarity.py
===================================
Automated Test Suite for Semantic Similarity Engine.
Tests the 5 required conditions:
1. Exact matching answer.
2. Paraphrased answer with the same meaning.
3. Partially correct answer.
4. Irrelevant answer.
5. Empty answer.
"""

import sys
import json
import urllib.request

EXPECTED_REFERENCE = (
    "A process is an active executing program with its own isolated memory address space, PCB, "
    "stack, and heap. A thread is a lightweight unit of execution within a process that shares "
    "the code, data, and address space while having its own registers and stack."
)

TEST_CASES = [
    {
        "name": "Test 1: Exact Matching Answer",
        "description": "Student writes the exact same conceptual text as the expected answer.",
        "student_answer": (
            "A process is an active executing program with its own isolated memory address space, PCB, "
            "stack, and heap. A thread is a lightweight unit of execution within a process that shares "
            "the code, data, and address space while having its own registers and stack."
        ),
        "expected_answer": EXPECTED_REFERENCE,
        "question_number": 1,
        "question_text": "Explain the difference between a process and a thread.",
    },
    {
        "name": "Test 2: Paraphrased Answer with Same Meaning",
        "description": "Different sentence structure, vocabulary, and phrasing expressing the identical meaning.",
        "student_answer": (
            "An executing program instance is called a process, which holds independent virtual memory, "
            "its control block (PCB), and dedicated system resources. Threads operate inside this process "
            "as lightweight schedulable entities that share memory and code sections but maintain private stacks."
        ),
        "expected_answer": EXPECTED_REFERENCE,
        "question_number": 2,
        "question_text": "Explain the difference between a process and a thread.",
    },
    {
        "name": "Test 3: Partially Correct Answer",
        "description": "Student correctly defines process but completely omits thread concepts.",
        "student_answer": (
            "A process is a program in execution that has its own address space, memory, and PCB managed by the operating system."
        ),
        "expected_answer": EXPECTED_REFERENCE,
        "question_number": 3,
        "question_text": "Explain the difference between a process and a thread.",
    },
    {
        "name": "Test 4: Irrelevant Answer",
        "description": "Completely off-topic text discussing database transactions (ACID properties).",
        "student_answer": (
            "Database transactions must satisfy ACID properties: Atomicity, Consistency, Isolation, and Durability. "
            "Relational tables use primary keys and foreign keys for indexing and normalization."
        ),
        "expected_answer": EXPECTED_REFERENCE,
        "question_number": 4,
        "question_text": "Explain the difference between a process and a thread.",
    },
    {
        "name": "Test 5: Empty Answer",
        "description": "Student left the answer blank or unattempted.",
        "student_answer": "",
        "expected_answer": EXPECTED_REFERENCE,
        "question_number": 5,
        "question_text": "Explain the difference between a process and a thread.",
    },
]


def run_tests():
    print("=" * 80)
    print("RUNNING SEMANTIC SIMILARITY TEST SUITE (Sentence-BERT all-MiniLM-L6-v2)")
    print("=" * 80)

    url = "http://localhost:8000/api/evaluation/similarity"
    results_summary = []

    for tc in TEST_CASES:
        print(f"\n--- {tc['name']} ---")
        print(f"Description: {tc['description']}")
        print(f"Student Answer : \"{tc['student_answer'][:100]}{'...' if len(tc['student_answer']) > 100 else ''}\"")

        payload = {
            "student_answer": tc["student_answer"],
            "expected_answer": tc["expected_answer"],
            "question_number": tc["question_number"],
            "question_text": tc["question_text"],
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                res = json.loads(resp.read().decode("utf-8"))
                cos_sim = res.get("cosine_similarity")
                pct = res.get("similarity_percentage")
                status = res.get("similarity_status")
                model = res.get("model_name")
                expl = res.get("explanation")

                print(f"Model Used        : {model}")
                print(f"Cosine Similarity : {cos_sim}")
                print(f"Similarity Score  : {pct}%")
                print(f"Evaluation Status : {status}")
                print(f"Explanation       : {expl}")

                results_summary.append({
                    "test": tc["name"],
                    "cosine_similarity": cos_sim,
                    "similarity_percentage": pct,
                    "status": status,
                    "model": model,
                })
        except Exception as exc:
            print(f"ERROR: {exc}")
            results_summary.append({
                "test": tc["name"],
                "error": str(exc),
            })

    print("\n" + "=" * 80)
    print("SUMMARY OF TEST RESULTS")
    print("=" * 80)
    print(f"{'Test Name':<45} | {'Cosine Sim':<12} | {'Percentage':<12} | {'Status':<15}")
    print("-" * 90)
    for r in results_summary:
        if "error" in r:
            print(f"{r['test']:<45} | ERROR: {r['error']}")
        else:
            print(f"{r['test']:<45} | {r['cosine_similarity']:<12} | {r['similarity_percentage']}%{'':<6} | {r['status']:<15}")
    print("=" * 80)


if __name__ == "__main__":
    run_tests()
