import re

text = """
ava ro rammin
Time : Hour Max. Marks : 20
1 Explain the features of Java . (5 Marks)
ns : ava is a hi h - level object -oriented_programming langgage .
It$+atures are
imple Easy to_legrn .
2 Object - Oriente4AUse$_clgsses and objects
[UNCLEAR] Platform Independent : Runs on an OS.
4 Secure : Provides securit eatures .
5 Robust : Handles errors .
2 What is inheritance [UNCLEAR] Explain its types with an example . (5 Marks)
Inheritance is the recess of and
methods of one class into another class .
Exam le
O Sin le Inheritance class Animal [UNCLEAR] void eat()
[UNCLEAR] Multilevel Inheritance S stem. out. println ("Eating
[UNCLEAR] Hierarchical Inheritance Class DQ8 gxtend$ Anirnøl
3 Ex lain the difference between JDK , JRE and JVM . (5 Marks)
Java Develo ment Kit [UNCLEAR] used to develpp.nd.gnrrpgams .
JRE : Java Runtime Environment [UNCLEAR] rovides environment to run ro rarns .
JVM : Java Virtual Machine [UNCLEAR] executes b {ecode .
4 Ex lain method overloading and method overriding with
suitable examples . (5 Marks)
Ans : Method Overloadin ame method name di erent arameters .
Exam le
void shegæ(int a) f. JS yoid show Strinus)d
Method Overridin 8 : Child classyrovides its own implementation.
Exam le
class Animal void sound
class Do xtends Animal void sound
"""

def is_mark_indicator(line: str) -> bool:
    clean = line.strip()
    return bool(re.match(r"^[\(\[]?\s*\d+(?:\.\d+)?\s*(?:marks?|marke|pts?|m)[\)\]\.\s]*$", clean, re.IGNORECASE))

def detect_question_start(line: str, expected_questions=None, current_q=None):
    clean = line.strip()
    if is_mark_indicator(clean):
        return None, None
    
    clean_no_marks = re.sub(r"[\(\[]?\s*\d+(?:\.\d+)?\s*(?:marks?|marke|pts?|m)[\)\]\.\s]*$", "", clean, flags=re.IGNORECASE).strip()
    
    # 1. Explicit Question prefix: Q1, Question 1, Que 1, Ans 1, Answer 1
    m_explicit = re.match(r"^(?:(?:Q|Question|Que|Ques|Qn|Ans|Answer)\.?\s*[-:]?\s*(\d+|[IVXivx]+|[Il\|]))(?:[\.\:\-\)\s]+(.*))?$", clean_no_marks, re.IGNORECASE)
    if m_explicit:
        q_num = m_explicit.group(1).upper()
        if q_num in ['I', 'L', '|']: q_num = '1'
        body = m_explicit.group(2) or ""
        return q_num, body
        
    # 2. Numbered lines: 1., 1), (1), or "1 Explain..."
    m_num = re.match(r"^(?:(\d+|[IVXivx]+)[\.\-\)]|\((\d+|[IVXivx]+)\)|(\d{1,2})\s+)(.*)$", clean_no_marks, re.IGNORECASE)
    if m_num:
        raw_num = m_num.group(1) or m_num.group(2) or m_num.group(3) or ""
        body = (m_num.group(4) or "").strip()
        q_num = raw_num.upper()
        if q_num in ['I', 'L', '|']: q_num = '1'
        
        has_q_word = bool(re.search(r"\b(what|explain|ex\s*lain|describe|define|differentiate|discuss|compare|state|list|why|how|write)\b|\?", clean, re.IGNORECASE))
        has_ans_word = bool(re.search(r"\b(ans|answer)\b", clean, re.IGNORECASE))
        had_marks = bool(re.search(r"\b\d+\s*(?:marks?|marke)\b", clean, re.IGNORECASE))
        
        # When not preceded by Q/Ans, it MUST have a question word, ans word, or marks annotation
        if has_q_word or has_ans_word or had_marks:
            if expected_questions:
                exp_strs = [str(x).upper() for x in expected_questions]
                if q_num in exp_strs:
                    return q_num, body
            else:
                return q_num, body
                
    return None, None

lines = [l.strip() for l in text.splitlines() if l.strip()]
current_q = None
segmented = {}
for line in lines:
    q_num, body = detect_question_start(line, expected_questions=[1, 2, 3, 4], current_q=current_q)
    if q_num:
        current_q = q_num
        segmented[current_q] = [body] if body else []
        print(f"--> NEW QUESTION DETECTED: Q{q_num} | Line: {line[:50]}")
    elif current_q:
        segmented[current_q].append(line)

print("\n=== FINAL SEGMENTED ANSWERS ===")
for q, body_lines in segmented.items():
    print(f"\n--- QUESTION {q} ---")
    print("\n".join(body_lines))
