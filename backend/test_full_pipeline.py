import json
import urllib.request

def test_full_pipeline():
    print("Testing Full Evaluation Pipeline with Sentence-BERT...")
    url = "http://localhost:8000/api/evaluation/evaluate"
    payload = {
        "submission_id": "sub_test_01",
        "exam_id": "exam_os_01",
        "roll_number": "CS-101",
        "student_name": "Rohan Sharma",
        "questions": [
            {
                "question_number": 1,
                "question_text": "Explain the difference between a process and a thread.",
                "model_answer": "A process is an instance of a computer program in execution with separate address space and PCB. A thread is a lightweight execution unit sharing memory within the process.",
                "keywords": ["process", "thread", "address space", "PCB", "lightweight"],
                "max_marks": 10.0,
            },
            {
                "question_number": 2,
                "question_text": "What is demand paging in virtual memory?",
                "model_answer": "Demand paging brings pages of data into physical memory only when they are referenced by the CPU using page fault interrupts.",
                "keywords": ["demand paging", "page fault", "virtual memory", "mmu"],
                "max_marks": 5.0,
            }
        ],
        "student_answers_text": (
            "Q1: An executing program instance is a process, having isolated virtual address space and control blocks. Threads run inside it as lightweight schedulable entities sharing code and data.\n\n"
            "Q2: Demand paging loads memory pages into RAM only upon demand when a page fault occurs."
        ),
        "per_question_answers": {
            "1": "An executing program instance is a process, having isolated virtual address space and control blocks. Threads run inside it as lightweight schedulable entities sharing code and data.",
            "2": "Demand paging loads memory pages into RAM only upon demand when a page fault occurs."
        }
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        print("Evaluation ID:", data.get("evaluation_id"))
        print("Total Marks:", data.get("total_suggested_marks"), "/", data.get("total_max_marks"))
        print("Overall Percentage:", data.get("overall_percentage"), "%")
        for q in data.get("questions", []):
            print(f"Q{q['question_number']}:")
            print(f"  Semantic Score       : {q['semantic_score']}")
            print(f"  Semantic Sim %       : {q['semantic_similarity_percentage']}%")
            print(f"  Similarity Model     : {q['similarity_model']}")
            print(f"  Keyword Coverage     : {q['keyword_score']}")
            print(f"  Awarded Marks        : {q['suggested_marks']} / {q['max_marks']}")
            print(f"  Explanation          : {q['explanation']}")

if __name__ == "__main__":
    test_full_pipeline()
