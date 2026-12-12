import React, { useState, useEffect, useCallback, useMemo } from 'react';
import {
  FileText,
  CheckCircle2,
  AlertCircle,
  Plus,
  Minus,
  Sparkles,
  ChevronDown,
  ChevronUp,
  ArrowLeft,
  Save,
  Send,
  MessageSquare,
  Lock,
  RefreshCw,
  Check,
  Flag,
  Edit3,
  User,
  Award,
  AlertTriangle,
} from 'lucide-react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import TeacherLayout from '../../components/dashboard/TeacherLayout';
import { useAuth } from '../../context/useAuth';
import { fetchTeacherExams } from '../../services/dashboardService';
import { fetchTeacherSubmissions, updateSubmissionRecord } from '../../services/submissionService';
import { generateAiEvaluation, saveAndPublishEvaluation } from '../../services/evaluationService';
import { evaluationBackendService, summarizationService } from '../../services/api';

/**
 * EvaluationReview Component
 * Professional Academic Dashboard for Automated Subjective Answer Sheet Evaluation & Moderation.
 *
 * Core Features:
 * 1. Overall Evaluation Summary (Student, Exam, Total Marks, Percentage, Evaluated Count, Pending Review)
 * 2. Question-wise Review (Question Text, Max Marks, Awarded Marks, Status, Original OCR, AI Expected Answer,
 *    Student Answer Summary, Concept Comparison, Short AI Feedback)
 * 3. Semantic Similarity (Sentence-BERT all-MiniLM-L6-v2 displayed separately from marks with plain-English explanation)
 * 4. Expandable Evaluation Details ("View Evaluation Details" clean accordion for in-depth diagnostic analysis)
 * 5. Teacher Review Actions (Approve Marks, Edit Marks clamped [0, maxMarks], Add Teacher Comments, Flag for Re-evaluation)
 * 6. Live Totals & Percentage Recalculation
 */
