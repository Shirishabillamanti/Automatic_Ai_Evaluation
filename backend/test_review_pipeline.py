import urllib.request
import json
import sys

print('=== SMART EVAL END-TO-END VALIDATION ===')

# 1. Health Check
resp = urllib.request.urlopen('http://localhost:8000/api/health')
assert resp.status == 200, f'Expected 200, got {resp.status}'
print('[PASS] Backend health endpoint: 200 OK')

# 2. Evaluation Endpoint
eval_payload = {
    'submission_id': 'sub_verification_01',
    'exam_id': 'exam_cs101',
    'roll_number': '2024CS042',
    'student_name': 'Rohan Verma',
    'questions': [
        {
            'question_number': 1,
            'question_text': 'Explain the difference between a process and a thread.',
            'model_answer': 'A process is an executing program with its own dedicated memory space, address space, and system resources. A thread is a lightweight unit of execution within a process that shares the parent process memory, code segment, and data, but maintains its own program counter and stack.',
            'keywords': ['process', 'thread', 'memory space', 'lightweight', 'program counter', 'stack'],
            'max_marks': 10.0,
            'rubric_points': []
        },
        {
            'question_number': 2,
            'question_text': 'What is deadlock in operating systems? State the four necessary conditions.',
            'model_answer': 'Deadlock is a condition where a set of processes are blocked because each process is holding a resource and waiting for another resource held by another process. The four Coffman conditions are mutual exclusion, hold and wait, no preemption, and circular wait.',
            'keywords': ['deadlock', 'mutual exclusion', 'hold and wait', 'no preemption', 'circular wait'],
            'max_marks': 10.0,
            'rubric_points': []
        }
    ],
    'student_answers_text': '''Q1: A process is an independent program execution with separate address and memory space. A thread is a lightweight sub-process inside a process that shares memory and resources but has its own stack and registers.

Q2: Deadlock occurs when processes wait indefinitely for resources held by each other. The conditions are mutual exclusion, hold and wait, no preemption, and circular wait condition.'''
}

req = urllib.request.Request(
    'http://localhost:8000/api/evaluation/evaluate',
    data=json.dumps(eval_payload).encode('utf-8'),
    headers={'Content-Type': 'application/json'}
)
eval_resp = urllib.request.urlopen(req)
assert eval_resp.status == 200
eval_data = json.loads(eval_resp.read().decode('utf-8'))
print('[PASS] Evaluation endpoint status: 200 OK')
print(f"       Total Suggested: {eval_data['total_suggested_marks']} / {eval_data['total_max_marks']} ({eval_data['overall_percentage']}%)")
for q in eval_data['questions']:
    print(f"       Q{q['question_number']}: Suggested {q['suggested_marks']}/{q['max_marks']} | Sem Sim: {q['semantic_similarity_percentage']}% | Feedback: {q['ai_feedback']}")
    assert q['semantic_similarity_percentage'] > 0
    assert len(q['ai_feedback']) > 0

# 3. Summarization Batch Endpoint
sum_payload = {
    'answers': [
        {
            'question_number': str(q['question_number']),
            'student_answer': q['student_answer'],
            'question_text': q['question_text'],
            'expected_answer': q['model_answer'],
            'keywords': q['matched_keywords']
        }
        for q in eval_data['questions']
    ]
}

sum_req = urllib.request.Request(
    'http://localhost:8000/api/summarize/batch',
    data=json.dumps(sum_payload).encode('utf-8'),
    headers={'Content-Type': 'application/json'}
)
sum_resp = urllib.request.urlopen(sum_req)
assert sum_resp.status == 200
sum_data = json.loads(sum_resp.read().decode('utf-8'))
print('[PASS] Summarization endpoint status: 200 OK')
for s in sum_data['summaries']:
    print(f"       Q{s['question_number']} Summary: {s['summary'][:70]}...")
    print(f"       Q{s['question_number']} Correct Concepts: {s['correct_concepts'][:3]}")
    print(f"       Q{s['question_number']} Missing Concepts: {s['missing_concepts'][:2]}")
    assert len(s['summary']) > 0

print('=== ALL CRITICAL PIPELINE CHECKS PASSED ===')
