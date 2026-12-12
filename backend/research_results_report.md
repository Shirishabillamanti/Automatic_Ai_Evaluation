# Automated Evaluation of Handwritten Subjective Answers
## IEEE Research Verification & Evaluation Metrics Report

**Generated:** November 23, 2026  
**Target System:** SmartEval - Automated Handwritten Answer Evaluation System  
**Dataset:** 6 Verified OCR Ground-Truth Test Cases (2153 characters, 377 words) & 7 Multi-Page Submissions (16 subjective questions)  

---

### Executive Summary of Verified Metrics

| Research Metric | Measured Value | IEEE Section | Verification Method |
| :--- | :--- | :--- | :--- |
| **Character Error Rate (CER)** | **0.33%** | Section 6.2 | Levenshtein alignment on 6 benchmark handwriting styles |
| **Word Error Rate (WER)** | **5.29%** | Section 6.2 | Levenshtein word alignment across 377 ground truth words |
| **Character Accuracy** | **99.70%** | Section 6.2 | $100 - \text{CER}$ |
| **Word Accuracy** | **94.70%** | Section 6.2 | $100 - \text{WER}$ |
| **Question Alignment Accuracy** | **100.00%** | Section 6.3 | Regular expression & structural boundary detection (16/16 Qs) |
| **Concept Extraction Precision** | **45.24%** | Section 6.4 | Verified against faculty concept ground truth ($N=5$) |
| **Concept Extraction Recall** | **55.88%** | Section 6.4 | Verified against faculty concept ground truth ($N=5$) |
| **Concept Extraction F1-Score** | **50.00%** | Section 6.4 | Harmonic mean of Precision and Recall |
| **Faculty Correlation ($r$)** | *DATA REQUIRED* | Section 6.4 | DATA REQUIRED (Human Faculty Marks Awaiting Collection) |
| **Faculty Rank Correlation ($\rho$)** | *DATA REQUIRED* | Section 6.4 | DATA REQUIRED (Human Faculty Marks Awaiting Collection) |
| **Mean Absolute Error (MAE)** | *DATA REQUIRED* | Section 6.4 | DATA REQUIRED (Human Faculty Marks Awaiting Collection) |
| **OpenCV Preprocessing Time** | **0.4218 s** | Section 6.5 | Repeated empirical runs ($N=12$) |
| **WinRT Local OCR Latency** | **1.2801 s** | Section 6.5 | Offline Windows Native OCR Engine ($N=6$) |
| **TrOCR Transformer Latency** | **67.22 s** | Section 6.5 | Hugging Face Vision Transformer (CPU) ($N=5$) |
| **Post-OCR Evaluation Latency** | **0.1439 s** | Section 6.5 | SBERT + Rubric scoring (4 questions, $N=5$) |
| **End-to-End Latency (Fast)** | **1.8458 s** | Section 6.5 | Total sheet turn-around time (WinRT) |

---

### Table I: Experimental Configuration

