"""
backend/test_summarization.py
=============================
Comprehensive test suite for Student Answer Summarization Engine.
Tests:
1. Long detailed answer (Process vs Thread)
2. Short / incomplete answer
3. Contradictory / incorrect concept answer
4. Blank / empty answer
5. Illegible / [UNCLEAR] handwritten answer
"""

import sys
import json
import urllib.request

def test_api_endpoint():
    print("=" * 70)
    print("RUNNING STUDENT ANSWER SUMMARIZATION TEST SUITE")
    print("=" * 70)

    base_url = "http://localhost:8000/api/summarize"

    test_cases = [
        {
            "name": "Sample 1: Comprehensive Long Answer (Process vs Thread)",
            "payload": {
                "question_number": 1,
                "student_answer": (
                    "A process is an instance of a program in execution with its own separate address space, "
                    "memory, PCB, and system resources. A thread is a lightweight unit of execution within a "
                    "process that shares the same code section, data section, and OS resources with other threads. "
                    "Context switching between threads is faster and requires less overhead than process context switching."
                ),
                "question_text": "Explain the difference between a process and a thread.",
                "expected_answer": (
                    "A process is an executing program with isolated address space and PCB. "
                    "A thread is a lightweight unit of execution that shares address space and resources within the same process."
                ),
                "keywords": ["process", "thread", "address space", "PCB", "context switching", "lightweight"],
            },
        },
        {
            "name": "Sample 2: Short / Incomplete Answer",
            "payload": {
                "question_number": 2,
                "student_answer": "process and thread",
                "question_text": "What is the primary role of a Process Control Block (PCB)?",
                "expected_answer": "The PCB stores process state, program counter, CPU registers, scheduling info, and memory management information.",
                "keywords": ["PCB", "process state", "registers", "program counter"],
            },
        },
        {
            "name": "Sample 3: Answer with Identifiable Misconception / Contradiction",
            "payload": {
                "question_number": 3,
                "student_answer": (
                    "Threads do not share memory and each thread has its own isolated address space. "
                    "Also, a process is a lightweight execution unit compared to a thread."
                ),
                "question_text": "Describe thread memory architecture and how it relates to parent process memory.",
                "expected_answer": "Threads share code, data, and address space of their parent process, while each thread maintains its own stack and registers.",
                "keywords": ["threads", "shared memory", "address space", "stack"],
            },
        },
        {
            "name": "Sample 4: Blank / Omitted Answer",
            "payload": {
                "question_number": 4,
                "student_answer": "",
                "question_text": "Define virtual memory and explain demand paging.",
                "expected_answer": "Virtual memory separates user logical memory from physical memory using demand paging and page tables.",
                "keywords": ["virtual memory", "demand paging", "page table"],
            },
        },
        {
            "name": "Sample 5: Mostly Illegible / [UNCLEAR] Handwritten Answer",
            "payload": {
                "question_number": 5,
                "student_answer": "[UNCLEAR] [UNCLEAR] [UNCLEAR] memory [UNCLEAR]",
                "question_text": "Explain deadlock conditions.",
                "expected_answer": "The four Coffman conditions: mutual exclusion, hold and wait, no preemption, and circular wait.",
                "keywords": ["deadlock", "mutual exclusion", "circular wait"],
            },
        },
    ]

    for tc in test_cases:
        print(f"\n--- {tc['name']} ---")
        req_data = json.dumps(tc["payload"]).encode("utf-8")
        req = urllib.request.Request(
            f"{base_url}/answer",
            data=req_data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                res_json = json.loads(resp.read().decode("utf-8"))
                print(f"Status Code: {resp.status}")
                print(f"Summary Status: {res_json.get('summary_status')}")
                print(f"Summary Text  : {res_json.get('summary')}")
                print(f"Main Concepts : {res_json.get('main_concepts')}")
                print(f"Keywords      : {res_json.get('keywords')}")
                print(f"Correct Concepts: {res_json.get('correct_concepts')}")
                print(f"Missing Concepts: {res_json.get('missing_concepts')}")
                print(f"Incorrect Concepts: {res_json.get('incorrect_concepts')}")
                print(f"Original Text Preserved: {res_json.get('original_student_answer') == tc['payload']['student_answer']}")
        except Exception as e:
            print(f"ERROR: {e}")

    print("\n--- Testing Batch Endpoint ---")
    batch_payload = {"answers": [tc["payload"] for tc in test_cases[:3]]}
    req_batch = json.dumps(batch_payload).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/batch",
        data=req_batch,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            res_json = json.loads(resp.read().decode("utf-8"))
            print(f"Batch Status Code: {resp.status}")
            print(f"Batch Success    : {res_json.get('success')}")
            print(f"Batch Message    : {res_json.get('message')}")
            print(f"Summaries Count  : {len(res_json.get('summaries', []))}")
    except Exception as e:
        print(f"BATCH ERROR: {e}")

    print("\n" + "=" * 70)
    print("ALL SUMMARIZATION TESTS COMPLETED")
    print("=" * 70)

if __name__ == "__main__":
    test_api_endpoint()
