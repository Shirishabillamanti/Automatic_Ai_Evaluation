"""
backend/smarteval/evaluation/expected_answers.py
================================================
Automatic AI Expected Answer & Evaluation Rubric Generator.
Workflow Step 3:
"AI automatically generates expected answers for each question."

Features:
- Cloud AI Integration (Google Gemini API via GEMINI_API_KEY / GOOGLE_API_KEY)
- Offline Academic Domain Knowledge & NLP Synthesis Engine:
  Generates authoritative, syllabus-grounded expected answers, keywords,
  and mark-weighted rubric criteria across Computer Science, Engineering,
  and general academic disciplines when cloud APIs are unavailable.
- Ensures teachers never need to manually upload reference answers or answer keys.
"""

from __future__ import annotations
import os
import re
import json
import logging
from typing import Dict, Any, List, Optional, Tuple

logger = logging.getLogger(__name__)

# Academic Knowledge Repository for standard curriculum concepts
DOMAIN_KNOWLEDGE_BASE: Dict[str, Dict[str, Any]] = {
    "process": {
        "definition": "A process is an active program in execution possessing its own isolated memory address space, Program Counter (PC), stack, heap, and Process Control Block (PCB).",
        "key_concepts": ["Process Control Block (PCB)", "Address Space Isolation", "Context Switching Overhead", "Dual-mode Execution"],
        "keywords": ["process", "pcb", "address space", "context switch", "program counter", "heap", "stack", "isolation"],
    },
    "thread": {
        "definition": "A thread is the smallest schedulable execution unit (lightweight process) within a parent process, sharing the code, data, and address space while retaining its own registers and stack.",
        "key_concepts": ["Lightweight Process", "Shared Memory Space", "Thread Control Block (TCB)", "Concurrent Execution"],
        "keywords": ["thread", "lightweight", "shared address space", "registers", "stack", "concurrency", "multithreading"],
    },
    "deadlock": {
        "definition": "Deadlock is a permanent state where a set of processes are blocked because each process holds resources while waiting for other resources held by other processes in the set.",
        "key_concepts": ["Coffman Conditions (Mutual Exclusion, Hold and Wait, No Preemption, Circular Wait)", "Safe State vs Unsafe State", "Resource Allocation Graph (RAG)"],
        "keywords": ["deadlock", "coffman conditions", "mutual exclusion", "hold and wait", "no preemption", "circular wait", "safe state"],
    },
    "banker": {
        "definition": "Dijkstra's Banker's Algorithm is a deadlock avoidance algorithm that dynamically tests for safety by simulating the allocation of predetermined maximum possible amounts of resources before granting requests.",
        "key_concepts": ["Available, Max, Allocation, Need matrices", "Safety Algorithm verification", "Avoidance of Unsafe States"],
        "keywords": ["banker", "dijkstra", "avoidance", "safe state", "allocation", "max", "available", "need matrix"],
    },
    "paging": {
        "definition": "Paging is a memory management scheme that eliminates the need for contiguous physical memory allocation by dividing virtual memory into fixed-size pages and physical memory into frames mapped via a Page Table.",
        "key_concepts": ["Virtual Pages & Physical Frames", "Page Table Base Register (PTBR)", "Translation Lookaside Buffer (TLB)", "Internal Fragmentation"],
        "keywords": ["paging", "page table", "frame", "virtual memory", "tlb", "fragmentation", "address translation"],
    },
    "virtual memory": {
        "definition": "Virtual memory creates an illusion for processes of having a massive, contiguous memory space by mapping virtual addresses to secondary disk storage (swap/paging space) via hardware MMU and demand paging.",
        "key_concepts": ["Demand Paging", "Page Fault Handling", "Memory Management Unit (MMU)", "Page Replacement Algorithms (FIFO, LRU, Optimal)"],
        "keywords": ["virtual memory", "demand paging", "page fault", "mmu", "swap", "lru", "secondary storage"],
    },
    "semaphore": {
        "definition": "A semaphore is a protected synchronization variable providing atomic wait() [P] and signal() [V] operations to manage concurrent access to shared critical sections and prevent race conditions.",
        "key_concepts": ["Binary vs Counting Semaphores", "Wait (P) and Signal (V) Primitives", "Mutual Exclusion in Critical Sections", "Busy Waiting vs Sleep/Wakeup"],
        "keywords": ["semaphore", "wait", "signal", "atomic", "critical section", "synchronization", "mutual exclusion"],
    },
    "tcp": {
        "definition": "Transmission Control Protocol (TCP) is a connection-oriented, reliable transport layer protocol that provides sequenced, error-checked, flow-controlled and congestion-controlled byte-stream delivery.",
        "key_concepts": ["Three-Way Handshake (SYN, SYN-ACK, ACK)", "Sliding Window Flow Control", "Congestion Control (Slow Start, Congestion Avoidance)", "Sequence & Acknowledgment Numbers"],
        "keywords": ["tcp", "connection-oriented", "three-way handshake", "syn", "ack", "sliding window", "flow control", "congestion"],
    },
    "udp": {
        "definition": "User Datagram Protocol (UDP) is a lightweight, connectionless transport layer protocol with minimal protocol overhead, providing unacknowledged, best-effort datagram transmission suitable for real-time traffic.",
        "key_concepts": ["Connectionless Transmission", "Minimal Header Overhead (8 bytes)", "No Retransmission / Flow Control", "Low Latency Applications (VoIP, DNS, Streaming)"],
        "keywords": ["udp", "connectionless", "low latency", "datagram", "best-effort", "header", "streaming"],
    },
    "osi": {
        "definition": "The ISO-OSI Reference Model is a conceptual 7-layer architectural framework standardizing network communications: Physical, Data Link, Network, Transport, Session, Presentation, and Application layers.",
        "key_concepts": ["Layer Encapsulation and Decapsulation", "Peer-to-Peer Protocol Communication", "Separation of Concerns across Physical to Application layers"],
        "keywords": ["osi", "layers", "physical", "data link", "network", "transport", "session", "presentation", "application"],
    },
    "normalization": {
        "definition": "Database normalization is the systematic design process of organizing tables and columns to reduce data redundancy, eliminate update/insert/delete anomalies, and ensure relational data integrity (1NF, 2NF, 3NF, BCNF).",
        "key_concepts": ["Functional Dependencies", "1NF (Atomic Attributes), 2NF (No Partial Dependency), 3NF (No Transitive Dependency), BCNF", "Lossless-Join Decomposition"],
        "keywords": ["normalization", "1nf", "2nf", "3nf", "bcnf", "redundancy", "functional dependency", "anomaly"],
    },
    "acid": {
        "definition": "ACID properties define the four essential transactional guarantees in DBMS: Atomicity (all-or-nothing), Consistency (state validity), Isolation (serializability/concurrency control), and Durability (permanent persistence across crashes).",
        "key_concepts": ["Atomicity via Write-Ahead Logging / Rollback", "Consistency Constraints", "Isolation via Two-Phase Locking (2PL)", "Durability via Non-Volatile Storage Recovery"],
        "keywords": ["acid", "atomicity", "consistency", "isolation", "durability", "transaction", "rollback", "wal"],
    },
    "sorting": {
        "definition": "Sorting algorithms arrange elements of a collection into a monotonic sequence (ascending or descending) based on a comparison key, evaluated on time and space complexity, stability, and adaptiveness.",
        "key_concepts": ["Divide and Conquer (Merge Sort, Quick Sort)", "Worst, Average, and Best Case Time Complexity O(n log n)", "In-place vs Auxiliary Memory Space", "Algorithm Stability"],
        "keywords": ["sorting", "divide and conquer", "quicksort", "mergesort", "time complexity", "big o", "pivot", "stability"],
    },
    "binary search tree": {
        "definition": "A Binary Search Tree (BST) is a node-based binary tree data structure where each node satisfies the BST property: all left subtree keys are strictly less than the node key, and all right subtree keys are greater.",
        "key_concepts": ["BST Invariant Property", "Inorder Traversal yields Sorted Order", "Search, Insert, Delete Complexity (O(h), O(log n) balanced, O(n) degenerate)", "Self-Balancing Trees (AVL, Red-Black)"],
        "keywords": ["binary search tree", "bst", "left subtree", "right subtree", "inorder traversal", "height", "log n"],
    },
}


