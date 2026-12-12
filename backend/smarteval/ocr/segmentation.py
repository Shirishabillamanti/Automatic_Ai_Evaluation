"""
backend/smarteval/ocr/segmentation.py
=====================================
Multi-Page Handwritten Answer Segmentation & Question Recognition Engine.
Adheres strictly to Section 5, 6, and 10 requirements:
- Recognizes question headers: 1., 1(a), 1(b), Q1, Q.1, Que 1, 2., 2(a), Q2, etc.
- Normalizes handwriting OCR misreadings of digits (e.g. 'QI', 'Ql', 'Q|' -> 'Q1').
- Groups text across multi-page boundaries into question-wise answers with [page_numbers].
- Flags ambiguous or uncertain question numbers for review.
- Never rewrites, summarizes, translates, or "corrects" student words into better English.
- Replaces truly unreadable words with [UNCLEAR].
- Accurately tracks per-answer confidence without fabricating scores.
"""

from __future__ import annotations
import re
import logging
from typing import List, Dict, Any, Optional, Tuple

logger = logging.getLogger(__name__)

# Primary question patterns at line start
QUESTION_HEADER_PATTERNS = [
    re.compile(
        r"^(?:(?:Q|Question|Que|Ques|Qn|Ans|Answer)\.?\s*[-:]?\s*(\d+|[IVXivx]+|[Il\|])|"
        r"(?:^|\s)(\d+|[IVXivx]+)(?:[\.\-\)]|(?=[\s\(\[])))"
        r"(?:\s*[\(\[]\s*([a-zA-Z0-9])\s*[\)\]]|\s+([a-zA-Z])[\.\)\-])?[\:\.\-\s]*(.*)",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(?:\((\d+|[IVXivx]+)\)|\[(\d+|[IVXivx]+)\])\s*(?:\(?([a-zA-Z])[\.\)])?[\:\.\-\s]*(.*)",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(?:(?:Q|Question|Que|Ans|Answer)\.?\s*[-:]?\s*)?\(\s*([a-zA-Z])\s*\)[\:\.\-\s]+(.*)",
        re.IGNORECASE,
    ),
]

# Continuation markers (e.g., "(cont.)", "continued from page 1", "ans 1 cont")
CONTINUATION_PATTERN = re.compile(
    r"^(?:\(?cont(?:inued|\.?)?\)?|ans(?:wer)?\s*\d*\s*cont(?:inued|\.?)?)",
    re.IGNORECASE,
)

ROMAN_NUMERAL_MAP = {
    "i": "1",
    "ii": "2",
    "iii": "3",
    "iv": "4",
    "v": "5",
    "vi": "6",
    "vii": "7",
    "viii": "8",
    "ix": "9",
    "x": "10",
    "l": "1",
    "|": "1",
}


