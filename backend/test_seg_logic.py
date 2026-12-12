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
    
    # Strip trailing marks annotation: e.g. "(5 Marks)", "[10 Marks]"
    clean_no_marks = re.sub(r"[\(\[]?\s*\d+(?:\.\d+)?\s*(?:marks?|marke|pts?|m)[\)\]\.\s]*$", "", clean, flags=re.IGNORECASE).strip()
    
    # Match:
    # 1. Q1, Question 1, Que 1, Ans 1, Answer 1
    # 2. 1., 1), 1-, (1)
    # 3. 1 Explain, 2 What is, 3 Describe (number followed by whitespace and words)
    m = re.match(
        r"^(?:(?:Q|Question|Que|Ques|Qn|Ans|Answer)\.?\s*[-:]?\s*(\d+|[IVXivx]+|[Il\|])|"
        r"(\d+|[IVXivx]+)[\.\-\)]|"
        r"\(([a-zA-Z]|\d+|[IVXivx]+)\)|"
        r"(\d{1,2})\s+)(.*)$",
        clean_no_marks,
        re.IGNORECASE,
    )
    if not m:
        # Check lone number
        if re.match(r"^(\d{1,2})\s*$", clean):
            return clean.strip(), ""
        return None, None
        
    raw_num = m.group(1) or m.group(2) or m.group(3) or m.group(4) or ""
    body = (m.group(5) or "").strip()
    
    q_num = raw_num.upper()
    if q_num in ['I', 'L', '|']: q_num = '1'
    
    has_q_word = bool(re.search(r"\b(what|explain|describe|define|differentiate|discuss|compare|state|list|why|how|write)\b|\?", clean, re.IGNORECASE))
    has_ans_word = bool(re.search(r"\b(ans|answer)\b", clean, re.IGNORECASE))
    had_marks = bool(re.search(r"\b\d+\s*(?:marks?|marke)\b", clean, re.IGNORECASE))
    
    # Internal point check: e.g. "2 Object - Oriented : Uses classes and objects"
    # If the body looks like "FeatureName : Definition", it's an internal bullet point, NOT a question!
    is_internal_bullet = bool(re.search(r"^[A-Za-z0-9\s\-\_]{2,20}\s*:\s*[A-Za-z]", body))
    
    if expected_questions:
        exp_strs = [str(x).upper() for x in expected_questions]
        if q_num in exp_strs:
            if current_q and str(current_q) == q_num:
                # Same question continuing
                return None, None
            if is_internal_bullet and not (has_q_word or has_ans_word or had_marks):
                return None, None
            return q_num, body
    else:
        # Without expected questions list
        if (has_q_word or has_ans_word or had_marks) and not is_internal_bullet:
            return q_num, body
        elif m.group(1): # Explicit Q1 / Ans 1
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