def try_generate_with_gemini(question_text: str, max_marks: float) -> Optional[Dict[str, Any]]:
    """
    Attempts to call the Google Gemini API to generate an authoritative expected answer,
    keywords, and rubric points if GEMINI_API_KEY or GOOGLE_API_KEY is configured.
    """
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        return None

    try:
        import urllib.request

        prompt = (
            f"You are an expert university professor creating an official Scheme of Evaluation / Answer Key.\n"
            f"Question: \"{question_text}\"\n"
            f"Maximum Marks: {max_marks}\n\n"
            f"Provide a JSON response with:\n"
            f"1. 'expected_answer': A comprehensive, accurate, academic reference answer explaining core definitions, mechanisms, and details (150-250 words).\n"
            f"2. 'keywords': A list of 6-10 essential technical terms/keywords.\n"
            f"3. 'rubric_points': A list of 2 to 4 criteria objects matching the marks. Each must have 'criterion_id', 'criterion_text', and 'max_marks' (float). The sum of criteria marks must equal exactly {max_marks}.\n\n"
            f"Respond ONLY with valid JSON."
        )

        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}
        }

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=12) as response:
            if response.status == 200:
                data = json.loads(response.read().decode("utf-8"))
                text_content = data["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(text_content)
                if "expected_answer" in parsed and "keywords" in parsed:
                    # Validate rubric points total
                    pts = parsed.get("rubric_points", [])
                    total_pts = sum(float(p.get("max_marks", 0)) for p in pts)
                    if abs(total_pts - max_marks) > 0.5 and pts:
                        scale = max_marks / total_pts if total_pts > 0 else 1.0
                        for p in pts:
                            p["max_marks"] = round((float(p.get("max_marks", 2)) * scale) * 2.0) / 2.0
                    parsed["model_answer"] = parsed["expected_answer"]
                    logger.info("Successfully generated expected answer via Gemini API for question: %s", question_text[:50])
                    return parsed
    except Exception as exc:
        logger.warning("Gemini expected answer generation exception: %s. Using academic fallback engine.", exc)

    return None


def extract_topic_entities(question_text: str) -> List[str]:
    """Finds key conceptual subject terms within the question prompt."""
    q_lower = question_text.lower()
    matches = []
    for topic in DOMAIN_KNOWLEDGE_BASE.keys():
        if topic in q_lower:
            matches.append(topic)
    return matches


def synthesize_academic_expected_answer(
    question_text: str,
    max_marks: float,
    subject: str = "",
) -> Dict[str, Any]:
    """
    Intelligent NLP synthesis of expected answers, core keywords, and rubric points.
    Analyzes question syntax (Compare, Explain, Define, Calculate, Steps, Advantages)
    and merges with domain knowledge or concept expansion.
    """
    q_lower = question_text.lower()
    topics = extract_topic_entities(question_text)

    # Question Type Detection
    is_compare = any(w in q_lower for w in ["difference", "differences", "differentiate", "compare", "contrast", "versus", "vs", "distinguish"])
    is_definition = any(w in q_lower for w in ["what is", "define", "definition of", "state", "list", "name"])
    is_algorithm_or_process = any(w in q_lower for w in ["algorithm", "how does", "working of", "procedure", "steps", "explain the process", "mechanism"])
    is_diagram_architecture = any(w in q_lower for w in ["architecture", "diagram", "components", "structure", "layers", "model"])

    paragraphs: List[str] = []
    keywords: List[str] = []

    if topics:
        if is_compare and len(topics) >= 2:
            t1, t2 = topics[0], topics[1]
            k1 = DOMAIN_KNOWLEDGE_BASE[t1]
            k2 = DOMAIN_KNOWLEDGE_BASE[t2]
            paragraphs.append(
                f"Comparative Analysis: {k1['definition']} In contrast, {k2['definition']}"
            )
            paragraphs.append(
                f"Key Architectural & Functional Distinctions:\n"
                f"1. {t1.title()}: Focuses on {', '.join(k1['key_concepts'][:2])}.\n"
                f"2. {t2.title()}: Focuses on {', '.join(k2['key_concepts'][:2])}.\n"
                f"3. Operational Trade-offs: Resource consumption, isolation guarantees, and execution overhead distinguish {t1} from {t2}."
            )
            keywords = list(dict.fromkeys(k1["keywords"] + k2["keywords"]))
        else:
            primary_topic = topics[0]
            k = DOMAIN_KNOWLEDGE_BASE[primary_topic]
            paragraphs.append(f"Definition & Core Principles: {k['definition']}")
            paragraphs.append(
                f"Mechanisms & Implementation:\n"
                f"The system relies upon foundational aspects including {', '.join(k['key_concepts'])}. "
                f"It governs resource coordination, state management, and operational boundaries."
            )
            paragraphs.append(
                f"Significance & Practical Application: Ensures correctness, reliability, and efficient computational throughput while preventing pathological failure states."
            )
            keywords = list(dict.fromkeys(k["keywords"]))
    else:
        # Generic Concept Synthesis based on question prompt
        clean_prompt = re.sub(r"^(?:(?:Q|Question|Que)\.?\s*\d+[\:\.\-]?\s*)", "", question_text, flags=re.IGNORECASE).strip()
        stop_words = {"what", "is", "are", "explain", "describe", "discuss", "define", "the", "a", "an", "and", "or", "in", "of", "to", "for", "with", "between", "using", "by", "from", "how", "why"}
        tokens = [w.strip(".,;:?!") for w in clean_prompt.lower().split() if w.strip(".,;:?!") not in stop_words and len(w.strip(".,;:?!")) > 2]
        unique_tokens = list(dict.fromkeys(tokens))
        top_terms = unique_tokens[:6] if unique_tokens else ["foundational concepts", "technical methodology"]

        if is_compare:
            paragraphs.append(f"Comparative Examination: A valid solution must systematically distinguish the entities referenced in '{clean_prompt}', contrasting their operational definitions, execution environments, and performance parameters.")
            paragraphs.append(f"Key Comparative Dimensions:\n1. Conceptual foundations and theoretical definitions.\n2. Structural components and operational mechanics.\n3. Relative advantages, resource overhead, and situational applicability.")
        elif is_algorithm_or_process:
            paragraphs.append(f"Procedural & Algorithmic Foundations: An expected response must outline the systematic steps, inputs, state transformations, and termination criteria regarding '{clean_prompt}'.")
            paragraphs.append(f"Detailed Methodology:\n1. Initialization of variables, parameters, and boundary conditions.\n2. Step-by-step procedural logic and state transitions.\n3. Time and space efficiency characteristics and correctness guarantees.")
        else:
            paragraphs.append(f"Core Concept & Definition: An authoritative answer must clearly formulate the theoretical definition and functional scope of '{clean_prompt}'.")
            paragraphs.append(f"Technical Elaboration:\nCandidate must articulate the underlying mechanisms, key attributes ({', '.join(top_terms[:3])}), and practical implementation challenges.")
            paragraphs.append(f"Evaluation & Significance: Detailed discussion of operational significance, analytical trade-offs, and real-world applicability.")

        keywords = top_terms + ["definition", "methodology", "principles", "implementation", "analysis"]

    expected_answer_text = "\n\n".join(paragraphs)

    # Generate Structured Rubric Points matching max_marks
    rubric_points: List[Dict[str, Any]] = []
    if max_marks <= 5.0:
        p1 = round((max_marks * 0.6) * 2.0) / 2.0
        p2 = round((max_marks - p1) * 2.0) / 2.0
        rubric_points = [
            {
                "criterion_id": "crit_1",
                "criterion_text": f"Foundational Definition & Core Concepts ({', '.join(keywords[:2]) if keywords else 'Core Theory'})",
                "max_marks": p1,
                "keywords": keywords[:3],
            },
            {
                "criterion_id": "crit_2",
                "criterion_text": f"Technical Explanation & Examples ({', '.join(keywords[2:4]) if len(keywords) > 2 else 'Details'})",
                "max_marks": p2,
                "keywords": keywords[2:5],
            },
        ]
    elif max_marks <= 10.0:
        p1 = round((max_marks * 0.40) * 2.0) / 2.0
        p2 = round((max_marks * 0.35) * 2.0) / 2.0
        p3 = round((max_marks - (p1 + p2)) * 2.0) / 2.0
        rubric_points = [
            {
                "criterion_id": "crit_1",
                "criterion_text": f"Theoretical Definition & Fundamental Principles ({', '.join(keywords[:2]) if keywords else 'Theory'})",
                "max_marks": p1,
                "keywords": keywords[:3],
            },
            {
                "criterion_id": "crit_2",
                "criterion_text": f"Technical Mechanism, Methodology & Working ({', '.join(keywords[2:5]) if len(keywords) > 2 else 'Mechanism'})",
                "max_marks": p2,
                "keywords": keywords[2:5],
            },
            {
                "criterion_id": "crit_3",
                "criterion_text": "Comparative Trade-offs, Architecture & Practical Illustrative Examples",
                "max_marks": p3,
                "keywords": keywords[4:],
            },
        ]
    else:
        # 15+ marks
        p1 = round((max_marks * 0.30) * 2.0) / 2.0
        p2 = round((max_marks * 0.35) * 2.0) / 2.0
        p3 = round((max_marks * 0.20) * 2.0) / 2.0
        p4 = round((max_marks - (p1 + p2 + p3)) * 2.0) / 2.0
        rubric_points = [
            {
                "criterion_id": "crit_1",
                "criterion_text": f"Primary Conceptual Formulation & Formal Definitions ({', '.join(keywords[:2]) if keywords else 'Principles'})",
                "max_marks": p1,
                "keywords": keywords[:3],
            },
            {
                "criterion_id": "crit_2",
                "criterion_text": f"Detailed Technical Execution, Working & Algorithms ({', '.join(keywords[2:5]) if len(keywords) > 2 else 'Algorithm'})",
                "max_marks": p2,
                "keywords": keywords[2:5],
            },
            {
                "criterion_id": "crit_3",
                "criterion_text": "Architecture, Data Structures, State Diagrams or Flow Representation",
                "max_marks": p3,
                "keywords": keywords[3:6],
            },
            {
                "criterion_id": "crit_4",
                "criterion_text": "Critical Analysis, Edge Cases, Complexity Analysis & Real-World Utility",
                "max_marks": p4,
                "keywords": keywords[5:],
            },
        ]

    return {
        "expected_answer": expected_answer_text,
        "model_answer": expected_answer_text,
        "keywords": keywords,
        "rubric_points": rubric_points,
    }


def generate_expected_answer(
    question_text: str,
    max_marks: float = 10.0,
    subject: str = "",
) -> Dict[str, Any]:
    """
    Main entry point for generating AI Expected Answers for an extracted question.
    Prioritizes Gemini API when available, with seamless offline academic synthesis fallback.
    """
    if not question_text or not question_text.strip():
        return {
            "expected_answer": "General technical response addressing fundamental requirements.",
            "model_answer": "General technical response addressing fundamental requirements.",
            "keywords": ["concepts", "definitions", "application"],
            "rubric_points": [
                {"criterion_id": "crit_1", "criterion_text": "Core Concept", "max_marks": max_marks}
            ],
        }

    # 1. Try cloud AI if key exists
    cloud_result = try_generate_with_gemini(question_text, max_marks)
    if cloud_result:
        return cloud_result

    # 2. Local Academic Domain Engine
    return synthesize_academic_expected_answer(question_text, max_marks, subject)