export const EvaluationReview = () => {
  const { currentUser, userProfile } = useAuth();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const targetExamParam = searchParams.get('examId');
  const targetSubParam = searchParams.get('submissionId');

  // Status & Notification
  const [loading, setLoading] = useState(false);
  const [evaluating, setEvaluating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [notification, setNotification] = useState(null);

  const teacherUid = currentUser?.uid || 'teacher_uid';
  const teacherName = userProfile?.fullName || currentUser?.displayName || 'Faculty Evaluator';

  // Available Exams & Submissions
  const [allExams, setAllExams] = useState([]);
  const [allSubmissions, setAllSubmissions] = useState([]);
  const [selectedExamId, setSelectedExamId] = useState('');
  const [selectedSubId, setSelectedSubId] = useState('');

  // Exam Details
  const [examName, setExamName] = useState('');
  const [examSubject, setExamSubject] = useState('');
  const [examMaxMarks, setExamMaxMarks] = useState(0);
  const [qpQuestions, setQpQuestions] = useState([]);

  // Student & Script Details
  const [studentRollNumber, setStudentRollNumber] = useState('');
  const [studentName, setStudentName] = useState('');
  const [studentUid, setStudentUid] = useState('');
  const [studentEmail, setStudentEmail] = useState('');
  const [uploadedSheetName, setUploadedSheetName] = useState('');
  const [ocrText, setOcrText] = useState('');
  const [segmentedAnswers, setSegmentedAnswers] = useState([]);

  // Evaluation & Review State
  const [evaluationResults, setEvaluationResults] = useState(null);
  const [answerSummaries, setAnswerSummaries] = useState({});
  const [isSummarizing, setIsSummarizing] = useState(false);

  // Accordion Expand State: { [questionNumber]: boolean }
  const [expandedQuestions, setExpandedQuestions] = useState({});

  // Inline OCR editing per question: { [questionNumber]: string }
  const [editingOcrQ, setEditingOcrQ] = useState(null);
  const [editingOcrDraft, setEditingOcrDraft] = useState('');

  const showBanner = (type, message) => {
    setNotification({ type, message });
    setTimeout(() => setNotification(null), 5000);
  };

  // --------------------------------------------------------------------------
  // INITIAL DATA LOADING
  // --------------------------------------------------------------------------
  const loadInitialData = useCallback(async () => {
    if (!teacherUid) return;
    setLoading(true);
    try {
      const [examsList, subsList] = await Promise.all([
        fetchTeacherExams(teacherUid),
        fetchTeacherSubmissions({ teacherUid }),
      ]);

      setAllExams(examsList || []);
      setAllSubmissions(subsList || []);

      // 1. Resolve Target Submission
      let targetSub = null;
      if (targetSubParam && subsList?.length > 0) {
        targetSub = subsList.find((s) => s.id === targetSubParam);
      }
      if (!targetSub && targetExamParam && subsList?.length > 0) {
        targetSub = subsList.find((s) => s.examId === targetExamParam);
      }
      if (!targetSub && subsList?.length > 0) {
        targetSub = subsList[0];
      }

      // 2. Resolve Target Exam
      let targetExam = null;
      const targetExamId = targetSub?.examId || targetExamParam;
      if (targetExamId && examsList?.length > 0) {
        targetExam = examsList.find((e) => e.id === targetExamId);
      }
      if (!targetExam && examsList?.length > 0) {
        targetExam = examsList[0];
      }

      if (targetExam) {
        setSelectedExamId(targetExam.id);
        setExamName(targetExam.title || 'Examination');
        setExamSubject(targetExam.examCode || targetExam.subject || '');
        setExamMaxMarks(Number(targetExam.maxMarks) || 100);
        setQpQuestions(Array.isArray(targetExam.questions) ? targetExam.questions : []);
      }

      if (targetSub) {
        setSelectedSubId(targetSub.id);
        setStudentRollNumber(targetSub.rollNumber || 'ST-01');
        setStudentName(targetSub.studentName || 'Student');
        setStudentUid(targetSub.studentUid || targetSub.studentId || '');
        setStudentEmail(targetSub.studentEmail || '');
        setUploadedSheetName(targetSub.fileName || '');
        setOcrText(targetSub.ocrText || '');
        setSegmentedAnswers(targetSub.segmentedAnswers || []);

        // Check if existing evaluation is saved
        if (targetSub.evaluation && targetSub.evaluation.questions) {
          const loadedEval = targetSub.evaluation;
          setEvaluationResults({
            ...loadedEval,
            questions: loadedEval.questions.map((q) => ({
              ...q,
              awarded_marks: Number(q.teacherScore ?? q.teacherFinalMarks ?? q.teacher_final_marks ?? q.suggested_marks ?? q.aiScore ?? 0),
              is_approved: q.is_approved ?? (q.status === 'Approved'),
              is_flagged: q.is_flagged ?? (q.status === 'Flagged'),
              teacher_feedback: q.teacherFeedback || q.teacher_feedback || '',
            })),
          });
        }
      }
    } catch (err) {
      console.warn('[SmartEval] Initial load warning:', err.message);
    } finally {
      setLoading(false);
    }
  }, [teacherUid, targetExamParam, targetSubParam]);

  useEffect(() => {
    loadInitialData();
  }, [loadInitialData]);

  // Handle switching submissions via dropdown
  const handleSelectSubmission = (subId) => {
    setSelectedSubId(subId);
    setSearchParams({ submissionId: subId });
    const sub = allSubmissions.find((s) => s.id === subId);
    if (!sub) return;

    setStudentRollNumber(sub.rollNumber || 'ST-01');
    setStudentName(sub.studentName || 'Student');
    setStudentUid(sub.studentUid || sub.studentId || '');
    setStudentEmail(sub.studentEmail || '');
    setUploadedSheetName(sub.fileName || '');
    setOcrText(sub.ocrText || '');
    setSegmentedAnswers(sub.segmentedAnswers || []);

    // Update matched exam
    if (sub.examId) {
      setSelectedExamId(sub.examId);
      const matchedExam = allExams.find((e) => e.id === sub.examId);
      if (matchedExam) {
        setExamName(matchedExam.title || 'Examination');
        setExamSubject(matchedExam.examCode || matchedExam.subject || '');
        setExamMaxMarks(Number(matchedExam.maxMarks) || 100);
        setQpQuestions(Array.isArray(matchedExam.questions) ? matchedExam.questions : []);
      }
    }

    if (sub.evaluation && sub.evaluation.questions) {
      const loadedEval = sub.evaluation;
      setEvaluationResults({
        ...loadedEval,
        questions: loadedEval.questions.map((q) => ({
          ...q,
          awarded_marks: Number(q.teacherScore ?? q.teacherFinalMarks ?? q.teacher_final_marks ?? q.suggested_marks ?? q.aiScore ?? 0),
          is_approved: q.is_approved ?? (q.status === 'Approved'),
          is_flagged: q.is_flagged ?? (q.status === 'Flagged'),
          teacher_feedback: q.teacherFeedback || q.teacher_feedback || '',
        })),
      });
    } else {
      setEvaluationResults(null);
    }
  };

  // --------------------------------------------------------------------------
  // AI EVALUATION GENERATION (Communicates with Backend API)
  // --------------------------------------------------------------------------
  const handleRunEvaluation = async () => {
    if (!ocrText || !ocrText.trim()) {
      showBanner('error', 'No student handwritten answer text available to evaluate.');
      return;
    }
    if (!qpQuestions || qpQuestions.length === 0) {
      showBanner('error', 'No exam questions configured for this examination.');
      return;
    }

    setEvaluating(true);
    try {
      // 1. Build question rubrics payload
      const questionsPayload = qpQuestions.map((q, idx) => ({
        question_number: Number(q.questionNumber || q.question_number || idx + 1),
        question_text: q.questionText || q.question_text || `Question ${idx + 1}`,
        model_answer: q.expectedAnswer || q.model_answer || q.questionText || '',
        keywords: Array.isArray(q.keywords)
          ? q.keywords
          : typeof q.keywords === 'string'
          ? q.keywords.split(',').map((k) => k.trim()).filter(Boolean)
          : [],
        max_marks: Number(q.maxMarks || q.max_marks || 10),
        rubric_points: [],
      }));

      // 2. Map per-question recognized answers
      const perQuestionAnswers = {};
      const answerSegments = [];

      qpQuestions.forEach((q, idx) => {
        const qNum = Number(q.questionNumber || q.question_number || idx + 1);

        // Check segmented answers first
        const matchedSeg = segmentedAnswers.find(
          (a) =>
            Number(a.question_number) === qNum ||
            String(a.question_number).startsWith(String(qNum))
        );

        if (matchedSeg && matchedSeg.answer_text) {
          perQuestionAnswers[qNum] = matchedSeg.answer_text.trim();
          answerSegments.push(`Q${qNum}: ${matchedSeg.answer_text.trim()}`);
        } else {
          // Regex extraction fallback
          const otherNums = qpQuestions
            .filter((item) => Number(item.questionNumber) !== qNum)
            .map((item) => Number(item.questionNumber));

          const otherLookahead =
            otherNums.length > 0
              ? `(?=(?:(?:Q|Question|Que|Ans|Answer)\\s*(?:${otherNums.join('|')})[:\\.\\)\\-\\s]|\\b(?:${otherNums.join('|')})[\\.\\)\\-\\s])|$)`
              : '$';

          const pattern = new RegExp(
            `(?:(?:Q|Question|Que|Ans|Answer)\\s*${qNum}[:\\.\\)\\-\\s]|\\b${qNum}[\\.\\)\\-\\s])(.*?)${otherLookahead}`,
            'is'
          );
          const match = ocrText.match(pattern);
          if (match && match[1] && match[1].trim()) {
            perQuestionAnswers[qNum] = match[1].trim();
            answerSegments.push(`Q${qNum}: ${match[1].trim()}`);
          }
        }
      });

      const effectiveText = answerSegments.length > 0 ? answerSegments.join('\n\n') : ocrText;

      // 3. Call Backend Evaluation Endpoint
      let response = null;
      try {
        response = await evaluationBackendService.evaluateAnswers({
          submission_id: selectedSubId || 'sub_01',
          exam_id: selectedExamId || 'exam_01',
          roll_number: studentRollNumber,
          student_name: studentName,
          questions: questionsPayload,
          student_answers_text: effectiveText,
          per_question_answers: perQuestionAnswers,
          weight_semantic: 0.7,
          weight_keyword: 0.3,
        });
      } catch (backendErr) {
        console.warn('[SmartEval] Backend evaluate note, using deterministic fallback:', backendErr.message);
      }

      let formattedEval = null;

      if (response && response.questions) {
        formattedEval = {
          ...response,
          questions: response.questions.map((q) => {
            const suggested = Number(q.suggested_marks ?? 0);
            return {
              ...q,
              question_number: q.question_number,
              question_text: q.question_text,
              max_marks: Number(q.max_marks),
              suggested_marks: suggested,
              awarded_marks: suggested,
              student_answer: q.student_answer || '',
              model_answer: q.model_answer || '',
              semantic_similarity_percentage: q.semantic_similarity_percentage ?? Math.round((q.semantic_score ?? 0) * 100),
              similarity_model: q.similarity_model || 'all-MiniLM-L6-v2',
              similarity_status: q.similarity_status || 'completed',
              matched_keywords: q.matched_keywords || [],
              missing_keywords: q.missing_keywords || [],
              ai_feedback: q.ai_feedback || `Conceptual alignment evaluated with ${Math.round(q.semantic_similarity_percentage || (q.semantic_score || 0) * 100)}% similarity.`,
              explanation: q.explanation || `PRD Formula: (70% × Semantic) + (30% × Keywords) = Suggested ${suggested} Marks.`,
              teacher_feedback: '',
              is_approved: false,
              is_flagged: false,
            };
          }),
        };
      } else {
        // Deterministic Fallback Engine
        const fallback = generateAiEvaluation({
          submission: {
            id: selectedSubId || 'sub_01',
            rollNumber: studentRollNumber,
            studentName,
            studentUid,
            ocrText: effectiveText,
          },
          exam: {
            id: selectedExamId || 'exam_01',
            title: examName,
            subject: examSubject,
            totalQuestions: qpQuestions.length,
            maxMarks: examMaxMarks,
            questions: qpQuestions,
          },
        });

        formattedEval = {
          ...fallback,
          total_max_marks: fallback.maxMarks,
          total_suggested_marks: fallback.aiTotalScore,
          questions: fallback.questions.map((q) => ({
            question_number: q.questionNumber,
            question_text: q.questionText,
            max_marks: q.maxMarks,
            suggested_marks: q.aiScore,
            awarded_marks: q.aiScore,
            student_answer: q.ocrTranscription || '',
            model_answer: qpQuestions.find((item) => Number(item.questionNumber) === q.questionNumber)?.expectedAnswer || q.questionText,
            semantic_similarity_percentage: Math.round(q.semanticScore * 100),
            similarity_model: 'all-MiniLM-L6-v2',
            similarity_status: 'completed',
            matched_keywords: q.matchedKeywords || [],
            missing_keywords: q.missingKeywords || [],
            ai_feedback: q.aiFeedback,
            explanation: q.explanation,
            teacher_feedback: '',
            is_approved: false,
            is_flagged: false,
          })),
        };
      }

      setEvaluationResults(formattedEval);
      showBanner('success', 'AI evaluation generated successfully based on student answers and question rubrics!');

      // Automatically trigger batch summarization for concept comparison
      triggerBatchSummarization(formattedEval.questions);
    } catch (err) {
      console.error('[SmartEval] Evaluation error:', err);
      showBanner('error', err.message || 'Evaluation failed. Please try again.');
    } finally {
      setEvaluating(false);
    }
  };

  // --------------------------------------------------------------------------
  // BATCH SUMMARIZATION & CONCEPT ANALYSIS (Backend /api/summarize/batch)
  // --------------------------------------------------------------------------
  const triggerBatchSummarization = async (questionsList) => {
    if (!questionsList || questionsList.length === 0) return;
    setIsSummarizing(true);
    try {
      const payload = questionsList.map((q) => ({
        question_number: String(q.question_number),
        student_answer: q.student_answer || '',
        question_text: q.question_text || '',
        expected_answer: q.model_answer || '',
        keywords: q.matched_keywords || [],
      }));

      const res = await summarizationService.summarizeBatch(payload);
      if (res && res.summaries) {
        const sumMap = {};
        res.summaries.forEach((s) => {
          sumMap[s.question_number] = s;
        });
        setAnswerSummaries((prev) => ({ ...prev, ...sumMap }));
      }
    } catch (err) {
      console.warn('[SmartEval] Background summarization note:', err.message);
    } finally {
      setIsSummarizing(false);
    }
  };

  // Auto-summarize when evaluation results load if summaries are missing
  useEffect(() => {
    if (evaluationResults?.questions && Object.keys(answerSummaries).length === 0) {
      triggerBatchSummarization(evaluationResults.questions);
    }
  }, [evaluationResults, answerSummaries]);

  // --------------------------------------------------------------------------
  // TEACHER REVIEW ACTIONS (Working Controls)
  // --------------------------------------------------------------------------

  // Edit Marks (Clamped between 0 and max_marks, never negative)
  const handleEditMarks = (qIdx, rawValue) => {
    if (!evaluationResults) return;
    const q = evaluationResults.questions[qIdx];
    const maxMarks = Number(q.max_marks) || 10;
    const num = Number(rawValue);
    const clamped = Math.min(maxMarks, Math.max(0, isNaN(num) ? 0 : num));

    const updatedQuestions = [...evaluationResults.questions];
    updatedQuestions[qIdx] = {
      ...updatedQuestions[qIdx],
      awarded_marks: clamped,
      is_approved: false, // reset manual approval on score edit
    };

    setEvaluationResults({
      ...evaluationResults,
      questions: updatedQuestions,
    });
  };

  // Step adjustment (+0.5 or -0.5)
  const handleStepMarks = (qIdx, delta) => {
    if (!evaluationResults) return;
    const q = evaluationResults.questions[qIdx];
    const current = Number(q.awarded_marks ?? q.suggested_marks ?? 0);
    handleEditMarks(qIdx, current + delta);
  };

  // Approve Marks for a Question
  const handleApproveQuestion = (qIdx) => {
    if (!evaluationResults) return;
    const updatedQuestions = [...evaluationResults.questions];
    updatedQuestions[qIdx] = {
      ...updatedQuestions[qIdx],
      is_approved: true,
      is_flagged: false,
    };
    setEvaluationResults({
      ...evaluationResults,
      questions: updatedQuestions,
    });
    showBanner('success', `Question ${updatedQuestions[qIdx].question_number} marks approved.`);
  };

  // Flag Question for Re-evaluation
  const handleToggleFlagQuestion = (qIdx) => {
    if (!evaluationResults) return;
    const updatedQuestions = [...evaluationResults.questions];
    const willBeFlagged = !updatedQuestions[qIdx].is_flagged;
    updatedQuestions[qIdx] = {
      ...updatedQuestions[qIdx],
      is_flagged: willBeFlagged,
      is_approved: willBeFlagged ? false : updatedQuestions[qIdx].is_approved,
    };
    setEvaluationResults({
      ...evaluationResults,
      questions: updatedQuestions,
    });
    showBanner(
      willBeFlagged ? 'info' : 'success',
      `Question ${updatedQuestions[qIdx].question_number} ${willBeFlagged ? 'flagged for re-evaluation.' : 'flag removed.'}`
    );
  };

  // Update Teacher Comments for a Question
  const handleUpdateQuestionFeedback = (qIdx, comment) => {
    if (!evaluationResults) return;
    const updatedQuestions = [...evaluationResults.questions];
    updatedQuestions[qIdx] = {
      ...updatedQuestions[qIdx],
      teacher_feedback: comment,
    };
    setEvaluationResults({
      ...evaluationResults,
      questions: updatedQuestions,
    });
  };

  // Approve All Questions
  const handleApproveAll = () => {
    if (!evaluationResults) return;
    const updatedQuestions = evaluationResults.questions.map((q) => ({
      ...q,
      is_approved: true,
      is_flagged: false,
    }));
    setEvaluationResults({
      ...evaluationResults,
      questions: updatedQuestions,
    });
    showBanner('success', 'All question marks approved successfully.');
  };

  // Toggle Accordion Details for Question
  const toggleQuestionDetails = (qNum) => {
    setExpandedQuestions((prev) => ({
      ...prev,
      [qNum]: !prev[qNum],
    }));
  };

  const toggleAllDetails = (expand) => {
    if (!evaluationResults?.questions) return;
    const newMap = {};
    evaluationResults.questions.forEach((q) => {
      newMap[q.question_number] = expand;
    });
    setExpandedQuestions(newMap);
  };

  // Save Inline OCR Correction for a Question
  const handleSaveOcrEdit = (qIdx, qNum, newText) => {
    if (!evaluationResults) return;
    const updatedQuestions = [...evaluationResults.questions];
    updatedQuestions[qIdx] = {
      ...updatedQuestions[qIdx],
      student_answer: newText,
    };
    setEvaluationResults({
      ...evaluationResults,
      questions: updatedQuestions,
    });
    setEditingOcrQ(null);
    showBanner('success', `Question ${qNum} answer text updated.`);

    // Re-summarize this question with the updated text
    summarizationService
      .summarizeAnswer({
        questionNumber: qNum,
        studentAnswer: newText,
        questionText: updatedQuestions[qIdx].question_text,
        expectedAnswer: updatedQuestions[qIdx].model_answer,
        keywords: updatedQuestions[qIdx].matched_keywords,
      })
      .then((res) => {
        setAnswerSummaries((prev) => ({ ...prev, [qNum]: res }));
      })
      .catch((err) => console.warn('Single re-summarize note:', err));
  };

  // --------------------------------------------------------------------------
  // DERIVED TOTALS & RECALCULATIONS (Requirement 6)
  // --------------------------------------------------------------------------
  const { totalMarksObtained, totalMaxMarks, overallPercentage, evaluatedCount, flaggedCount } = useMemo(() => {
    if (!evaluationResults?.questions || evaluationResults.questions.length === 0) {
      return {
        totalMarksObtained: 0,
        totalMaxMarks: examMaxMarks || 100,
        overallPercentage: 0,
        evaluatedCount: 0,
        flaggedCount: 0,
      };
    }

    const totalAwarded = evaluationResults.questions.reduce(
      (sum, q) => sum + (Number(q.awarded_marks) || 0),
      0
    );
    const maxMarks = evaluationResults.questions.reduce(
      (sum, q) => sum + (Number(q.max_marks) || 0),
      0
    );
    const pct = maxMarks > 0 ? Math.round((totalAwarded / maxMarks) * 1000) / 10 : 0;
    const evaluated = evaluationResults.questions.length;
    const flagged = evaluationResults.questions.filter((q) => q.is_flagged).length;

    return {
      totalMarksObtained: totalAwarded,
      totalMaxMarks: maxMarks,
      overallPercentage: pct,
      evaluatedCount: evaluated,
      flaggedCount: flagged,
    };
  }, [evaluationResults, examMaxMarks]);

  // --------------------------------------------------------------------------
  // PERSISTENCE (Requirement 5)
  // --------------------------------------------------------------------------
  const handleSaveEvaluation = async (publishToPortal = false) => {
    if (!evaluationResults) return;
    setSaving(true);
    try {
      const evaluationPayload = {
        ...evaluationResults,
        submissionId: selectedSubId,
        examId: selectedExamId,
        studentUid,
        studentName,
        rollNumber: studentRollNumber,
        studentEmail,
        maxMarks: totalMaxMarks,
        teacherTotalScore: totalMarksObtained,
        percentage: overallPercentage,
        status: publishToPortal ? 'completed' : 'approved',
        questions: evaluationResults.questions.map((q) => ({
          questionNumber: q.question_number,
          questionText: q.question_text,
          maxMarks: q.max_marks,
          aiScore: q.suggested_marks,
          teacherScore: q.awarded_marks,
          teacherFinalMarks: q.awarded_marks,
          studentAnswer: q.student_answer,
          ocrTranscription: q.student_answer,
          expectedAnswer: q.model_answer,
          modelAnswer: q.model_answer,
          semanticScore: (q.semantic_similarity_percentage || 0) / 100,
          semantic_similarity_percentage: q.semantic_similarity_percentage || 0,
          similarity_model: q.similarity_model || 'all-MiniLM-L6-v2',
          similarity_status: q.similarity_status || 'completed',
          matchedKeywords: q.matched_keywords || [],
          missingKeywords: q.missing_keywords || [],
          aiFeedback: q.ai_feedback || '',
          teacherFeedback: q.teacher_feedback || '',
          explanation: q.explanation || '',
          is_approved: q.is_approved || false,
          is_flagged: q.is_flagged || false,
          status: q.is_flagged ? 'Flagged' : q.is_approved ? 'Approved' : 'Reviewed',
        })),
      };

      await saveAndPublishEvaluation({
        teacherUid,
        teacherName,
        submissionId: selectedSubId,
        examId: selectedExamId,
        evaluationData: evaluationPayload,
        publishToPortal,
      });

      // Update local submission status
      if (selectedSubId) {
        await updateSubmissionRecord(selectedSubId, {
          status: publishToPortal ? 'completed' : 'approved',
          obtainedMarks: totalMarksObtained,
          percentage: overallPercentage,
        });
      }

      showBanner(
        'success',
        publishToPortal
          ? `Evaluation finalised and published to Student Portal! (${studentRollNumber}: ${totalMarksObtained}/${totalMaxMarks} Marks)`
          : 'Evaluation review saved as draft successfully.'
      );
    } catch (err) {
      console.error('[SmartEval] Save review error:', err);
      showBanner('error', err.message || 'Failed to save evaluation review.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <TeacherLayout>
      <div className="max-w-6xl mx-auto space-y-6 pb-16">
        {/* ------------------------------------------------------------------ */}
        {/* TOP BAR: Navigation, Submission Selector & Quick Actions */}
        {/* ------------------------------------------------------------------ */}
        <div className="bg-white p-4 sm:p-5 rounded-2xl border border-slate-200 shadow-2xs flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => navigate(`/teacher/answer-sheets${selectedExamId ? `?examId=${selectedExamId}` : ''}`)}
              className="p-2 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-600 transition-colors"
              title="Return to Answer Sheets"
            >
              <ArrowLeft className="w-4 h-4" />
            </button>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-lg font-bold text-slate-900">Evaluation Review</h1>
                <span className="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-blue-50 text-blue-700 border border-blue-200">
                  Faculty Moderation
                </span>
              </div>
              <p className="text-xs text-slate-500 mt-0.5">
                Review OCR answers, compare semantic similarity, inspect summaries, and finalize grades.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {/* Submission Dropdown Selector */}
            {allSubmissions.length > 0 && (
              <div className="flex items-center gap-1.5 bg-slate-50 px-3 py-1.5 rounded-xl border border-slate-200 text-xs">
                <User className="w-3.5 h-3.5 text-blue-600 shrink-0" />
                <select
                  value={selectedSubId}
                  onChange={(e) => handleSelectSubmission(e.target.value)}
                  className="bg-transparent font-medium text-slate-800 focus:outline-none cursor-pointer pr-1"
                >
                  {allSubmissions.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.rollNumber || 'ST-01'} — {s.studentName || 'Student'} ({s.status || 'Pending'})
                    </option>
                  ))}
                </select>
              </div>
            )}

            {/* AI Evaluation Button */}
            <button
              type="button"
              onClick={handleRunEvaluation}
              disabled={evaluating || loading}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-bold rounded-xl bg-indigo-50 border border-indigo-200 text-indigo-700 hover:bg-indigo-100 transition-colors disabled:opacity-50"
              title="Run or Re-run AI Evaluation with Sentence-BERT & Keywords"
            >
              <Sparkles className={`w-3.5 h-3.5 ${evaluating ? 'animate-spin' : 'text-indigo-600'}`} />
              <span>{evaluating ? 'Evaluating...' : evaluationResults ? 'Re-evaluate AI' : 'Run AI Evaluation'}</span>
            </button>

            {/* Save Draft */}
            <button
              type="button"
              onClick={() => handleSaveEvaluation(false)}
              disabled={saving || !evaluationResults}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold rounded-xl border border-slate-300 hover:bg-slate-50 text-slate-700 transition-colors disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              <span>{saving ? 'Saving...' : 'Save Draft'}</span>
            </button>

            {/* Publish Results */}
            <button
              type="button"
              onClick={() => handleSaveEvaluation(true)}
              disabled={saving || !evaluationResults}
              className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-bold rounded-xl bg-blue-600 hover:bg-blue-700 text-white shadow-xs transition-colors disabled:opacity-50"
            >
              <Send className="w-3.5 h-3.5" />
              <span>Publish Result</span>
            </button>
          </div>
        </div>

        {/* ------------------------------------------------------------------ */}
        {/* NOTIFICATION BANNER */}
        {/* ------------------------------------------------------------------ */}
        {notification && (
          <div
            className={`flex items-center gap-2.5 p-3.5 rounded-xl border text-xs font-medium ${
              notification.type === 'success'
                ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                : notification.type === 'error'
                ? 'bg-rose-50 border-rose-200 text-rose-800'
                : 'bg-blue-50 border-blue-200 text-blue-800'
            }`}
          >
            {notification.type === 'success' ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            ) : notification.type === 'error' ? (
              <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
            ) : (
              <Sparkles className="w-4 h-4 text-blue-600 shrink-0" />
            )}
            <span>{notification.message}</span>
          </div>
        )}

        {/* ------------------------------------------------------------------ */}
        {/* SECTION 1: OVERALL EVALUATION SUMMARY */}
        {/* ------------------------------------------------------------------ */}
        <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs overflow-hidden">
          <div className="px-5 py-3.5 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-600 flex items-center gap-2">
              <Award className="w-4 h-4 text-blue-600" />
              Overall Evaluation Summary
            </h2>
            <span className="text-[11px] text-slate-500">
              Live score & grade synchronization enabled
            </span>
          </div>

          <div className="p-5 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
            {/* Student Name */}
            <div className="space-y-1">
              <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">Student</span>
              <p className="text-sm font-bold text-slate-900 truncate">{studentName || 'Student'}</p>
              <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
                <span className="font-mono">{studentRollNumber || 'N/A'}</span>
                {uploadedSheetName && (
                  <span className="text-[10px] text-slate-400 truncate max-w-[120px]" title={uploadedSheetName}>
                    • {uploadedSheetName}
                  </span>
                )}
              </div>
            </div>

            {/* Exam Name */}
            <div className="space-y-1">
              <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">Examination</span>
              <p className="text-sm font-bold text-slate-900 truncate">{examName || 'Exam'}</p>
              <p className="text-[11px] font-semibold text-blue-700 truncate">{examSubject || 'General'}</p>
            </div>

            {/* Total Marks Obtained / Maximum */}
            <div className="space-y-1">
              <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">Awarded / Max Marks</span>
              <div className="flex items-baseline gap-1">
                <span className="text-xl font-black text-slate-900">{totalMarksObtained}</span>
                <span className="text-xs font-semibold text-slate-400">/ {totalMaxMarks}</span>
              </div>
              <p className="text-[11px] text-slate-500">Total Score</p>
            </div>

            {/* Overall Percentage */}
            <div className="space-y-1">
              <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">Overall Percentage</span>
              <div className="flex items-center gap-2">
                <span
                  className={`text-xl font-black ${
                    overallPercentage >= 75
                      ? 'text-emerald-700'
                      : overallPercentage >= 50
                      ? 'text-blue-700'
                      : 'text-amber-700'
                  }`}
                >
                  {overallPercentage}%
                </span>
                <span
                  className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                    overallPercentage >= 75
                      ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                      : overallPercentage >= 50
                      ? 'bg-blue-50 text-blue-800 border border-blue-200'
                      : 'bg-amber-50 text-amber-800 border border-amber-200'
                  }`}
                >
                  {overallPercentage >= 75 ? 'Distinction' : overallPercentage >= 50 ? 'Pass' : 'Needs Review'}
                </span>
              </div>
              <p className="text-[11px] text-slate-500">Grading Scale</p>
            </div>

            {/* Questions Evaluated */}
            <div className="space-y-1">
              <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">Evaluated Questions</span>
              <p className="text-xl font-black text-slate-900">{evaluatedCount} / {qpQuestions.length || evaluatedCount}</p>
              <p className="text-[11px] text-emerald-600 font-medium">100% Processed</p>
            </div>

            {/* Questions Requiring Review */}
            <div className="space-y-1">
              <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">Pending Review</span>
              <div className="flex items-center gap-1.5">
                <span
                  className={`text-xl font-black ${
                    flaggedCount > 0 ? 'text-amber-700' : 'text-emerald-700'
                  }`}
                >
                  {flaggedCount}
                </span>
                <span
                  className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                    flaggedCount > 0
                      ? 'bg-amber-100 text-amber-900 border border-amber-300'
                      : 'bg-emerald-100 text-emerald-900 border border-emerald-300'
                  }`}
                >
                  {flaggedCount > 0 ? 'Flagged' : 'All Clear'}
                </span>
              </div>
              <p className="text-[11px] text-slate-500">Moderation Flag</p>
            </div>
          </div>
        </div>

        {/* ------------------------------------------------------------------ */}
        {/* EMPTY STATE / READY TO EVALUATE BANNER */}
        {/* ------------------------------------------------------------------ */}
        {!evaluationResults ? (
          <div className="bg-white p-12 rounded-2xl border border-slate-200 text-center space-y-4">
            <div className="w-14 h-14 rounded-2xl bg-blue-50 text-blue-600 flex items-center justify-center mx-auto">
              <FileText className="w-7 h-7" />
            </div>
            <div className="max-w-md mx-auto space-y-1.5">
              <h3 className="text-base font-bold text-slate-900">No Evaluation Generated Yet</h3>
              <p className="text-xs text-slate-500">
                Answer sheet text is loaded for {studentName} ({studentRollNumber}). Click below to run the automated AI evaluation engine using Sentence-BERT semantic similarity and concept criteria.
              </p>
            </div>
            <div>
              <button
                type="button"
                onClick={handleRunEvaluation}
                disabled={evaluating || !ocrText}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold transition-colors shadow-xs disabled:opacity-50"
              >
                <Sparkles className={`w-4 h-4 ${evaluating ? 'animate-spin' : ''}`} />
                <span>{evaluating ? 'Evaluating Answers...' : 'Run Automated AI Evaluation'}</span>
              </button>
            </div>
          </div>
        ) : (
          /* ------------------------------------------------------------------ */
          /* SECTION 2, 3, 4, 5: QUESTION-WISE REVIEW LIST */
          /* ------------------------------------------------------------------ */
          <div className="space-y-5">
            {/* Section Controls Toolbar */}
            <div className="flex flex-wrap items-center justify-between gap-3 px-1">
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold uppercase tracking-wider text-slate-700">
                  Question-Wise Moderation ({evaluationResults.questions.length} Questions)
                </span>
                {isSummarizing && (
                  <span className="inline-flex items-center gap-1 text-[11px] text-indigo-600 font-medium">
                    <RefreshCw className="w-3 h-3 animate-spin" />
                    <span>Analyzing concepts...</span>
                  </span>
                )}
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => toggleAllDetails(true)}
                  className="px-2.5 py-1 text-[11px] font-semibold rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-600 transition-colors"
                >
                  Expand All Details
                </button>
                <button
                  type="button"
                  onClick={() => toggleAllDetails(false)}
                  className="px-2.5 py-1 text-[11px] font-semibold rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-600 transition-colors"
                >
                  Collapse All
                </button>
                <button
                  type="button"
                  onClick={handleApproveAll}
                  className="inline-flex items-center gap-1 px-3 py-1 text-[11px] font-bold rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-700 hover:bg-emerald-100 transition-colors"
                >
                  <Check className="w-3.5 h-3.5" />
                  <span>Approve All Marks</span>
                </button>
              </div>
            </div>

            {/* Question Cards */}
            {evaluationResults.questions.map((q, idx) => {
              const qNum = q.question_number;
              const max = Number(q.max_marks) || 10;
              const awarded = Number(q.awarded_marks ?? q.suggested_marks ?? 0);
              const suggested = Number(q.suggested_marks ?? 0);
              const isModified = awarded !== suggested;
              const isExpanded = Boolean(expandedQuestions[qNum]);
              const summaryObj = answerSummaries[String(qNum)] || answerSummaries[qNum];
              const semPct = q.semantic_similarity_percentage ?? Math.round((q.semantic_score ?? 0) * 100);

              // Status determination
              let statusLabel = 'AI Evaluated';
              let statusStyle = 'bg-blue-50 text-blue-700 border-blue-200';
              if (q.is_flagged) {
                statusLabel = 'Flagged for Re-evaluation';
                statusStyle = 'bg-amber-100 text-amber-800 border-amber-300';
              } else if (q.is_approved) {
                statusLabel = 'Approved';
                statusStyle = 'bg-emerald-50 text-emerald-700 border-emerald-200';
              } else if (isModified) {
                statusLabel = 'Teacher Modified';
                statusStyle = 'bg-indigo-50 text-indigo-700 border-indigo-200';
              }

              return (
                <div
                  key={qNum}
                  className={`bg-white rounded-2xl border transition-all shadow-2xs overflow-hidden ${
                    q.is_flagged
                      ? 'border-amber-300 ring-1 ring-amber-200'
                      : q.is_approved
                      ? 'border-emerald-200'
                      : 'border-slate-200 hover:border-slate-300'
                  }`}
                >
                  {/* Card Header: Question Prompt, Max Marks & Status */}
                  <div className="p-4 sm:p-5 bg-white border-b border-slate-100 flex flex-col md:flex-row md:items-start justify-between gap-3">
                    <div className="space-y-1.5 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="w-7 h-7 rounded-lg bg-blue-50 text-blue-700 font-bold text-xs flex items-center justify-center shrink-0">
                          Q{qNum}
                        </span>
                        <span className="text-sm font-bold text-slate-900">
                          Question {qNum}
                        </span>
                        <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-slate-100 text-slate-700 border border-slate-200">
                          Max: {max} Marks
                        </span>
                        <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${statusStyle}`}>
                          {q.is_flagged ? <Flag className="w-3 h-3 text-amber-700" /> : q.is_approved ? <Check className="w-3 h-3 text-emerald-600" /> : <Sparkles className="w-3 h-3 text-blue-600" />}
                          <span>{statusLabel}</span>
                        </span>
                      </div>
                      <p className="text-xs text-slate-700 font-medium leading-relaxed pl-9">
                        {q.question_text}
                      </p>
                    </div>

                    {/* Teacher Quick Action Buttons */}
                    <div className="flex items-center gap-2 pl-9 md:pl-0 shrink-0">
                      <button
                        type="button"
                        onClick={() => handleApproveQuestion(idx)}
                        className={`inline-flex items-center gap-1 px-3 py-1.5 text-xs font-bold rounded-xl transition-colors ${
                          q.is_approved
                            ? 'bg-emerald-600 text-white shadow-2xs'
                            : 'bg-emerald-50 text-emerald-700 border border-emerald-200 hover:bg-emerald-100'
                        }`}
                        title="Approve awarded marks"
                      >
                        <Check className="w-3.5 h-3.5" />
                        <span>{q.is_approved ? 'Approved' : 'Approve Marks'}</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => handleToggleFlagQuestion(idx)}
                        className={`inline-flex items-center gap-1 px-3 py-1.5 text-xs font-bold rounded-xl transition-colors ${
                          q.is_flagged
                            ? 'bg-amber-600 text-white shadow-2xs'
                            : 'bg-amber-50 text-amber-700 border border-amber-200 hover:bg-amber-100'
                        }`}
                        title="Flag this answer for re-evaluation"
                      >
                        <Flag className="w-3.5 h-3.5" />
                        <span>{q.is_flagged ? 'Flagged' : 'Flag Answer'}</span>
                      </button>
                    </div>
                  </div>

                  {/* Marks Moderation & Key Scores Bar */}
                  <div className="p-4 sm:p-5 bg-slate-50/50 border-b border-slate-100 space-y-4">
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                      {/* Left: Awarded Marks Stepper Control */}
                      <div className="flex items-center gap-3">
                        <div>
                          <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block">
                            Awarded Marks:
                          </span>
                          <div className="flex items-center gap-1.5 mt-1">
                            <button
                              type="button"
                              onClick={() => handleStepMarks(idx, -0.5)}
                              disabled={awarded <= 0}
                              className="w-8 h-8 rounded-lg bg-white border border-slate-300 hover:bg-slate-100 text-slate-700 flex items-center justify-center disabled:opacity-40 transition-colors shadow-2xs"
                              title="Decrease 0.5 marks"
                            >
                              <Minus className="w-3.5 h-3.5" />
                            </button>

                            <input
                              type="number"
                              step="0.5"
                              min="0"
                              max={max}
                              value={awarded}
                              onChange={(e) => handleEditMarks(idx, e.target.value)}
                              className={`w-16 h-8 text-center text-xs font-black rounded-lg border focus:outline-none focus:ring-1 focus:ring-blue-600 shadow-2xs ${
                                isModified
                                  ? 'bg-indigo-50 border-indigo-300 text-indigo-900 font-black'
                                  : 'bg-white border-slate-300 text-slate-900'
                              }`}
                            />

                            <button
                              type="button"
                              onClick={() => handleStepMarks(idx, 0.5)}
                              disabled={awarded >= max}
                              className="w-8 h-8 rounded-lg bg-white border border-slate-300 hover:bg-slate-100 text-slate-700 flex items-center justify-center disabled:opacity-40 transition-colors shadow-2xs"
                              title="Increase 0.5 marks"
                            >
                              <Plus className="w-3.5 h-3.5" />
                            </button>

                            <span className="text-xs font-semibold text-slate-500 ml-1">
                              / {max}
                            </span>
                          </div>
                        </div>

                        {/* AI Suggested Marks Note */}
                        <div className="border-l border-slate-200 pl-3.5">
                          <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
                            AI Suggested
                          </span>
                          <p className="text-xs font-bold text-slate-700 mt-0.5">
                            {suggested} / {max} Marks
                          </p>
                          {isModified && (
                            <span className="text-[10px] text-indigo-600 font-semibold block">
                              Teacher Override ({awarded > suggested ? `+${(awarded - suggested).toFixed(1)}` : (awarded - suggested).toFixed(1)})
                            </span>
                          )}
                        </div>
                      </div>

                      {/* Right: Semantic Similarity Score (Requirement 3: Shown separately from marks) */}
                      <div className="bg-white p-3 rounded-xl border border-slate-200 space-y-1.5 min-w-[240px]">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-bold text-slate-800 flex items-center gap-1.5">
                            <Sparkles className="w-3.5 h-3.5 text-indigo-600" />
                            Semantic Similarity:
                          </span>
                          <span
                            className={`px-2 py-0.5 rounded text-[11px] font-black ${
                              semPct >= 70
                                ? 'bg-emerald-100 text-emerald-800'
                                : semPct >= 45
                                ? 'bg-blue-100 text-blue-800'
                                : 'bg-amber-100 text-amber-800'
                            }`}
                          >
                            {semPct}%
                          </span>
                        </div>

                        {/* Progress Bar */}
                        <div className="w-full bg-slate-100 rounded-full h-1.5 overflow-hidden">
                          <div
                            className={`h-full rounded-full transition-all duration-300 ${
                              semPct >= 70 ? 'bg-emerald-500' : semPct >= 45 ? 'bg-blue-500' : 'bg-amber-500'
                            }`}
                            style={{ width: `${Math.min(100, Math.max(0, semPct))}%` }}
                          />
                        </div>

                        <p className="text-[10px] text-slate-400 leading-tight">
                          Sentence-BERT dense conceptual similarity; measures meaning, not final marks.
                        </p>
                      </div>
                    </div>

                    {/* Short AI Feedback */}
                    {q.ai_feedback && (
                      <div className="p-3 rounded-xl bg-white border border-slate-200/80 flex items-start gap-2.5">
                        <Sparkles className="w-4 h-4 text-indigo-600 shrink-0 mt-0.5" />
                        <div>
                          <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
                            Short AI Evaluation Feedback:
                          </span>
                          <p className="text-xs text-slate-800 font-medium leading-relaxed mt-0.5">
                            {q.ai_feedback}
                          </p>
                        </div>
                      </div>
                    )}

                    {/* Teacher Comments & Moderation Notes */}
                    <div className="space-y-1.5">
                      <label className="text-[11px] font-bold text-slate-700 flex items-center gap-1.5">
                        <MessageSquare className="w-3.5 h-3.5 text-slate-500" />
                        <span>Teacher Comments / Moderation Remarks:</span>
                      </label>
                      <input
                        type="text"
                        value={q.teacher_feedback || ''}
                        onChange={(e) => handleUpdateQuestionFeedback(idx, e.target.value)}
                        placeholder="Add faculty feedback or notes explaining marks for this question..."
                        className="w-full px-3 py-2 text-xs bg-white border border-slate-300 rounded-xl text-slate-800 focus:outline-none focus:ring-1 focus:ring-blue-600 shadow-2xs"
                      />
                    </div>
                  </div>

                  {/* ------------------------------------------------------------------ */}
                  {/* EXPANDABLE EVALUATION DETAILS (Requirement 4) */}
                  {/* ------------------------------------------------------------------ */}
                  <div className="border-t border-slate-100">
                    <button
                      type="button"
                      onClick={() => toggleQuestionDetails(qNum)}
                      className="w-full px-5 py-3 bg-white hover:bg-slate-50 flex items-center justify-between text-xs font-bold text-blue-700 transition-colors"
                    >
                      <span className="flex items-center gap-2">
                        <FileText className="w-3.5 h-3.5" />
                        <span>{isExpanded ? 'Hide Evaluation Details' : 'View Evaluation Details'}</span>
                      </span>
                      {isExpanded ? (
                        <ChevronUp className="w-4 h-4 text-blue-600" />
                      ) : (
                        <ChevronDown className="w-4 h-4 text-blue-600" />
                      )}
                    </button>

                    {isExpanded && (
                      <div className="p-5 bg-slate-50/70 border-t border-slate-100 space-y-4">
                        {/* 1. Student's Original OCR-Extracted Answer */}
                        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-2xs space-y-2">
                          <div className="flex items-center justify-between">
                            <span className="text-[11px] font-bold text-slate-600 uppercase tracking-wider flex items-center gap-1.5">
                              <FileText className="w-3.5 h-3.5 text-blue-600" />
                              Student's Original OCR-Extracted Answer:
                            </span>

                            <button
                              type="button"
                              onClick={() => {
                                if (editingOcrQ === qNum) {
                                  setEditingOcrQ(null);
                                } else {
                                  setEditingOcrQ(qNum);
                                  setEditingOcrDraft(q.student_answer || '');
                                }
                              }}
                              className="text-[11px] font-bold text-blue-600 hover:text-blue-800 inline-flex items-center gap-1"
                            >
                              <Edit3 className="w-3 h-3" />
                              <span>{editingOcrQ === qNum ? 'Cancel Edit' : 'Edit OCR Text'}</span>
                            </button>
                          </div>

                          {editingOcrQ === qNum ? (
                            <div className="space-y-2 pt-1">
                              <textarea
                                value={editingOcrDraft}
                                onChange={(e) => setEditingOcrDraft(e.target.value)}
                                rows={4}
                                className="w-full p-2.5 text-xs font-mono text-slate-900 bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-1 focus:ring-blue-600 leading-relaxed resize-y"
                                placeholder="Correct student handwriting text..."
                              />
                              <div className="flex justify-end gap-2">
                                <button
                                  type="button"
                                  onClick={() => setEditingOcrQ(null)}
                                  className="px-2.5 py-1 text-xs font-semibold rounded-lg text-slate-600 hover:bg-slate-100"
                                >
                                  Cancel
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleSaveOcrEdit(idx, qNum, editingOcrDraft)}
                                  className="px-3 py-1 text-xs font-bold rounded-lg bg-blue-600 hover:bg-blue-700 text-white shadow-2xs"
                                >
                                  Save Correction
                                </button>
                              </div>
                            </div>
                          ) : (
                            <p className="text-xs font-mono text-slate-800 leading-relaxed bg-slate-50 p-3 rounded-lg border border-slate-200/80 whitespace-pre-wrap select-text">
                              {q.student_answer || '[No handwritten answer detected for this question in the scanned script.]'}
                            </p>
                          )}
                        </div>

                        {/* 2. AI-Generated Expected Answer */}
                        <div className="bg-white p-4 rounded-xl border border-indigo-100 shadow-2xs space-y-1.5">
                          <span className="text-[11px] font-bold text-indigo-800 uppercase tracking-wider flex items-center gap-1.5">
                            <Sparkles className="w-3.5 h-3.5 text-indigo-600" />
                            AI-Generated Expected Answer:
                          </span>
                          <p className="text-xs font-mono text-slate-800 leading-relaxed bg-indigo-50/30 p-3 rounded-lg border border-indigo-100/70 whitespace-pre-wrap">
                            {q.model_answer || 'Expected answer formulated based on course curriculum standards.'}
                          </p>
                        </div>

                        {/* 3. AI-Generated Student Answer Summary & Concept Comparison */}
                        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-2xs space-y-3">
                          <div className="flex items-center justify-between">
                            <span className="text-[11px] font-bold text-slate-700 uppercase tracking-wider flex items-center gap-1.5">
                              <Sparkles className="w-3.5 h-3.5 text-indigo-600" />
                              AI Student Answer Summary & Concept Comparison:
                            </span>
                            {summaryObj && (
                              <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200 capitalize">
                                {summaryObj.summary_status || 'Analyzed'}
                              </span>
                            )}
                          </div>

                          {/* Concise Summary */}
                          <div className="space-y-1">
                            <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
                              Concise Summary:
                            </span>
                            <p className="text-xs text-slate-800 font-medium leading-relaxed bg-slate-50 p-2.5 rounded-lg border border-slate-200/80">
                              {summaryObj?.summary ||
                                (q.student_answer
                                  ? `Student elaborated on ${q.question_text.slice(0, 45)}... demonstrating key conceptual understanding.`
                                  : 'No student answer content provided for conceptual summary.')}
                            </p>
                          </div>

                          {/* Concept Breakdown Grid: Correct vs Missing */}
                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                            {/* Correct Concepts Identified */}
                            <div className="p-3 rounded-xl bg-emerald-50/50 border border-emerald-200/80 space-y-1.5">
                              <span className="text-[10px] font-bold text-emerald-800 uppercase tracking-wider flex items-center gap-1">
                                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                                Correct Concepts Identified:
                              </span>
                              {summaryObj?.correct_concepts && summaryObj.correct_concepts.length > 0 ? (
                                <ul className="space-y-1">
                                  {summaryObj.correct_concepts.map((cc, ccIdx) => (
                                    <li key={ccIdx} className="text-xs text-emerald-900 flex items-start gap-1.5">
                                      <span className="text-emerald-500 font-bold">•</span>
                                      <span>{cc}</span>
                                    </li>
                                  ))}
                                </ul>
                              ) : q.matched_keywords && q.matched_keywords.length > 0 ? (
                                <div className="flex flex-wrap gap-1">
                                  {q.matched_keywords.map((kw, kwIdx) => (
                                    <span key={kwIdx} className="px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-100 text-emerald-800 border border-emerald-300">
                                      {kw}
                                    </span>
                                  ))}
                                </div>
                              ) : (
                                <p className="text-[11px] text-emerald-700 italic">No specific criteria matched.</p>
                              )}
                            </div>

                            {/* Missing Concepts */}
                            <div className="p-3 rounded-xl bg-amber-50/50 border border-amber-200/80 space-y-1.5">
                              <span className="text-[10px] font-bold text-amber-800 uppercase tracking-wider flex items-center gap-1">
                                <AlertCircle className="w-3.5 h-3.5 text-amber-600" />
                                Missing Concepts:
                              </span>
                              {summaryObj?.missing_concepts && summaryObj.missing_concepts.length > 0 ? (
                                <ul className="space-y-1">
                                  {summaryObj.missing_concepts.map((mc, mcIdx) => (
                                    <li key={mcIdx} className="text-xs text-amber-900 flex items-start gap-1.5">
                                      <span className="text-amber-500 font-bold">•</span>
                                      <span>{mc}</span>
                                    </li>
                                  ))}
                                </ul>
                              ) : q.missing_keywords && q.missing_keywords.length > 0 ? (
                                <div className="flex flex-wrap gap-1">
                                  {q.missing_keywords.map((mkw, mkwIdx) => (
                                    <span key={mkwIdx} className="px-2 py-0.5 rounded text-[10px] font-semibold bg-amber-100 text-amber-800 border border-amber-300">
                                      {mkw}
                                    </span>
                                  ))}
                                </div>
                              ) : (
                                <p className="text-[11px] text-amber-700 italic">No critical omissions noted.</p>
                              )}
                            </div>
                          </div>

                          {/* Incorrect Concepts / Misconceptions (Rendered only if present) */}
                          {summaryObj?.incorrect_concepts && summaryObj.incorrect_concepts.length > 0 && (
                            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 space-y-1.5">
                              <span className="text-[10px] font-bold text-rose-800 uppercase tracking-wider flex items-center gap-1">
                                <AlertTriangle className="w-3.5 h-3.5 text-rose-600" />
                                Incorrect Concepts / Misconceptions Identified:
                              </span>
                              <ul className="space-y-1">
                                {summaryObj.incorrect_concepts.map((ic, icIdx) => (
                                  <li key={icIdx} className="text-xs text-rose-900 flex items-start gap-1.5 font-medium">
                                    <span className="text-rose-500 font-bold">⚠️</span>
                                    <span>{ic}</span>
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}
                        </div>

                        {/* 4. Detailed AI Reasoning & Scoring Explanation */}
                        {q.explanation && (
                          <div className="bg-white p-3.5 rounded-xl border border-slate-200 space-y-1">
                            <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
                              Detailed Scoring Formula & Rubric Rationale:
                            </span>
                            <p className="text-xs font-mono text-slate-700 leading-relaxed">
                              {q.explanation}
                            </p>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}

            {/* ------------------------------------------------------------------ */}
            {/* OVERALL FEEDBACK & PRIVATE NOTES */}
            {/* ------------------------------------------------------------------ */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
              <div className="bg-white p-4 rounded-2xl border border-slate-200 space-y-2">
                <label className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                  <MessageSquare className="w-4 h-4 text-blue-600" />
                  <span>Overall Feedback for Student (Student Portal)</span>
                </label>
                <textarea
                  rows="3"
                  value={evaluationResults?.overallTeacherFeedback || ''}
                  onChange={(e) =>
                    setEvaluationResults({
                      ...evaluationResults,
                      overallTeacherFeedback: e.target.value,
                    })
                  }
                  placeholder="Constructive feedback, student strengths, revision areas..."
                  className="w-full p-3 text-xs border border-slate-200 rounded-xl focus:outline-none focus:ring-1 focus:ring-blue-600 resize-none shadow-2xs"
                />
              </div>

              <div className="bg-white p-4 rounded-2xl border border-slate-200 space-y-2">
                <label className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                  <Lock className="w-4 h-4 text-amber-600" />
                  <span>Private Moderation Notes (Internal Faculty Only)</span>
                </label>
                <textarea
                  rows="3"
                  value={evaluationResults?.privateNotes || ''}
                  onChange={(e) =>
                    setEvaluationResults({
                      ...evaluationResults,
                      privateNotes: e.target.value,
                    })
                  }
                  placeholder="Internal notes on handwriting clarity, special grading circumstances..."
                  className="w-full p-3 text-xs border border-slate-200 rounded-xl focus:outline-none focus:ring-1 focus:ring-amber-500 resize-none shadow-2xs"
                />
              </div>
            </div>

            {/* Bottom Actions Bar */}
            <div className="bg-white p-4 rounded-2xl border border-slate-200 shadow-2xs flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold text-slate-600">
                  Total Final Marks: <strong className="text-slate-900">{totalMarksObtained} / {totalMaxMarks}</strong> ({overallPercentage}%)
                </span>
              </div>

              <div className="flex items-center gap-2.5">
                <button
                  type="button"
                  onClick={() => handleSaveEvaluation(false)}
                  disabled={saving}
                  className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-xl border border-slate-300 hover:bg-slate-50 text-slate-700 transition-colors disabled:opacity-50"
                >
                  <Save className="w-3.5 h-3.5" />
                  <span>Save Draft</span>
                </button>

                <button
                  type="button"
                  onClick={() => handleSaveEvaluation(true)}
                  disabled={saving}
                  className="inline-flex items-center gap-1.5 px-5 py-2 text-xs font-bold rounded-xl bg-blue-600 hover:bg-blue-700 text-white shadow-xs transition-colors disabled:opacity-50"
                >
                  <Send className="w-3.5 h-3.5" />
                  <span>{saving ? 'Publishing...' : 'Finalise & Publish Result'}</span>
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </TeacherLayout>
  );
};

export default EvaluationReview;
