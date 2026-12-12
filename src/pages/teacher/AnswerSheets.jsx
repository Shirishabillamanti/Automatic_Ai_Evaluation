import React, { useState, useEffect, useCallback } from 'react';
import {
  UploadCloud,
  Layers,
  CheckCircle2,
  AlertCircle,
  Sparkles,
  RefreshCw,
  FileText,
  Plus,
  Trash2,
  Save,
} from 'lucide-react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import TeacherLayout from '../../components/dashboard/TeacherLayout';
import ExamSelector from '../../components/teacher/ExamSelector';
import DropzoneUploader from '../../components/teacher/DropzoneUploader';
import MultiPageStagingList from '../../components/teacher/MultiPageStagingList';
import SubmissionsTable from '../../components/teacher/SubmissionsTable';
import ScriptInspectionModal from '../../components/teacher/ScriptInspectionModal';
import { useAuth } from '../../context/useAuth';
import { fetchTeacherExams, updateExamRecord } from '../../services/dashboardService';
import { evaluationBackendService, ocrService } from '../../services/api';
import {
  fetchTeacherSubmissions,
  fetchRegisteredStudents,
  parseRollAndNameFromFilename,
  fileToPreviewUrl,
  ingestAnswerSheetsBatch,
  deleteSubmission,
  deleteAllSubmissions,
} from '../../services/submissionService';