class HandwrittenAnswerSegmenter:
    """
    Segments handwritten multi-page OCR extractions into question-wise student answers.
    """

    def segment_document(
        self,
        page_results: List[Any],
        expected_questions: Optional[List[Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Takes an ordered list of ProviderPageResult or PageOCRResult (pages 1..N)
        and segments the text into structured answers matching Section 10.
        Optional expected_questions ensures exact alignment with exam rubric questions.
        """
        segmented_answers: List[Dict[str, Any]] = []
        current_answer: Optional[Dict[str, Any]] = None

        for page in page_results:
            p_num = getattr(page, "page_number", 1)
            raw_text = (
                getattr(page, "extracted_text", None)
                or getattr(page, "original_text", "")
                or ""
            )
            lines = [l.strip() for l in raw_text.splitlines() if l.strip()]

            if not lines:
                continue

            for line_idx, line in enumerate(lines):
                cur_q_num = current_answer.get("question_number") if current_answer else None
                q_num, sub_q, body, is_certain = self._detect_question_header(
                    line,
                    expected_questions=expected_questions,
                    current_q=cur_q_num,
                )

                if q_num is not None:
                    # New question detected!
                    formatted_q_label = f"{q_num}"
                    if sub_q:
                        formatted_q_label = f"{q_num}({sub_q.lower()})"

                    if current_answer:
                        self._finalize_answer(current_answer)
                        segmented_answers.append(current_answer)

                    current_answer = {
                        "question_number": formatted_q_label,
                        "answer_text": body if body else "",
                        "page_numbers": [p_num],
                        "confidence": None,
                        "requires_review": not is_certain,
                        "words": [],
                        "unclear_count": 0,
                    }
                else:
                    # Check if line indicates continuation of previous question
                    if CONTINUATION_PATTERN.search(line):
                        clean_cont = CONTINUATION_PATTERN.sub("", line).strip()
                        if current_answer:
                            if p_num not in current_answer["page_numbers"]:
                                current_answer["page_numbers"].append(p_num)
                            if clean_cont:
                                current_answer["answer_text"] = (
                                    current_answer["answer_text"] + "\n" + clean_cont
                                ).strip()
                        continue

                    # If no question has started yet and expected_questions are provided, check if line matches first expected question
                    if current_answer is None:
                        first_q = str(expected_questions[0]) if expected_questions else "1"
                        current_answer = {
                            "question_number": first_q,
                            "answer_text": line,
                            "page_numbers": [p_num],
                            "confidence": None,
                            "requires_review": False,
                            "words": [],
                            "unclear_count": 0,
                        }
                    else:
                        # Append to current question answer
                        if p_num not in current_answer["page_numbers"]:
                            current_answer["page_numbers"].append(p_num)

                        if current_answer["answer_text"]:
                            current_answer["answer_text"] += "\n" + line
                        else:
                            current_answer["answer_text"] = line

        if current_answer:
            self._finalize_answer(current_answer)
            segmented_answers.append(current_answer)

        # Fallback if no questions detected
        if not segmented_answers:
            all_text = "\n\n".join(
                (getattr(p, "extracted_text", None) or getattr(p, "original_text", ""))
                for p in page_results
                if (getattr(p, "extracted_text", None) or getattr(p, "original_text", ""))
            ).strip()
            if all_text:
                all_pages = [getattr(p, "page_number", 1) for p in page_results]
                segmented_answers.append({
                    "question_number": "1",
                    "answer_text": all_text,
                    "page_numbers": all_pages,
                    "confidence": None,
                    "requires_review": True,
                    "unclear_count": all_text.count("[UNCLEAR]"),
                    "word_count": len(all_text.split()),
                })

        # Calculate confidences and review requirements
        for ans in segmented_answers:
            text = ans["answer_text"]
            unclear_count = text.count("[UNCLEAR]")
            ans["unclear_count"] = unclear_count
            ans["word_count"] = len(text.split())

            # Find matching page confidences
            matched_pages = [p for p in page_results if getattr(p, "page_number", 1) in ans["page_numbers"]]
            confs = []
            for p in matched_pages:
                c = getattr(p, "confidence", None)
                if c is None:
                    c = getattr(p, "average_confidence", None)
                if c is not None and c > 0:
                    confs.append(c)

            if confs:
                ans["confidence"] = round(sum(confs) / len(confs), 1)
            else:
                ans["confidence"] = None

            if unclear_count > 0 or (ans["confidence"] is not None and ans["confidence"] < 65.0):
                ans["requires_review"] = True

        return segmented_answers

    def segment_text(
        self,
        text: str,
        expected_questions: Optional[List[Any]] = None,
    ) -> Dict[str, str]:
        """
        Segments plain text into a dictionary mapping question number strings ('1', '2', etc.)
        to their corresponding extracted answer texts.
        """
        if not text or not text.strip():
            return {}

        class DummyPage:
            def __init__(self, t):
                self.extracted_text = t
                self.page_number = 1

        results = self.segment_document([DummyPage(text)], expected_questions=expected_questions)
        output = {}
        for item in results:
            q_key = str(item.get("question_number", "")).strip()
            m = re.match(r"^(\d+)", q_key)
            if m:
                main_num = m.group(1)
                existing = output.get(main_num, "")
                new_text = item.get("answer_text", "").strip()
                output[main_num] = f"{existing}\n\n{new_text}".strip() if existing else new_text
            output[q_key] = item.get("answer_text", "").strip()

        return output

    def _detect_question_header(
        self,
        line: str,
        expected_questions: Optional[List[Any]] = None,
        current_q: Optional[str] = None,
    ) -> Tuple[Optional[str], Optional[str], str, bool]:
        """
        Parses a single line to see if it marks a question heading.
        Returns: (question_num_str, subquestion_letter_str, remainder_body, is_certain)
        """
        clean = line.strip()

        # 0. Skip standalone marks lines e.g. "(5 Marks)", "5 Marks", "[10 Marks]", "Max. Marks : 20"
        if re.match(r"^[\(\[]?\s*\d+(?:\.\d+)?\s*(?:marks?|marke|pts?|m)[\)\]\.\s]*$", clean, re.IGNORECASE):
            return None, None, clean, False
        if re.match(r"^(?:max(?:imum)?\s+marks|total\s+marks|time\s*:)", clean, re.IGNORECASE):
            return None, None, clean, False

        # Strip trailing marks annotation e.g. "(5 Marks)"
        clean_no_marks = re.sub(
            r"[\(\[]?\s*\d+(?:\.\d+)?\s*(?:marks?|marke|pts?|m)[\)\]\.\s]*$",
            "",
            clean,
            flags=re.IGNORECASE,
        ).strip()

        # 1. Explicit question prefixes: Q1, Question 1, Que 1, Ans 1, Answer 1
        m_explicit = re.match(
            r"^(?:(?:Q|Question|Que|Ques|Qn|Ans|Answer)\.?\s*[-:]?\s*(\d+|[IVXivx]+|[Il\|]))(?:[\.\:\-\)\s]+(.*))?$",
            clean_no_marks,
            re.IGNORECASE,
        )
        if m_explicit:
            raw_q = m_explicit.group(1)
            body = (m_explicit.group(2) or "").strip()
            q_num = self._normalize_question_number(raw_q)
            return q_num, None, body, True

        # 2. Numbered headers: 1., 1), 1-, (1), or "1 Explain..."
        m_num = re.match(
            r"^(?:(\d+|[IVXivx]+)[\.\-\)]|\(([a-zA-Z]|\d+|[IVXivx]+)\)|(\d{1,2})\s+)(.*)$",
            clean_no_marks,
            re.IGNORECASE,
        )
        if m_num:
            raw_num = m_num.group(1) or m_num.group(2) or m_num.group(3) or ""
            body = (m_num.group(4) or "").strip()
            q_num = self._normalize_question_number(raw_num)

            # Distinguish questions from internal bullet points:
            has_q_word = bool(
                re.search(
                    r"\b(what|explain|ex\s*lain|describe|define|differentiate|discuss|compare|state|list|why|how|write)\b|\?",
                    clean,
                    re.IGNORECASE,
                )
            )
            has_ans_word = bool(re.search(r"\b(ans|answer)\b", clean, re.IGNORECASE))
            had_marks = bool(re.search(r"\b\d+\s*(?:marks?|marke)\b", clean, re.IGNORECASE))

            # For a plain numbered line (e.g. "1 ...", "2 ..."), require an actual question indicator:
            # (question words, question mark, explicit answer keyword, or marks annotation)
            if has_q_word or has_ans_word or had_marks:
                if expected_questions:
                    exp_strs = [str(x).upper() for x in expected_questions]
                    if q_num in exp_strs:
                        return q_num, None, body, True
                else:
                    return q_num, None, body, True

        # 3. Sub-question like (a) or (b)
        sub_m = re.match(r"^\(([a-zA-Z])\)[\:\.\-\s]*(.*)$", clean_no_marks)
        if sub_m:
            return None, sub_m.group(1), sub_m.group(2).strip(), False

        # 4. Lone number on its own line matching an expected question
        lone_match = re.match(r"^(\d{1,2})[\.\:\-\)]?\s*$", clean)
        if lone_match:
            cand = lone_match.group(1)
            if expected_questions:
                if cand in [str(x) for x in expected_questions]:
                    return cand, None, "", True
            else:
                return cand, None, "", True

        return None, None, clean, False

    def _normalize_question_number(self, raw_q: str) -> str:
        """Normalizes roman numerals or OCR letter substitutions to standard question numbers."""
        clean = raw_q.strip().lower()
        if clean in ROMAN_NUMERAL_MAP:
            return ROMAN_NUMERAL_MAP[clean]
        return clean.upper()

    def _finalize_answer(self, ans: Dict[str, Any]):
        """Clean up answer text whitespace while strictly preserving actual words."""
        ans["answer_text"] = ans["answer_text"].strip()
        ans["word_count"] = len(ans["answer_text"].split())


answer_segmenter = HandwrittenAnswerSegmenter()