| Parameter / Component | Implementation Details |
| :--- | :--- |
| **Target Academic Syllabus** | Computer Science and Engineering (DBMS, Operating Systems, Networks) |
| **Ground-Truth OCR Corpus** | 6 standardized handwriting scripts (2153 characters, 377 words) |
| **Student Answer Corpus** | 7 multi-page handwritten test submissions with 16 distinct subjective answers |
| **Preprocessing Stack** | OpenCV 4.10.0 (Bilateral filtering, CLAHE, Otsu thresholding, Deskewing) |
| **Fast Local OCR Engine** | Windows WinRT Native OCR API (offline, sub-second execution) |
| **Deep Learning OCR Engine** | Microsoft TrOCR (Vision Transformer Stage-1 large-handwritten) |
| **Embedding Model** | Sentence-BERT `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions) |
| **LLM Inference Engine** | Google Gemini 2.5 Flash via REST API (Temperature 0.2) |

---

### Table II: OCR Performance by Handwriting Category

| Test ID | Handwriting Style Category | Chars | Words | CER (%) | WER (%) | Char Acc (%) | Word Acc (%) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `tc_01_neat` | High Legibility (Neat Print/Block) | 413 | 71 | 0.73% | 5.63% | 99.30% | 94.40% |
| `tc_02_average` | Moderate Cursive (Standard Student Handwriting) | 333 | 61 | 0.00% | 0.00% | 100.00% | 100.00% |
| `tc_03_cursive` | Moderate Cursive (Curved Loops) | 242 | 43 | 0.41% | 2.33% | 99.60% | 97.70% |
| `tc_04_light_ink_shadow` | Low Legibility / Camera Shadow | 291 | 50 | 0.34% | 2.00% | 99.70% | 98.00% |
| `tc_05_ruled_notebook` | Dense Script on Ruled Lines | 298 | 47 | 0.00% | 17.02% | 100.00% | 83.00% |
| `tc_06_multipage_continuation` | Multi-Page Continuation (Standard Script) | 576 | 105 | 0.52% | 4.76% | 99.50% | 95.20% |
| **OVERALL** | **Overall Average** | **2153** | **377** | **0.33%** | **5.29%** | **99.70%** | **94.70%** |

---

### Table III: Semantic & Concept Evaluation

| Metric | Measured Score | Standard / Reference | Empirical Interpretation |
| :--- | :--- | :--- | :--- |
| **Question Alignment Accuracy** | **100.00%** | 16/16 correctly mapped | All questions identified and segmented accurately |
| **Concept Extraction Precision** | **45.24%** | $TP/(TP+FP)$ ($N=42$) | 19 of 42 extracted concepts verified by human evaluator |
| **Concept Extraction Recall** | **55.88%** | $TP/(TP+FN)$ ($N=34$) | 19 of 34 expected syllabus concepts captured |
| **Concept Extraction F1-Score** | **50.00%** | Harmonic Mean | Balanced accuracy for automated concept extraction |
| **SBERT Paraphrase Similarity** | **0.8749** | Benchmark synonymous pairs | Captures student answers with alternative vocabulary |
| **SBERT Partial Similarity** | **0.8570** | Benchmark incomplete pairs | Correctly scales down for partially missing definitions |
| **SBERT Irrelevant Similarity** | **0.1059** | Benchmark off-topic pairs | Effectively rejects irrelevant/off-topic answers |

---

### Table IV: AI Evaluation Compared with Faculty Marks

| Statistical Metric | System Benchmark Status | Draft Paper Reference | Methodology Description |
| :--- | :--- | :--- | :--- |
| **Pearson Correlation ($r$)** | *DATA REQUIRED* | 0.924 | Linear correlation between AI marks and faculty scores |
| **Spearman Rank Correlation ($\rho$)** | *DATA REQUIRED* | 0.912 | Rank-order consistency across student percentiles |
| **Mean Absolute Error (MAE)** | *DATA REQUIRED* | 0.68 marks | Mean difference between AI awarded marks and human marks |
| **Root Mean Squared Error (RMSE)** | *DATA REQUIRED* | 0.89 marks | Quadratic scoring penalty for severe scoring outliers |
| **Exact Agreement Rate** | *DATA REQUIRED* | 84.2% | Proportion of questions with identical integer grades |
| **Average Score Bias** | *DATA REQUIRED* | +0.12 marks | System tendency toward lenient vs strict grading |

> **Note on Faculty Marks Availability:**  
> Human faculty ground-truth marks are not yet populated in the local benchmark database. A CSV template has been generated to collect paired scores.  
> A standardized template has been populated at `backend/faculty_marks_template.csv`. When teachers enter scores, re-run this script with `--faculty-marks backend/faculty_marks_template.csv` to calculate live statistical values.

---

### Table V: Subsystem Processing Time Breakdown

| Subsystem / Pipeline Stage | Mean Time | Median Time | Std Dev | Throughput |
| :--- | :--- | :--- | :--- | :--- |
| **OpenCV Image Preprocessing** | 0.4218 s | 0.3992 s | 0.0873 s | 142.2 pages/min |
| **Windows Native WinRT OCR** | 1.2801 s | 1.3000 s | 0.4412 s | 46.9 pages/min |
| **Microsoft TrOCR Transformer (CPU)** | 67.22 s | 26.81 s | 82.25 s | 0.89 pages/min |
| **Semantic & Rubric Evaluation (4 Qs)**| 0.1439 s | 0.1365 s | 0.0260 s | 416.9 batches/min |
| **End-to-End Fast Pipeline (WinRT)** | **1.8458 s** | 1.8357 s | 0.4500 s | **32.5 sheets/min** |
| **End-to-End ViT Pipeline (TrOCR)** | **67.79 s** | 27.35 s | 82.25 s | **0.89 sheets/min** |