export const AnswerSheets = () => {
  const { currentUser, userProfile } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const targetExamParam = searchParams.get('examId');

  // Active Tab: 'upload' | 'repository'
  const [activeTab, setActiveTab] = useState('upload');

  // Data states
  const [exams, setExams] = useState([]);
  const [selectedExamId, setSelectedExamId] = useState('');
  const [registeredStudents, setRegisteredStudents] = useState([]);
  const [submissions, setSubmissions] = useState([]);
  const [loadingExams, setLoadingExams] = useState(true);
  const [loadingSubmissions, setLoadingSubmissions] = useState(false);

  // Staging states
  const [stagedBooklets, setStagedBooklets] = useState([]);
  const [ingesting, setIngesting] = useState(false);
  const [notification, setNotification] = useState(null);

  // Modal inspection state
  const [inspectingSubmission, setInspectingSubmission] = useState(null);
  const [isModalOpen, setIsModalOpen] = useState(false);

  // Question Paper state for selected exam
  const [qpFileName, setQpFileName] = useState('');
  const [qpQuestions, setQpQuestions] = useState([]);
  const [qpRawText, setQpRawText] = useState('');
  const [qpMeta, setQpMeta] = useState({ pageCount: 0, ocrEngine: '', isScanned: false });
  const [qpParsing, setQpParsing] = useState(false);
  const [qpSaving, setQpSaving] = useState(false);

  const teacherUid = currentUser?.uid;
  const teacherName = userProfile?.fullName || currentUser?.displayName || 'Faculty Evaluator';

  // Refresh helper
  const refreshData = useCallback(async () => {
    if (!teacherUid) return;
    setLoadingSubmissions(true);
    try {
      const [examsList, studentsList, subsList] = await Promise.all([
        fetchTeacherExams(teacherUid),
        fetchRegisteredStudents(),
        fetchTeacherSubmissions({ teacherUid }),
      ]);
      setExams(examsList);
      setRegisteredStudents(studentsList);
      setSubmissions(subsList);
      if (examsList.length > 0) {
        const cur = examsList.find((e) => e.id === selectedExamId) || examsList[0];
        setSelectedExamId(cur.id);
        setQpFileName(cur.qpFileName || '');
        if (Array.isArray(cur.questions) && cur.questions.length > 0) {
          setQpQuestions(cur.questions);
        } else {
          setQpQuestions([]);
        }
      }
    } catch (err) {
      console.error('[SmartEval] Refresh error:', err);
    } finally {
      setLoadingSubmissions(false);
      setLoadingExams(false);
    }
  }, [teacherUid, selectedExamId]);

  useEffect(() => {
    let isSubscribed = true;

    const initData = async () => {
      if (!teacherUid) return;
      try {
        const [examsList, studentsList, subsList] = await Promise.all([
          fetchTeacherExams(teacherUid),
          fetchRegisteredStudents(),
          fetchTeacherSubmissions({ teacherUid }),
        ]);
        if (isSubscribed) {
          setExams(examsList);
          setRegisteredStudents(studentsList);
          setSubmissions(subsList);
          let initialExam = null;
          if (targetExamParam && examsList.some((e) => e.id === targetExamParam)) {
            initialExam = examsList.find((e) => e.id === targetExamParam);
          } else if (examsList.length > 0) {
            initialExam = examsList[0];
          }
          if (initialExam) {
            setSelectedExamId(initialExam.id);
            setQpFileName(initialExam.qpFileName || '');
            if (Array.isArray(initialExam.questions) && initialExam.questions.length > 0) {
              setQpQuestions(initialExam.questions);
            } else {
              setQpQuestions([]);
            }
          }
          setLoadingExams(false);
          setLoadingSubmissions(false);
        }
      } catch (err) {
        console.error('[SmartEval] Error initializing answer sheets data:', err);
        if (isSubscribed) {
          setLoadingExams(false);
          setLoadingSubmissions(false);
        }
      }
    };

    initData();
    return () => {
      isSubscribed = false;
    };
  }, [teacherUid, targetExamParam]);

  // Show transient banner
  const showNotice = (type, message) => {
    setNotification({ type, message });
    setTimeout(() => setNotification(null), 6000);
  };

  // Select target exam and sync question configuration
  const handleSelectExam = (examId) => {
    setSelectedExamId(examId);
    const target = exams.find((e) => e.id === examId);
    if (target) {
      setQpFileName(target.qpFileName || '');
      if (Array.isArray(target.questions) && target.questions.length > 0) {
        setQpQuestions(target.questions);
      } else {
        setQpQuestions([]);
      }
    }
  };

  // Question Paper Upload & Parsing
  const handleQpUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (!selectedExamId) {
      showNotice('error', 'Please select a target examination in Step 1 first before uploading its question paper.');
      if (e.target) e.target.value = '';
      return;
    }

    setQpFileName(file.name);
    setQpParsing(true);
    setQpRawText('');
    setQpMeta({ pageCount: 0, ocrEngine: '', isScanned: false });
    try {
      showNotice('info', `Analyzing ${file.name} and extracting questions...`);
      const res = await evaluationBackendService.parseQuestionPaper(file);
      if (res?.extracted_text || res?.raw_text_preview) {
        setQpRawText(res.extracted_text || res.raw_text_preview || '');
      }
      setQpMeta({
        pageCount: res?.page_count || 1,
        ocrEngine: res?.ocr_engine || '',
        isScanned: Boolean(res?.is_scanned),
      });

      if (res?.questions && res.questions.length > 0) {
        const parsedQ = res.questions.map((q, idx) => ({
          questionNumber: q.question_number || idx + 1,
          subQuestion: q.sub_question || '',
          section: q.section || '',
          questionText: q.question_text || `Question ${idx + 1}`,
          maxMarks: q.max_marks || 10,
          expectedAnswer: q.expected_answer || q.model_answer || '',
          modelAnswer: q.expected_answer || q.model_answer || '',
          keywords: q.keywords || [],
          rubricPoints: q.rubric_points || [],
        }));
        setQpQuestions(parsedQ);
        const sum = parsedQ.reduce((acc, q) => acc + Number(q.maxMarks || 0), 0);

        // Auto-save parsed questions to the exam document so they are committed immediately
        const targetExam = exams.find((e) => e.id === selectedExamId);
        try {
          await updateExamRecord({
            examId: selectedExamId,
            teacherId: teacherUid,
            teacherName,
            updates: {
              questions: parsedQ,
              qpFileName: file.name,
              totalQuestions: parsedQ.length,
              maxMarks: sum > 0 ? sum : (targetExam?.maxMarks || 100),
            },
          });
          await refreshData();
        } catch (syncErr) {
          console.warn('[SmartEval] Auto-sync question paper note:', syncErr.message);
        }

        showNotice(
          'success',
          `Successfully extracted and saved ${parsedQ.length} question(s) (${sum} Total Marks) from ${res?.page_count || 1} page(s)!`
        );
      } else {
        showNotice('error', `Could not extract any questions from ${file.name}. Review/edit the extracted text below or add questions manually.`);
      }
    } catch (err) {
      console.error('[SmartEval] Question paper parse error:', err);
      showNotice('error', err.message || 'Failed to parse question paper. Please verify file format.');
    } finally {
      setQpParsing(false);
      if (e.target) e.target.value = '';
    }
  };

  // Re-parse edited Question Paper OCR text
  const handleReParseQpText = async () => {
    if (!qpRawText.trim()) {
      showNotice('error', 'Extracted question paper text is empty.');
      return;
    }
    setQpParsing(true);
    try {
      const res = await evaluationBackendService.parseQuestionPaperText(qpRawText, qpFileName || 'edited_question_paper.txt');
      if (res?.questions && res.questions.length > 0) {
        const parsedQ = res.questions.map((q, idx) => ({
          questionNumber: q.question_number || idx + 1,
          subQuestion: q.sub_question || '',
          section: q.section || '',
          questionText: q.question_text || `Question ${idx + 1}`,
          maxMarks: q.max_marks || 10,
          expectedAnswer: q.expected_answer || q.model_answer || '',
          modelAnswer: q.expected_answer || q.model_answer || '',
          keywords: q.keywords || [],
          rubricPoints: q.rubric_points || [],
        }));
        setQpQuestions(parsedQ);
        const sum = parsedQ.reduce((acc, q) => acc + Number(q.maxMarks || 0), 0);
        showNotice('success', `Re-parsed ${parsedQ.length} question(s) (${sum} Total Marks) from edited text.`);
      } else {
        showNotice('error', 'No questions detected in edited text.');
      }
    } catch (err) {
      showNotice('error', err.message || 'Failed to re-parse question paper text.');
    } finally {
      setQpParsing(false);
    }
  };

  // Add Question Manually
  const handleAddQuestion = () => {
    const nextNum = qpQuestions.length + 1;
    setQpQuestions([
      ...qpQuestions,
      {
        questionNumber: nextNum,
        subQuestion: '',
        questionText: `Question ${nextNum}: Enter question text...`,
        maxMarks: 10,
      },
    ]);
  };

  // Delete Question
  const handleDeleteQuestion = (idx) => {
    setQpQuestions(qpQuestions.filter((_, i) => i !== idx));
  };

  // Delete entire Question Paper from selected exam
  const handleDeleteQuestionPaper = async () => {
    if (!selectedExamId) return;
    if (!window.confirm('Are you sure you want to delete the uploaded Question Paper and all its extracted questions for this exam?')) {
      return;
    }
    setQpSaving(true);
    try {
      await updateExamRecord({
        examId: selectedExamId,
        teacherId: teacherUid,
        teacherName,
        updates: {
          questions: [],
          qpFileName: '',
          totalQuestions: 0,
        },
      });
      setQpFileName('');
      setQpQuestions([]);
      setQpRawText('');
      setQpMeta({ pageCount: 0, ocrEngine: '', isScanned: false });
      await refreshData();
      showNotice('success', 'Question paper deleted from this exam.');
    } catch (err) {
      showNotice('error', err.message || 'Failed to delete question paper.');
    } finally {
      setQpSaving(false);
    }
  };

  // Update Question Field
  const handleUpdateQuestion = (idx, field, value) => {
    const updated = [...qpQuestions];
    updated[idx] = { ...updated[idx], [field]: value };
    setQpQuestions(updated);
  };

  // Save Questions to Exam
  const handleSaveQuestions = async () => {
    if (!selectedExamId) {
      showNotice('error', 'Please select an examination first.');
      return;
    }
    if (qpQuestions.length === 0) {
      showNotice('error', 'Please configure at least one question.');
      return;
    }
    const targetExam = exams.find((e) => e.id === selectedExamId);
    const sumMarks = qpQuestions.reduce((acc, q) => acc + Number(q.maxMarks || 0), 0);
    setQpSaving(true);
    try {
      await updateExamRecord({
        examId: selectedExamId,
        teacherId: teacherUid,
        teacherName,
        updates: {
          questions: qpQuestions,
          qpFileName,
          totalQuestions: qpQuestions.length,
          maxMarks: sumMarks > 0 ? sumMarks : (targetExam?.maxMarks || 100),
        },
      });
      showNotice('success', `Saved ${qpQuestions.length} questions (${sumMarks} Marks) to ${targetExam?.title || 'exam'}!`);
      await refreshData();
    } catch (err) {
      showNotice('error', err.message || 'Failed to save question paper.');
    } finally {
      setQpSaving(false);
    }
  };

  // Handle files selected in dropzone
  const handleFilesSelected = async (files) => {
    const newBooklets = [];

    for (let i = 0; i < files.length; i++) {
      const file = files[i];
      const { rollNumber, studentName } = parseRollAndNameFromFilename(file.name);
      const previewUrl = await fileToPreviewUrl(file);

      // Try matching registered student
      let matchedUid = '';
      let resolvedName = studentName;
      if (rollNumber) {
        const student = registeredStudents.find(
          (s) =>
            (s.rollNumber && s.rollNumber.toUpperCase() === rollNumber.toUpperCase()) ||
            (s.username && s.username.toUpperCase() === rollNumber.toUpperCase())
        );
        if (student) {
          matchedUid = student.uid;
          resolvedName = resolvedName || student.fullName;
        }
      }

      newBooklets.push({
        id: 'staged_' + Math.random().toString(36).substring(2, 9),
        fileName: file.name,
        fileSize: (file.size / (1024 * 1024)).toFixed(1) + ' MB',
        rollNumber: rollNumber || '',
        studentName: resolvedName || '',
        studentUid: matchedUid,
        ocrStatus: 'idle',
        uploadProgress: 0,
        ocrError: '',
        ocrText: '',
        ocrConfidence: 0,
        ocrEngine: '',
        ocrPages: [],
        ocrJobId: '',
        segmentedAnswers: [],
        pages: [
          {
            pageNumber: 1,
            fileName: file.name,
            fileSize: file.size,
            previewUrl,
            rotation: 0,
            contrastEnhanced: false,
            fileRef: file,
          },
        ],
        fileRef: file,
      });
    }

    setStagedBooklets((prev) => [...prev, ...newBooklets]);
    showNotice('success', `Added ${files.length} answer file(s) to pre-flight staging. Check roll numbers below.`);
  };

  // Update staged booklet fields
  const handleUpdateBooklet = (index, updates) => {
    setStagedBooklets((prev) => {
      const next = [...prev];
      next[index] = { ...next[index], ...updates };
      return next;
    });
  };

  // Remove booklet from staging
  const handleRemoveBooklet = (index) => {
    setStagedBooklets((prev) => prev.filter((_, idx) => idx !== index));
  };

  // Rotate a page in staging
  const handleRotatePage = (bIndex, pIndex) => {
    setStagedBooklets((prev) => {
      const next = [...prev];
      const booklet = { ...next[bIndex] };
      const pages = [...booklet.pages];
      pages[pIndex] = {
        ...pages[pIndex],
        rotation: ((pages[pIndex].rotation || 0) + 90) % 360,
      };
      booklet.pages = pages;
      next[bIndex] = booklet;
      return next;
    });
  };

  // Toggle contrast enhancement
  const handleToggleContrast = (bIndex, pIndex) => {
    setStagedBooklets((prev) => {
      const next = [...prev];
      const booklet = { ...next[bIndex] };
      const pages = [...booklet.pages];
      pages[pIndex] = {
        ...pages[pIndex],
        contrastEnhanced: !pages[pIndex].contrastEnhanced,
      };
      booklet.pages = pages;
      next[bIndex] = booklet;
      return next;
    });
  };

  // Run OCR for a single staged booklet (supports multi-page files & retry)
  const runOcrForBooklet = async (booklet, bIndex, examId) => {
    const fileList = (booklet.pages || [])
      .map((p) => p.fileRef)
      .filter(Boolean);
    const uploadTarget = fileList.length > 0 ? fileList : booklet.fileRef ? [booklet.fileRef] : [];

    if (uploadTarget.length === 0) {
      throw new Error('No source file attached to this booklet.');
    }

    handleUpdateBooklet(bIndex, {
      ocrStatus: 'uploading',
      uploadProgress: 5,
      ocrError: '',
    });

    try {
      const ocrRes = await ocrService.uploadAnswerSheet(
        uploadTarget.length === 1 ? uploadTarget[0] : uploadTarget,
        {
          rollNumber: booklet.rollNumber,
          studentName: booklet.studentName,
          examId,
          onUploadProgress: (evt) => {
            if (evt.total) {
              const pct = Math.min(99, Math.round((evt.loaded / evt.total) * 100));
              handleUpdateBooklet(bIndex, {
                uploadProgress: pct,
                ocrStatus: pct >= 99 ? 'processing' : 'uploading',
              });
            }
          },
        }
      );

      const extracted = (ocrRes?.extracted_text || '').trim();
      if (!extracted) {
        const errMsg = ocrRes?.message || 'OCR completed but no readable handwritten text was extracted.';
        handleUpdateBooklet(bIndex, {
          ocrStatus: 'failed',
          uploadProgress: 100,
          ocrError: errMsg,
          ocrPages: ocrRes?.pages || [],
          ocrEngine: ocrRes?.engine_used || '',
          ocrJobId: ocrRes?.job_id || '',
        });
        throw new Error(errMsg);
      }

      const updatedFields = {
        ocrStatus: 'completed',
        uploadProgress: 100,
        ocrError: '',
        ocrText: extracted,
        ocrConfidence: ocrRes.confidence || 90,
        ocrJobId: ocrRes.job_id || '',
        ocrEngine: ocrRes.engine_used || '',
        ocrPages: ocrRes.pages || [],
        segmentedAnswers: Array.isArray(ocrRes.answers) ? ocrRes.answers : [],
      };
      handleUpdateBooklet(bIndex, updatedFields);
      return { ...booklet, ...updatedFields };
    } catch (err) {
      const errMsg = err?.message || 'OCR processing failed.';
      handleUpdateBooklet(bIndex, {
        ocrStatus: 'failed',
        ocrError: errMsg,
      });
      throw err;
    }
  };

  const handleRetryOcr = async (bIndex) => {
    const booklet = stagedBooklets[bIndex];
    if (!booklet) return;
    try {
      showNotice('info', `Retrying OCR for ${booklet.fileName}...`);
      await runOcrForBooklet(booklet, bIndex, selectedExamId);
      showNotice('success', `OCR completed for ${booklet.fileName}!`);
    } catch (err) {
      showNotice('error', `OCR failed for ${booklet.fileName}: ${err.message}`);
    }
  };

  // Ingest all staged booklets with automated OCR recognition
  const handleIngestAll = async () => {
    if (!selectedExamId) {
      showNotice('error', 'Please select a target examination first.');
      return;
    }
    const targetExam = exams.find((e) => e.id === selectedExamId);
    if (!targetExam) {
      showNotice('error', 'Selected examination record not found.');
      return;
    }

    setIngesting(true);
    try {
      showNotice('info', `Uploading & running OCR on ${stagedBooklets.length} booklet(s)...`);

      const enrichedBooklets = [];
      const failedBooklets = [];

      for (let i = 0; i < stagedBooklets.length; i++) {
        const booklet = stagedBooklets[i];
        // If user already ran/edited OCR text, keep it without re-running OCR
        if (booklet.ocrStatus === 'completed' && booklet.ocrText?.trim()) {
          enrichedBooklets.push({
            ...booklet,
            fileUrl: booklet.pages?.[0]?.previewUrl || '',
          });
          continue;
        }
        try {
          const enriched = await runOcrForBooklet(booklet, i, targetExam.id);
          enrichedBooklets.push({
            ...enriched,
            fileUrl: booklet.pages?.[0]?.previewUrl || '',
          });
        } catch (ocrErr) {
          console.error('[SmartEval] OCR error during ingestion:', ocrErr.message);
          failedBooklets.push(`${booklet.fileName}: ${ocrErr.message}`);
        }
      }

      if (failedBooklets.length > 0 && enrichedBooklets.length === 0) {
        showNotice('error', `Ingestion failed — OCR could not extract text: ${failedBooklets[0]}`);
        return;
      }

      if (enrichedBooklets.length === 0) {
        showNotice('error', 'No valid booklets with extracted OCR text to ingest.');
        return;
      }

      const res = await ingestAnswerSheetsBatch({
        teacherId: teacherUid,
        teacherName,
        examId: targetExam.id,
        examTitle: targetExam.title,
        examCode: targetExam.examCode || targetExam.subject,
        booklets: enrichedBooklets,
      });

      const recognizedCount = enrichedBooklets.filter((b) => Boolean(b.ocrText)).length;
      if (failedBooklets.length > 0) {
        showNotice(
          'error',
          `Ingested ${res.count} booklet(s), but ${failedBooklets.length} failed OCR (${failedBooklets[0]}). You can retry failed booklets below.`
        );
        setStagedBooklets((prev) => prev.filter((b) => b.ocrStatus === 'failed'));
      } else {
        showNotice(
          'success',
          `Successfully ingested ${res.count} student answer booklets (${recognizedCount} with OCR text recognized)! Ready for AI Evaluation.`
        );
        setStagedBooklets([]);
        setActiveTab('repository');
      }
      await refreshData();
    } catch (err) {
      console.error('[SmartEval] Ingestion error:', err);
      showNotice('error', err.message || 'Failed to ingest answer sheets.');
    } finally {
      setIngesting(false);
    }
  };

  // Delete submission
  const handleDeleteSubmission = async (submissionId) => {
    if (!window.confirm('Are you sure you want to permanently delete this answer sheet submission?')) {
      return;
    }
    try {
      await deleteSubmission(submissionId, teacherUid, teacherName);
      showNotice('success', 'Answer sheet submission deleted.');
      await refreshData();
    } catch (err) {
      showNotice('error', err.message || 'Failed to delete submission.');
    }
  };

  // Delete all submissions
  const handleDeleteAllSubmissions = async () => {
    if (!window.confirm('Are you sure you want to permanently delete all uploaded answer sheets? This action cannot be undone.')) {
      return;
    }
    try {
      const res = await deleteAllSubmissions({ teacherUid, teacherName, examId: selectedExamId });
      showNotice('success', `All answer sheets removed (${res.count || 0} scripts).`);
      await refreshData();
    } catch (err) {
      showNotice('error', err.message || 'Failed to delete submissions.');
    }
  };

  // Inspect submission
  const handleInspect = (sub) => {
    setInspectingSubmission(sub);
    setIsModalOpen(true);
  };

  // Calculate quick stats
  const totalSubmissions = submissions.length;
  const pendingReviews = submissions.filter((s) => s.status === 'pending_review' || s.status === 'processing').length;
  const totalExamsActive = exams.length;

  return (
    <TeacherLayout>
      <div className="max-w-6xl mx-auto space-y-6">
        {/* Top Header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold text-slate-900">
              Answer Sheets Ingestion Engine
            </h1>
            <p className="text-xs text-slate-500 mt-0.5">
              Multi-page scan upload, student roll number auto-detection, pre-flight deskew validation, and OCR staging.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={refreshData}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700 text-xs font-semibold transition-colors shadow-2xs"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loadingSubmissions ? 'animate-spin' : ''}`} />
              <span>Sync</span>
            </button>

            <button
              onClick={() => navigate('/teacher/evaluation')}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold shadow-xs transition-colors"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>Go to AI Evaluation</span>
            </button>
          </div>
        </div>

        {/* Transient Notice Banner */}
        {notification && (
          <div
            className={`flex items-center gap-2.5 p-3.5 rounded-xl border text-xs font-medium animate-in fade-in duration-200 ${
              notification.type === 'success'
                ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                : 'bg-red-50 border-red-200 text-red-800'
            }`}
          >
            {notification.type === 'success' ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            ) : (
              <AlertCircle className="w-4 h-4 text-red-600 shrink-0" />
            )}
            <span>{notification.message}</span>
          </div>
        )}

        {/* Quick Metric Pills */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs">
            <p className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Total Ingested</p>
            <p className="text-2xl font-bold text-slate-900 mt-1">{totalSubmissions}</p>
            <span className="text-[10px] text-slate-400">Student booklets in database</span>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs">
            <p className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Ready for OCR Review</p>
            <p className="text-2xl font-bold text-amber-600 mt-1">{pendingReviews}</p>
            <span className="text-[10px] text-amber-600/80">Pending AI scoring pipeline</span>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs">
            <p className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Target Exams</p>
            <p className="text-2xl font-bold text-blue-600 mt-1">{totalExamsActive}</p>
            <span className="text-[10px] text-blue-600/80">Configured with rubrics</span>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="flex items-center gap-2 border-b border-slate-200 pb-1">
          <button
            type="button"
            onClick={() => setActiveTab('upload')}
            className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition-colors ${
              activeTab === 'upload'
                ? 'bg-blue-600 text-white shadow-xs'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
            }`}
          >
            <UploadCloud className="w-3.5 h-3.5" />
            <span>Upload & Ingest Scripts</span>
            {stagedBooklets.length > 0 && (
              <span className="px-1.5 py-0.5 rounded-full bg-white text-blue-700 text-[10px] font-bold">
                {stagedBooklets.length}
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={() => setActiveTab('repository')}
            className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition-colors ${
              activeTab === 'repository'
                ? 'bg-blue-600 text-white shadow-xs'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
            }`}
          >
            <Layers className="w-3.5 h-3.5" />
            <span>Submissions Repository ({totalSubmissions})</span>
          </button>
        </div>

        {/* Tab 1: Upload & Ingest Workflow */}
        {activeTab === 'upload' && (
          <div className="space-y-6">
            {/* Step 1: Target Exam Selection */}
            <ExamSelector
              exams={exams}
              selectedExamId={selectedExamId}
              onSelectExam={handleSelectExam}
              loading={loadingExams}
            />

            {/* Step 2: Question Paper Upload & Question Breakdown */}
            <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-xs space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-2 border-b border-slate-100">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="w-5 h-5 rounded-full bg-blue-100 text-blue-700 text-xs font-bold flex items-center justify-center">
                      2
                    </span>
                    <h3 className="text-xs font-bold text-slate-800 uppercase tracking-wider">
                      Upload Question Paper & Question Breakdown
                    </h3>
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Upload the Question Paper (PDF, DOCX, Images). Questions and maximum marks are extracted automatically for this exam.
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {(qpFileName || qpQuestions.length > 0) && (
                    <button
                      type="button"
                      onClick={handleDeleteQuestionPaper}
                      disabled={qpSaving}
                      className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold rounded-xl border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 transition-colors disabled:opacity-50"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      <span>Delete Question Paper</span>
                    </button>
                  )}

                  <button
                    type="button"
                    onClick={handleAddQuestion}
                    className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700 transition-colors"
                  >
                    <Plus className="w-3.5 h-3.5 text-blue-600" />
                    <span>Add Question</span>
                  </button>

                  <button
                    type="button"
                    onClick={handleSaveQuestions}
                    disabled={qpSaving || qpQuestions.length === 0}
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold rounded-xl bg-blue-600 hover:bg-blue-700 text-white shadow-2xs transition-colors disabled:opacity-50"
                  >
                    {qpSaving ? (
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <Save className="w-3.5 h-3.5" />
                    )}
                    <span>Save Question Paper</span>
                  </button>
                </div>
              </div>

              {/* Upload Dropzone for QP */}
              <div
                onClick={() => {
                  if (!selectedExamId) {
                    showNotice('error', 'Please select an examination in Step 1 first before uploading its question paper.');
                    return;
                  }
                  document.getElementById('as-qp-file-input')?.click();
                }}
                className={`p-5 rounded-xl border-2 border-dashed text-center transition-all cursor-pointer ${
                  !selectedExamId
                    ? 'border-slate-200 bg-slate-50/70 opacity-70'
                    : 'border-blue-300 bg-blue-50/30 hover:bg-blue-50/70 hover:border-blue-400'
                }`}
              >
                <input
                  type="file"
                  id="as-qp-file-input"
                  accept=".pdf,.docx,.doc,.jpg,.jpeg,.png,.webp,.txt"
                  onChange={handleQpUpload}
                  className="hidden"
                  disabled={!selectedExamId || qpParsing}
                />
                <div className="flex flex-col items-center">
                  {qpParsing ? (
                    <RefreshCw className="w-8 h-8 text-blue-600 animate-spin mb-1.5" />
                  ) : (
                    <UploadCloud className="w-8 h-8 text-blue-600 mb-1.5" />
                  )}
                  <p className="text-xs font-bold text-slate-800">
                    {qpFileName ? `Question Paper: ${qpFileName}` : 'Click or drag to Upload Question Paper (PDF, DOCX, Images, TXT)'}
                  </p>
                  <p className="text-[11px] text-slate-500 mt-0.5">
                    {qpParsing
                      ? 'Extracting questions, sub-questions, and marks...'
                      : !selectedExamId
                      ? '⚠️ Select an exam in Step 1 first to enable upload'
                      : 'Automatically extracts questions, sub-parts, and marks. Multi-page support.'}
                  </p>
                </div>
              </div>

              {/* Raw Question Paper OCR Text Preview & Correction */}
              {qpRawText && (
                <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/80 space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-xs font-bold text-slate-700">
                      <FileText className="w-3.5 h-3.5 text-blue-600" />
                      <span>Extracted Question Paper Text</span>
                      <span className="px-2 py-0.5 rounded bg-blue-100 text-blue-700 text-[10px] font-semibold">
                        {qpMeta.pageCount || 1} Page(s) · {qpMeta.ocrEngine || 'parsed'}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={handleReParseQpText}
                      disabled={qpParsing}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-900 text-white text-[11px] font-semibold transition-colors disabled:opacity-50"
                    >
                      <RefreshCw className={`w-3 h-3 ${qpParsing ? 'animate-spin' : ''}`} />
                      <span>Re-Parse Edited Text</span>
                    </button>
                  </div>
                  <textarea
                    rows="4"
                    value={qpRawText}
                    onChange={(e) => setQpRawText(e.target.value)}
                    className="w-full p-2.5 text-xs font-mono text-slate-800 border border-slate-200 rounded-lg bg-white focus:outline-none focus:ring-1 focus:ring-blue-600"
                    placeholder="Extracted question paper text..."
                  />
                </div>
              )}

              {/* Extracted Questions List */}
              {qpQuestions.length > 0 && (
                <div className="space-y-2.5 pt-1">
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-600 px-1">
                    <span className="flex items-center gap-1.5">
                      <FileText className="w-3.5 h-3.5 text-blue-600" />
                      <span>Extracted Question Breakdown ({qpQuestions.length} Questions)</span>
                    </span>
                    <span className="text-blue-700 font-bold">
                      Total Marks: {qpQuestions.reduce((acc, q) => acc + Number(q.maxMarks || 0), 0)}
                    </span>
                  </div>

                  <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                    {qpQuestions.map((q, idx) => (
                      <div key={idx} className="p-3 rounded-xl border border-slate-200 bg-slate-50/50 space-y-2">
                        <div className="flex items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className="px-2 py-0.5 rounded-md bg-blue-100 text-blue-800 text-[11px] font-bold">
                              Q{q.questionNumber}
                            </span>
                            <input
                              type="text"
                              placeholder="Sub-question (e.g. a, b)"
                              value={q.subQuestion || ''}
                              onChange={(e) => handleUpdateQuestion(idx, 'subQuestion', e.target.value)}
                              className="w-24 px-2 py-1 text-xs border border-slate-200 rounded-lg bg-white"
                            />
                            <span className="text-xs font-semibold text-slate-600">Max Marks:</span>
                            <input
                              type="number"
                              min="1"
                              value={q.maxMarks}
                              onChange={(e) => handleUpdateQuestion(idx, 'maxMarks', Number(e.target.value))}
                              className="w-16 px-2 py-1 text-xs font-bold text-center border border-slate-200 rounded-lg bg-white"
                            />
                          </div>

                          <button
                            type="button"
                            onClick={() => handleDeleteQuestion(idx)}
                            className="p-1 rounded text-slate-400 hover:text-rose-600"
                            title="Delete question"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>

                        <textarea
                          rows="2"
                          value={q.questionText}
                          onChange={(e) => handleUpdateQuestion(idx, 'questionText', e.target.value)}
                          placeholder="Enter question description..."
                          className="w-full p-2 text-xs font-medium text-slate-800 border border-slate-200 rounded-lg bg-white focus:outline-none focus:ring-1 focus:ring-blue-600 resize-none"
                        />
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Step 3: Dropzone Uploader */}
            <div className="space-y-2">
              <div className="flex items-center gap-2 px-1">
                <span className="w-5 h-5 rounded-full bg-blue-100 text-blue-700 text-xs font-bold flex items-center justify-center">
                  3
                </span>
                <h3 className="text-xs font-bold text-slate-800 uppercase tracking-wider">
                  Upload Student Answer Sheets
                </h3>
              </div>
              <DropzoneUploader
                onFilesSelected={handleFilesSelected}
                disabled={!selectedExamId || exams.length === 0}
              />
            </div>

            {/* Pre-Flight Staging & Roll Mapping (Rendered when sheets are staged) */}
            {stagedBooklets.length > 0 && (
              <MultiPageStagingList
                stagedBooklets={stagedBooklets}
                registeredStudents={registeredStudents}
                onUpdateBooklet={handleUpdateBooklet}
                onRemoveBooklet={handleRemoveBooklet}
                onRotatePage={handleRotatePage}
                onToggleContrast={handleToggleContrast}
                onRetryOcr={handleRetryOcr}
                onIngestAll={handleIngestAll}
                onClearAll={() => setStagedBooklets([])}
                ingesting={ingesting}
              />
            )}
          </div>
        )}

        {/* Tab 2: Submissions Repository */}
        {activeTab === 'repository' && (
          <div className="space-y-4">
            <SubmissionsTable
              submissions={submissions}
              exams={exams}
              loading={loadingSubmissions}
              onInspectSubmission={handleInspect}
              onDeleteSubmission={handleDeleteSubmission}
              onDeleteAllSubmissions={handleDeleteAllSubmissions}
            />
          </div>
        )}

        {/* Script Inspection Modal */}
        <ScriptInspectionModal
          submission={inspectingSubmission}
          isOpen={isModalOpen}
          onClose={() => {
            setIsModalOpen(false);
            setInspectingSubmission(null);
          }}
          onDelete={handleDeleteSubmission}
        />
      </div>
    </TeacherLayout>
  );
};

export default AnswerSheets;
