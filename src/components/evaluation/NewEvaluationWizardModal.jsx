import React, { useState } from 'react';
import {
  X,
  UploadCloud,
  CheckCircle2,
  AlertCircle,
  Plus,
  Trash2,
  Sparkles,
  ChevronRight,
  ChevronLeft,
  BookOpen,
  Users,
} from 'lucide-react';
import { evaluationBackendService, ocrService } from '../../services/api';
import { ingestAnswerSheet } from '../../services/submissionService';
import { generateAiEvaluation } from '../../services/evaluationService';

/**
 * NewEvaluationWizardModal Component
 * Step-by-Step Setup:
 * Step 1: Question Paper Upload & Auto-Extraction
 * Step 2: Answer Key & Rubric Builder (Validates rubric marks <= max marks)
 * Step 3: Student Answer Sheets Upload & Roll Number Tagging
 */
export const NewEvaluationWizardModal = ({
  isOpen,
  onClose,
  teacherUid,
  teacherName,
  registeredStudents = [],
  onEvaluationCreated,
}) => {
  const [currentStep, setCurrentStep] = useState(1);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  // Step 1: Question Paper State
  const [examTitle, setExamTitle] = useState('Operating Systems Midterm 2026');
  const [examCode, setExamCode] = useState('CS-302');
  const [_qpFile, setQpFile] = useState(null);
  const [qpFileName, setQpFileName] = useState('');
  const [qpFileSize, setQpFileSize] = useState('');
  const [questions, setQuestions] = useState([
    {
      questionNumber: 1,
      questionText: 'Explain the fundamental differences between Process and Thread in modern operating systems.',
      maxMarks: 10,
      subQuestion: '',
    },
    {
      questionNumber: 2,
      questionText: 'Describe Deadlock prevention versus avoidance using Dijkstra’s Banker’s Algorithm.',
      maxMarks: 15,
      subQuestion: '',
    },
  ]);

  // Step 2: Answer Key & Rubrics State
  const [_rubricFile, setRubricFile] = useState(null);
  const [rubricFileName, setRubricFileName] = useState('');
  const [rubricQuestions, setRubricQuestions] = useState([
    {
      questionNumber: 1,
      modelAnswer: 'A process is an execution instance with its own address space, PCB, and system resources. A thread is a lightweight unit within a process sharing the same address space and memory.',
      keywords: 'process, thread, address space, PCB, context switch, memory',
      alternativeAnswers: 'Lightweight process, thread pool, independent execution',
      rubricPoints: [
        { id: 'r1_1', text: 'Clear definition of Process with PCB and memory isolation', marks: 4 },
        { id: 'r1_2', text: 'Definition of Thread and shared address space', marks: 3 },
        { id: 'r1_3', text: 'Context switching and overhead comparison', marks: 3 },
      ],
    },
    {
      questionNumber: 2,
      modelAnswer: 'Deadlock prevention eliminates at least one of Coffman’s 4 conditions. Deadlock avoidance dynamically allocates resources using the Banker’s Algorithm to stay in a Safe State.',
      keywords: 'deadlock, prevention, avoidance, banker algorithm, safe state, Coffman conditions',
      alternativeAnswers: 'Resource allocation graph, claim edge, unsafe state',
      rubricPoints: [
        { id: 'r2_1', text: 'Distinction between prevention and avoidance principles', marks: 5 },
        { id: 'r2_2', text: 'Explanation of Banker Algorithm data structures (Available, Max, Allocation, Need)', marks: 6 },
        { id: 'r2_3', text: 'Safe State definition and deadlock avoidance logic', marks: 4 },
      ],
    },
  ]);

  // Step 3: Student Answer Sheets State
  const [uploadedSheets, setUploadedSheets] = useState([]);
  const [selectedStudentUid, setSelectedStudentUid] = useState('');
  const [studentRollNumber, setStudentRollNumber] = useState('CS2026-042');
  const [studentName, setStudentName] = useState('Alex Morgan');
  const [studentEmail, setStudentEmail] = useState('');

  if (!isOpen) return null;

  // Handle Question Paper File Upload
  const handleQpUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setQpFile(file);
    setQpFileName(file.name);
    setQpFileSize((file.size / 1024).toFixed(1) + ' KB');
    setLoading(true);
    setErrorMsg('');

    try {
      const res = await evaluationBackendService.parseQuestionPaper(file);
      if (res.questions && res.questions.length > 0) {
        const formatted = res.questions.map((q, idx) => ({
          questionNumber: q.question_number || idx + 1,
          questionText: q.question_text || `Question ${idx + 1}`,
          maxMarks: q.max_marks || 10,
          subQuestion: q.sub_question || '',
        }));
        setQuestions(formatted);

        // Synchronize with AI auto-generated expected answers, keywords, and rubric points
        setRubricQuestions(
          res.questions.map((q, idx) => ({
            questionNumber: q.question_number || idx + 1,
            modelAnswer: q.expected_answer || q.model_answer || '',
            keywords: Array.isArray(q.keywords) ? q.keywords.join(', ') : (q.keywords || ''),
            alternativeAnswers: '',
            rubricPoints: (q.rubric_points && q.rubric_points.length > 0)
              ? q.rubric_points.map((rp, pIdx) => ({
                  id: rp.criterion_id || `r_${idx}_${pIdx}`,
                  text: rp.criterion_text || `Criterion ${pIdx + 1}`,
                  marks: rp.max_marks || Math.round((q.max_marks || 10) / 2),
                }))
              : [
                  { id: `r_${idx}_1`, text: 'Core concept formulation and definitions', marks: Math.round((q.max_marks || 10) * 0.5) },
                  { id: `r_${idx}_2`, text: 'Technical elaboration and key steps', marks: (q.max_marks || 10) - Math.round((q.max_marks || 10) * 0.5) },
                ],
          }))
        );
      }
    } catch (err) {
      console.warn('[SmartEval] Question paper parse warning:', err.message);
      // Keep existing questions or allow manual editing
    } finally {
      setLoading(false);
    }
  };

  // Add Question Manually
  const handleAddQuestion = () => {
    const nextNum = questions.length + 1;
    setQuestions([
      ...questions,
      {
        questionNumber: nextNum,
        questionText: `Question ${nextNum}: Enter question description...`,
        maxMarks: 10,
        subQuestion: '',
      },
    ]);
    setRubricQuestions([
      ...rubricQuestions,
      {
        questionNumber: nextNum,
        modelAnswer: '',
        keywords: '',
        alternativeAnswers: '',
        rubricPoints: [
          { id: `r_${nextNum}_1`, text: 'Fundamental principles', marks: 5 },
          { id: `r_${nextNum}_2`, text: 'Detailed solution and analysis', marks: 5 },
        ],
      },
    ]);
  };

  // Delete Question
  const handleDeleteQuestion = (idx) => {
    const updated = questions.filter((_, i) => i !== idx);
    setQuestions(updated);
    setRubricQuestions(rubricQuestions.filter((_, i) => i !== idx));
  };

  // Update Question Field
  const handleUpdateQuestion = (idx, field, value) => {
    const updated = [...questions];
    updated[idx] = { ...updated[idx], [field]: value };
    setQuestions(updated);
  };

  // Handle Rubric File Upload
  const handleRubricUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setRubricFile(file);
    setRubricFileName(file.name);
    setLoading(true);
    setErrorMsg('');

    try {
      const res = await evaluationBackendService.parseRubric(file);
      if (res.questions && res.questions.length > 0) {
        const mapped = res.questions.map((rq, idx) => ({
          questionNumber: rq.question_number || idx + 1,
          modelAnswer: rq.model_answer || '',
          keywords: Array.isArray(rq.keywords) ? rq.keywords.join(', ') : (rq.keywords || ''),
          alternativeAnswers: '',
          rubricPoints: (rq.rubric_points || []).map((rp, pIdx) => ({
            id: `rp_${idx}_${pIdx}`,
            text: rp.criterion_text || `Point ${pIdx + 1}`,
            marks: rp.max_marks || 2,
          })),
        }));
        setRubricQuestions(mapped);
      }
    } catch (err) {
      console.warn('[SmartEval] Rubric parse warning:', err.message);
    } finally {
      setLoading(false);
    }
  };

  // Regenerate AI Expected Answers & Rubrics on demand
  const handleRegenerateExpectedAnswers = async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const res = await evaluationBackendService.generateExpectedAnswers(
        questions.map((q) => ({
          question_number: q.questionNumber,
          question_text: q.questionText,
          max_marks: q.maxMarks,
        }))
      );
      if (res.questions && res.questions.length > 0) {
        setRubricQuestions(
          res.questions.map((q, idx) => ({
            questionNumber: q.question_number || idx + 1,
            modelAnswer: q.expected_answer || q.model_answer || '',
            keywords: Array.isArray(q.keywords) ? q.keywords.join(', ') : (q.keywords || ''),
            alternativeAnswers: '',
            rubricPoints: (q.rubric_points && q.rubric_points.length > 0)
              ? q.rubric_points.map((rp, pIdx) => ({
                  id: rp.criterion_id || `r_${idx}_${pIdx}`,
                  text: rp.criterion_text || `Criterion ${pIdx + 1}`,
                  marks: rp.max_marks || Math.round((q.max_marks || 10) / 2),
                }))
              : [
                  { id: `r_${idx}_1`, text: 'Core concept formulation and definitions', marks: Math.round((q.max_marks || 10) * 0.5) },
                  { id: `r_${idx}_2`, text: 'Technical elaboration and key steps', marks: (q.max_marks || 10) - Math.round((q.max_marks || 10) * 0.5) },
                ],
          }))
        );
      }
    } catch (err) {
      console.warn('[SmartEval] Expected answers generation note:', err);
    } finally {
      setLoading(false);
    }
  };

  // Update Rubric Details
  const handleUpdateRubric = (idx, field, value) => {
    const updated = [...rubricQuestions];
    updated[idx] = { ...updated[idx], [field]: value };
    setRubricQuestions(updated);
  };

  // Add Rubric Point to a Question
  const handleAddRubricPoint = (qIdx) => {
    const updated = [...rubricQuestions];
    const pts = updated[qIdx].rubricPoints || [];
    pts.push({
      id: `rp_${qIdx}_${pts.length + 1}`,
      text: 'New criterion or concept requirement',
      marks: 2,
    });
    updated[qIdx].rubricPoints = pts;
    setRubricQuestions(updated);
  };

  // Delete Rubric Point
  const handleDeleteRubricPoint = (qIdx, ptIdx) => {
    const updated = [...rubricQuestions];
    updated[qIdx].rubricPoints = updated[qIdx].rubricPoints.filter((_, i) => i !== ptIdx);
    setRubricQuestions(updated);
  };

  // Update Rubric Point Item
  const handleUpdateRubricPoint = (qIdx, ptIdx, field, value) => {
    const updated = [...rubricQuestions];
    updated[qIdx].rubricPoints[ptIdx] = {
      ...updated[qIdx].rubricPoints[ptIdx],
      [field]: field === 'marks' ? Number(value) : value,
    };
    setRubricQuestions(updated);
  };

  // Handle Student Sheet Selection
  const handleAnswerSheetSelect = (e) => {
    const files = Array.from(e.target.files || []);
    if (!files.length) return;

    const newItems = files.map((f) => ({
      file: f,
      fileName: f.name,
      fileSize: (f.size / (1024 * 1024)).toFixed(2) + ' MB',
      type: f.type,
      previewUrl: f.type.startsWith('image/') ? URL.createObjectURL(f) : null,
      status: 'staged',
    }));
    setUploadedSheets([...uploadedSheets, ...newItems]);
  };

  // Remove Answer Sheet
  const handleRemoveSheet = (idx) => {
    setUploadedSheets(uploadedSheets.filter((_, i) => i !== idx));
  };

  // Validate Step 2 Rubric Points vs Question Max Marks
  const getRubricValidation = (qIdx) => {
    const q = questions[qIdx];
    const rq = rubricQuestions[qIdx];
    if (!q || !rq) return { valid: true, sum: 0, max: 0 };
    const sum = (rq.rubricPoints || []).reduce((acc, p) => acc + (Number(p.marks) || 0), 0);
    const max = Number(q.maxMarks) || 10;
    return {
      valid: sum <= max,
      sum,
      max,
    };
  };

  // Launch Full Evaluation Setup
  const handleLaunchEvaluation = async () => {
    if (!examTitle.trim()) {
      setErrorMsg('Please specify an Examination Title.');
      return;
    }
    if (questions.length === 0) {
      setErrorMsg('At least one examination question is required.');
      return;
    }
    if (uploadedSheets.length === 0) {
      setErrorMsg('Please upload at least one student answer sheet (PDF or Images).');
      return;
    }

    setLoading(true);
    setErrorMsg('');

    try {
      const examId = `exam_${Date.now()}`;
      const totalMaxMarks = questions.reduce((acc, q) => acc + Number(q.maxMarks), 0);

      const targetRoll = studentRollNumber.trim().toUpperCase() || 'CS2026-042';
      const targetName = studentName.trim() || 'Alex Morgan';

      // 1. Send first uploaded file to Backend OCR Upload
      const primarySheet = uploadedSheets[0];
      let ocrJobId = null;
      let ocrResult = null;

      try {
        const uploadRes = await ocrService.uploadAnswerSheet(primarySheet.file, {
          rollNumber: targetRoll,
          studentName: targetName,
          examId,
        });

        if (uploadRes?.job_id) {
          ocrJobId = uploadRes.job_id;
          // Trigger backend OCR processing
          await ocrService.processOcr(ocrJobId);

          // Poll up to 5 seconds for immediate completion
          for (let attempt = 0; attempt < 5; attempt++) {
            await new Promise((r) => setTimeout(r, 1000));
            const statusRes = await ocrService.getStatus(ocrJobId);
            if (statusRes?.status === 'completed') {
              ocrResult = await ocrService.getResult(ocrJobId);
              break;
            }
          }
        }
      } catch (ocrErr) {
        console.warn('[SmartEval] OCR upload endpoint note:', ocrErr.message);
      }

      // 2. Prepare ingested answer booklet
      const pages = uploadedSheets.map((s, idx) => ({
        pageNumber: idx + 1,
        fileName: s.fileName,
        previewUrl: s.previewUrl || (ocrJobId ? ocrService.getPageImageUrl(ocrJobId, idx + 1) : null),
        rotation: 0,
        contrastEnhanced: false,
      }));

      const fullOcrText = ocrResult?.pages?.map((p) => p.corrected_text || p.original_text).join('\n\n') || '';

      // 3. Ingest into Submissions repository
      const ingestedSub = await ingestAnswerSheet({
        teacherId: teacherUid,
        teacherName,
        examId,
        examTitle,
        examCode,
        studentName: targetName,
        rollNumber: targetRoll,
        studentUid: selectedStudentUid,
        studentEmail,
        pages,
        ocrJobId,
        ocrText: fullOcrText,
        fileMetadata: {
          fileName: primarySheet.fileName,
          fileSize: primarySheet.fileSize,
        },
        notes: `Ingested from New Evaluation Setup. ${questions.length} questions mapped.`,
      });

      // 4. Create Exam Object
      const examObject = {
        id: examId,
        title: examTitle,
        subject: examCode,
        totalQuestions: questions.length,
        maxMarks: totalMaxMarks,
        questions: questions.map((q, idx) => ({
          ...q,
          modelAnswer: rubricQuestions[idx]?.modelAnswer || '',
          keywords: rubricQuestions[idx]?.keywords ? rubricQuestions[idx].keywords.split(',').map((k) => k.trim()) : [],
          rubricPoints: rubricQuestions[idx]?.rubricPoints || [],
        })),
      };

      // 5. Trigger Initial AI Rubric Evaluation
      const generatedEval = generateAiEvaluation({
        submission: {
          ...ingestedSub,
          rollNumber: targetRoll,
          studentName: targetName,
          ocrText: fullOcrText,
        },
        exam: examObject,
      });

      if (onEvaluationCreated) {
        onEvaluationCreated({
          exam: examObject,
          submission: ingestedSub,
          evaluation: generatedEval,
          ocrJobId,
        });
      }

      onClose();
    } catch (err) {
      console.error('[SmartEval] Launch evaluation failed:', err);
      setErrorMsg(err.message || 'Could not initialize evaluation.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in duration-150"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-3xl max-w-4xl w-full p-6 shadow-2xl border border-slate-200 flex flex-col max-h-[90vh] overflow-hidden space-y-4"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div className="flex items-center justify-between pb-3 border-b border-slate-100 shrink-0">
          <div className="flex items-center gap-2.5">
            <div className="w-10 h-10 rounded-2xl bg-blue-50 text-blue-600 flex items-center justify-center shadow-2xs">
              <Sparkles className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-slate-900">Start New Evaluation</h2>
              <p className="text-xs text-slate-500">
                Setup Question Paper, Evaluation Rubrics & Student Answer Sheets
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-2 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Stepper Bar */}
        <div className="grid grid-cols-3 gap-2 bg-slate-50 p-1.5 rounded-2xl shrink-0">
          <button
            type="button"
            onClick={() => setCurrentStep(1)}
            className={`flex items-center justify-center gap-2 py-2 px-3 rounded-xl text-xs font-bold transition-all ${
              currentStep === 1
                ? 'bg-white text-blue-700 shadow-xs border border-blue-100'
                : 'text-slate-500 hover:text-slate-800'
            }`}
          >
            <span className="w-5 h-5 rounded-full bg-blue-100 text-blue-700 flex items-center justify-center text-[10px]">
              1
            </span>
            <span>Question Paper</span>
          </button>

          <button
            type="button"
            onClick={() => setCurrentStep(2)}
            className={`flex items-center justify-center gap-2 py-2 px-3 rounded-xl text-xs font-bold transition-all ${
              currentStep === 2
                ? 'bg-white text-blue-700 shadow-xs border border-blue-100'
                : 'text-slate-500 hover:text-slate-800'
            }`}
          >
            <span className="w-5 h-5 rounded-full bg-blue-100 text-blue-700 flex items-center justify-center text-[10px]">
              2
            </span>
            <span>AI Expected Answers</span>
          </button>

          <button
            type="button"
            onClick={() => setCurrentStep(3)}
            className={`flex items-center justify-center gap-2 py-2 px-3 rounded-xl text-xs font-bold transition-all ${
              currentStep === 3
                ? 'bg-white text-blue-700 shadow-xs border border-blue-100'
                : 'text-slate-500 hover:text-slate-800'
            }`}
          >
            <span className="w-5 h-5 rounded-full bg-blue-100 text-blue-700 flex items-center justify-center text-[10px]">
              3
            </span>
            <span>Student Answer Sheets</span>
          </button>
        </div>

        {/* Error Notification */}
        {errorMsg && (
          <div className="flex items-center gap-2 p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs font-medium shrink-0">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {/* Body Content by Step */}
        <div className="flex-1 overflow-y-auto space-y-4 pr-1">
          {/* STEP 1: QUESTION PAPER */}
          {currentStep === 1 && (
            <div className="space-y-4 animate-in fade-in duration-150">
              {/* Exam Title & Subject */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 uppercase tracking-wider mb-1">
                    Examination Title *
                  </label>
                  <input
                    type="text"
                    value={examTitle}
                    onChange={(e) => setExamTitle(e.target.value)}
                    placeholder="e.g. Operating Systems Midterm 2026"
                    className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 font-medium text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-600/20 focus:border-blue-600"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 uppercase tracking-wider mb-1">
                    Course / Subject Code *
                  </label>
                  <input
                    type="text"
                    value={examCode}
                    onChange={(e) => setExamCode(e.target.value)}
                    placeholder="e.g. CS-302"
                    className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 font-medium text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-600/20 focus:border-blue-600"
                  />
                </div>
              </div>

              {/* Upload Dropzone for Question Paper */}
              <div className="p-4 rounded-2xl border-2 border-dashed border-slate-200 bg-slate-50/60 hover:bg-slate-50 text-center transition-colors">
                <input
                  type="file"
                  id="qp-file-input"
                  accept=".pdf,.docx,.txt"
                  onChange={handleQpUpload}
                  className="hidden"
                />
                <label
                  htmlFor="qp-file-input"
                  className="cursor-pointer flex flex-col items-center justify-center space-y-1"
                >
                  <UploadCloud className="w-8 h-8 text-blue-600 mb-1" />
                  <p className="text-xs font-bold text-slate-800">
                    {qpFileName ? `Uploaded: ${qpFileName} (${qpFileSize})` : 'Upload Question Paper (PDF or DOCX)'}
                  </p>
                  <p className="text-[11px] text-slate-500">
                    Auto-extracts question numbers, sub-questions, and maximum marks.
                  </p>
                </label>
              </div>

              {/* Questions List & Editor */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                    <BookOpen className="w-3.5 h-3.5 text-blue-600" />
                    <span>Configured Questions ({questions.length})</span>
                  </h3>
                  <button
                    type="button"
                    onClick={handleAddQuestion}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 hover:text-blue-700"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>Add Question</span>
                  </button>
                </div>

                <div className="space-y-2.5">
                  {questions.map((q, idx) => (
                    <div
                      key={idx}
                      className="p-3.5 rounded-xl border border-slate-200 bg-white space-y-2 shadow-2xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="px-2 py-0.5 rounded-md bg-blue-100 text-blue-800 text-[10px] font-bold">
                            Q{q.questionNumber}
                          </span>
                          <span className="text-xs font-bold text-slate-800">Max Marks:</span>
                          <input
                            type="number"
                            min="1"
                            value={q.maxMarks}
                            onChange={(e) => handleUpdateQuestion(idx, 'maxMarks', Number(e.target.value))}
                            className="w-16 px-2 py-0.5 text-xs font-bold text-slate-900 border border-slate-200 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-600"
                          />
                        </div>

                        {questions.length > 1 && (
                          <button
                            type="button"
                            onClick={() => handleDeleteQuestion(idx)}
                            className="p-1 rounded text-slate-400 hover:text-red-600 transition-colors"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>

                      <textarea
                        rows="2"
                        value={q.questionText}
                        onChange={(e) => handleUpdateQuestion(idx, 'questionText', e.target.value)}
                        placeholder="Enter full question text..."
                        className="w-full p-2 text-xs font-medium text-slate-800 border border-slate-200 rounded-xl focus:outline-none focus:ring-1 focus:ring-blue-600 resize-none"
                      />
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* STEP 2: AI EXPECTED ANSWERS & RUBRIC BUILDER */}
          {currentStep === 2 && (
            <div className="space-y-4 animate-in fade-in duration-150">
              {/* AI Auto-Generated Expected Answers Banner */}
              <div className="p-4 rounded-2xl border border-indigo-100 bg-gradient-to-r from-indigo-50/80 via-blue-50/40 to-white flex flex-col sm:flex-row sm:items-center justify-between gap-3 shadow-2xs">
                <div className="flex items-start gap-3">
                  <div className="w-9 h-9 rounded-xl bg-indigo-100 text-indigo-700 flex items-center justify-center shrink-0">
                    <Sparkles className="w-5 h-5 text-indigo-600" />
                  </div>
                  <div>
                    <h4 className="text-xs font-bold text-slate-900">AI-Generated Expected Answers</h4>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      Expected answers, keywords, and criteria are generated automatically from question text. Reference answer uploads are not required. You can review or customize them below.
                    </p>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={handleRegenerateExpectedAnswers}
                  disabled={loading}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-xl bg-white border border-indigo-200 text-indigo-700 hover:bg-indigo-50 transition-colors shadow-2xs shrink-0 self-start sm:self-auto"
                >
                  <Sparkles className="w-3.5 h-3.5 text-indigo-600" />
                  <span>{loading ? 'Generating...' : 'Regenerate with AI'}</span>
                </button>
              </div>

              {/* Rubric Points for each question */}
              <div className="space-y-4">
                {questions.map((q, qIdx) => {
                  const rq = rubricQuestions[qIdx] || {};
                  const validation = getRubricValidation(qIdx);

                  return (
                    <div
                      key={qIdx}
                      className="p-4 rounded-2xl border border-slate-200 bg-slate-50/50 space-y-3"
                    >
                      <div className="flex items-center justify-between pb-2 border-b border-slate-200">
                        <div className="flex items-center gap-2">
                          <span className="px-2 py-0.5 rounded-md bg-blue-100 text-blue-800 text-[10px] font-bold">
                            Q{q.questionNumber}
                          </span>
                          <span className="text-xs font-bold text-slate-900 truncate max-w-md">
                            {q.questionText}
                          </span>
                        </div>
                        <div className="text-right">
                          <span
                            className={`text-xs font-bold px-2.5 py-0.5 rounded-full border ${
                              validation.valid
                                ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                : 'bg-red-50 text-red-700 border-red-200'
                            }`}
                          >
                            Rubric Total: {validation.sum} / {validation.max} Marks
                          </span>
                        </div>
                      </div>

                      {/* Model Answer Input */}
                      <div>
                        <label className="block text-[11px] font-bold text-slate-700 mb-1">
                          Model Answer / Gold Standard Solution *
                        </label>
                        <textarea
                          rows="2"
                          value={rq.modelAnswer || ''}
                          onChange={(e) => handleUpdateRubric(qIdx, 'modelAnswer', e.target.value)}
                          placeholder="Provide the teacher model answer or expected concepts..."
                          className="w-full p-2 text-xs font-medium text-slate-800 bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-1 focus:ring-blue-600 resize-none"
                        />
                      </div>

                      {/* Keywords & Alternatives */}
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <div>
                          <label className="block text-[10px] font-bold text-slate-600 mb-1">
                            Important Keywords (Comma-separated)
                          </label>
                          <input
                            type="text"
                            value={rq.keywords || ''}
                            onChange={(e) => handleUpdateRubric(qIdx, 'keywords', e.target.value)}
                            placeholder="e.g. process, thread, PCB, context switch"
                            className="w-full px-2.5 py-1.5 text-xs bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-1 focus:ring-blue-600"
                          />
                        </div>
                        <div>
                          <label className="block text-[10px] font-bold text-slate-600 mb-1">
                            Acceptable Alternative Answers / Phrasings
                          </label>
                          <input
                            type="text"
                            value={rq.alternativeAnswers || ''}
                            onChange={(e) => handleUpdateRubric(qIdx, 'alternativeAnswers', e.target.value)}
                            placeholder="e.g. lightweight process, task"
                            className="w-full px-2.5 py-1.5 text-xs bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-1 focus:ring-blue-600"
                          />
                        </div>
                      </div>

                      {/* Rubric Points List */}
                      <div className="space-y-2 pt-1">
                        <div className="flex items-center justify-between text-[11px] font-bold text-slate-700">
                          <span>Rubric Criteria Breakdown ({rq.rubricPoints?.length || 0} Points)</span>
                          <button
                            type="button"
                            onClick={() => handleAddRubricPoint(qIdx)}
                            className="inline-flex items-center gap-1 text-[11px] text-blue-600 hover:text-blue-700 font-semibold"
                          >
                            <Plus className="w-3 h-3" />
                            <span>Add Criteria Point</span>
                          </button>
                        </div>

                        {(rq.rubricPoints || []).map((pt, ptIdx) => (
                          <div
                            key={ptIdx}
                            className="flex items-center gap-2 bg-white p-2 rounded-xl border border-slate-200"
                          >
                            <span className="w-5 h-5 rounded-md bg-slate-100 text-slate-600 flex items-center justify-center text-[10px] font-bold shrink-0">
                              {ptIdx + 1}
                            </span>
                            <input
                              type="text"
                              value={pt.text}
                              onChange={(e) => handleUpdateRubricPoint(qIdx, ptIdx, 'text', e.target.value)}
                              placeholder="Criteria description..."
                              className="flex-1 text-xs font-medium text-slate-800 focus:outline-none"
                            />
                            <div className="flex items-center gap-1 shrink-0">
                              <span className="text-[10px] text-slate-400">Marks:</span>
                              <input
                                type="number"
                                step="0.5"
                                min="0.5"
                                max={q.maxMarks}
                                value={pt.marks}
                                onChange={(e) => handleUpdateRubricPoint(qIdx, ptIdx, 'marks', e.target.value)}
                                className="w-14 px-1.5 py-0.5 text-xs font-bold text-center border border-slate-200 rounded-md focus:outline-none"
                              />
                            </div>
                            <button
                              type="button"
                              onClick={() => handleDeleteRubricPoint(qIdx, ptIdx)}
                              className="p-1 text-slate-400 hover:text-red-600 transition-colors"
                            >
                              <X className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        ))}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* STEP 3: STUDENT ANSWER SHEET UPLOAD */}
          {currentStep === 3 && (
            <div className="space-y-4 animate-in fade-in duration-150">
              {/* Student Identification */}
              <div className="p-4 rounded-2xl border border-slate-200 bg-slate-50/50 space-y-3">
                <h3 className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                  <Users className="w-3.5 h-3.5 text-blue-600" />
                  <span>Student Identification</span>
                </h3>

                {registeredStudents.length > 0 && (
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">
                      Pick Registered Student Account (Optional):
                    </label>
                    <select
                      className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-white font-medium text-slate-800 focus:outline-none focus:ring-1 focus:ring-blue-600"
                      onChange={(e) => {
                        const s = registeredStudents.find((st) => st.uid === e.target.value);
                        if (s) {
                          setSelectedStudentUid(s.uid);
                          setStudentRollNumber((s.rollNumber || s.username || '').toUpperCase());
                          setStudentName(s.fullName);
                          setStudentEmail(s.email);
                        }
                      }}
                      defaultValue=""
                    >
                      <option value="" disabled>-- Select registered student --</option>
                      {registeredStudents.map((st) => (
                        <option key={st.uid} value={st.uid}>
                          {st.fullName} ({st.rollNumber || st.username || st.email})
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">
                      Student Roll Number / Exam ID *
                    </label>
                    <input
                      type="text"
                      value={studentRollNumber}
                      onChange={(e) => setStudentRollNumber(e.target.value.toUpperCase())}
                      placeholder="e.g. CS2026-042"
                      className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 font-medium text-slate-800 focus:outline-none focus:ring-1 focus:ring-blue-600"
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">
                      Student Full Name *
                    </label>
                    <input
                      type="text"
                      value={studentName}
                      onChange={(e) => setStudentName(e.target.value)}
                      placeholder="e.g. Alex Morgan"
                      className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 font-medium text-slate-800 focus:outline-none focus:ring-1 focus:ring-blue-600"
                    />
                  </div>
                </div>
              </div>

              {/* Upload Dropzone for Answer Sheets */}
              <div className="p-5 rounded-2xl border-2 border-dashed border-slate-200 bg-slate-50/60 hover:bg-slate-50 text-center transition-colors">
                <input
                  type="file"
                  id="sheets-file-input"
                  multiple
                  accept=".pdf,.jpg,.jpeg,.png"
                  onChange={handleAnswerSheetSelect}
                  className="hidden"
                />
                <label
                  htmlFor="sheets-file-input"
                  className="cursor-pointer flex flex-col items-center justify-center space-y-1.5"
                >
                  <UploadCloud className="w-10 h-10 text-blue-600 mb-1" />
                  <p className="text-xs font-bold text-slate-800">
                    Upload Student Answer Sheets (PDF, JPG, JPEG, PNG)
                  </p>
                  <p className="text-[11px] text-slate-500">
                    Supports multi-page PDFs and multi-file supplementary sheets.
                  </p>
                  <span className="mt-2 inline-flex items-center gap-1 px-3 py-1 rounded-xl bg-blue-600 text-white text-xs font-semibold shadow-xs">
                    <Plus className="w-3.5 h-3.5" /> Browse Answer Sheets
                  </span>
                </label>
              </div>

              {/* Staged Answer Sheets List */}
              {uploadedSheets.length > 0 && (
                <div className="space-y-2">
                  <h4 className="text-xs font-bold text-slate-800">
                    Staged Answer Script Files ({uploadedSheets.length}):
                  </h4>
                  <div className="space-y-2">
                    {uploadedSheets.map((s, idx) => (
                      <div
                        key={idx}
                        className="flex items-center justify-between p-3 rounded-xl border border-slate-200 bg-white"
                      >
                        <div className="flex items-center gap-3">
                          {s.previewUrl ? (
                            <img
                              src={s.previewUrl}
                              alt="thumb"
                              className="w-10 h-10 object-cover rounded-lg border border-slate-200"
                            />
                          ) : (
                            <div className="w-10 h-10 rounded-lg bg-blue-50 text-blue-600 flex items-center justify-center font-bold text-xs">
                              PDF
                            </div>
                          )}
                          <div>
                            <p className="text-xs font-bold text-slate-900">{s.fileName}</p>
                            <p className="text-[11px] text-slate-400">{s.fileSize}</p>
                          </div>
                        </div>

                        <div className="flex items-center gap-2">
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                            <CheckCircle2 className="w-3 h-3" /> Validated
                          </span>
                          <button
                            type="button"
                            onClick={() => handleRemoveSheet(idx)}
                            className="p-1 rounded text-slate-400 hover:text-red-600 transition-colors"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Modal Footer Controls */}
        <div className="flex items-center justify-between pt-3 border-t border-slate-100 shrink-0">
          <div>
            {currentStep > 1 && (
              <button
                type="button"
                onClick={() => setCurrentStep((prev) => prev - 1)}
                className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700 transition-colors"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
                <span>Back</span>
              </button>
            )}
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-xs font-semibold rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700 transition-colors"
            >
              Cancel
            </button>

            {currentStep < 3 ? (
              <button
                type="button"
                onClick={() => setCurrentStep((prev) => prev + 1)}
                className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-xl bg-blue-600 hover:bg-blue-700 text-white shadow-xs transition-colors"
              >
                <span>Continue</span>
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            ) : (
              <button
                type="button"
                disabled={loading || uploadedSheets.length === 0}
                onClick={handleLaunchEvaluation}
                className="inline-flex items-center gap-2 px-5 py-2.5 text-xs font-bold rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 text-white shadow-md transition-all disabled:opacity-50"
              >
                <Sparkles className="w-4 h-4" />
                <span>{loading ? 'Processing OCR & Starting...' : 'Confirm & Launch Evaluation'}</span>
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default NewEvaluationWizardModal;
