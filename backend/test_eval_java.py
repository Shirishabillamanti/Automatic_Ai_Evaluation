import os
import sys

backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from smarteval.schemas.ocr_schemas import EvaluationRequest, QuestionModelAnswer
from smarteval.evaluation.engine import evaluate_submission

questions = [
    QuestionModelAnswer(
        question_number=1,
        question_text="Explain the features of Java.",
        model_answer="Java is a high-level, object-oriented language. Its features include Simple, Object-Oriented (classes and objects), Platform Independent (runs on any OS via bytecode), Secure (security features), and Robust (error and exception handling).",
        max_marks=5.0,
        keywords=["object-oriented", "platform independent", "simple", "secure", "robust"]
    ),
    QuestionModelAnswer(
        question_number=2,
        question_text="What is inheritance? Explain its types with an example.",
        model_answer="Inheritance is the mechanism in which one class acquires the properties and methods of another class. Types include Single inheritance, Multilevel inheritance, and Hierarchical inheritance. Example: class Dog extends Animal.",
        max_marks=5.0,
        keywords=["inheritance", "properties", "single", "multilevel", "hierarchical", "animal", "dog"]
    ),
    QuestionModelAnswer(
        question_number=3,
        question_text="Explain the difference between JDK, JRE and JVM.",
        model_answer="JDK (Java Development Kit) is used to develop and compile Java programs. JRE (Java Runtime Environment) provides the libraries and runtime to execute programs. JVM (Java Virtual Machine) executes the bytecode.",
        max_marks=5.0,
        keywords=["jdk", "jre", "jvm", "development kit", "runtime environment", "virtual machine", "bytecode"]
    ),
    QuestionModelAnswer(
        question_number=4,
        question_text="Explain method overloading and method overriding with suitable examples.",
        model_answer="Method Overloading is having multiple methods with the same name but different parameters in the same class. Method Overriding occurs when a child class provides its own specific implementation of a method declared in the parent class.",
        max_marks=5.0,
        keywords=["method overloading", "method overriding", "parameters", "child class", "implementation"]
    ),
]

# Provide segmented answers
per_q = {
    "1": """Explain the features of Java .
ns : ava is a hi h - level object -oriented_programming langgage .
It$+atures are
imple Easy to_legrn .
2 Object - Oriente4AUse$_clgsses and objects
[UNCLEAR] Platform Independent : Runs on an OS.
4 Secure : Provides securit eatures .
5 Robust : Handles errors .""",
    "2": """What is inheritance [UNCLEAR] Explain its types with an example .
Inheritance is the recess of and
methods of one class into another class .
Exam le
O Sin le Inheritance class Animal [UNCLEAR] void eat()
[UNCLEAR] Multilevel Inheritance S stem. out. println ("Eating
[UNCLEAR] Hierarchical Inheritance Class DQ8 gxtend$ Anirnøl""",
    "3": """Ex lain the difference between JDK , JRE and JVM .
Java Develo ment Kit [UNCLEAR] used to develpp.nd.gnrrpgams .
JRE : Java Runtime Environment [UNCLEAR] rovides environment to run ro rarns .
JVM : Java Virtual Machine [UNCLEAR] executes b {ecode .""",
    "4": """Ex lain method overloading and method overriding with
suitable examples . (5 Marks)
Ans : Method Overloadin ame method name di erent arameters .
Exam le
void shegæ(int a) f. JS yoid show Strinus)d
Method Overridin 8 : Child classyrovides its own implementation.
Exam le
class Animal void sound
class Do xtends Animal void sound"""
}

req = EvaluationRequest(
    submission_id="sub_test_java",
    exam_id="exam_java_01",
    student_name="Test Student",
    roll_number="CS101",
    questions=questions,
    per_question_answers=per_q,
    student_answers_text="\n\n".join(per_q.values()),
)

res = evaluate_submission(req)
print(f"Total: {res.total_suggested_marks}/{res.total_max_marks} ({res.overall_percentage}%)")
for q in res.questions:
    print(f"\nQ{q.question_number}: {q.suggested_marks}/{q.max_marks} Marks")
    print(f"  Semantic: {q.semantic_similarity_percentage}%, Keyword: {q.keyword_score}")
    print(f"  Explanation: {q.explanation}")
