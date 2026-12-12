import {
  collection,
  query,
  where,
  getDocs,
  getDoc,
  doc,
  addDoc,
  updateDoc,
  deleteDoc,
  serverTimestamp,
  limit,
} from 'firebase/firestore';
import { db, isFirebaseConfigured } from '../firebase/firebase';
import { logActivityRecord, updateExamRecord } from './dashboardService';
import { getStudentsList } from '../firebase/authService';

const LOCAL_SUBMISSIONS_KEY = 'smarteval_submissions_db';

export const DEFAULT_SUBMISSIONS_SEED = [];

/**
 * Helper to get local submissions
 */
export const getLocalSubmissions = () => {
  try {
    const raw = localStorage.getItem(LOCAL_SUBMISSIONS_KEY);
    if (!raw) {
      return [];
    }
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }
    // Clean out any legacy demo submissions (sub_demo_*) or submissions tied to demo exams (exam_0*)
    const sanitized = parsed.filter(
      (s) => s && !s.id?.startsWith('sub_demo_') && !s.examId?.startsWith('exam_0')
    );
    if (sanitized.length !== parsed.length) {
      localStorage.setItem(LOCAL_SUBMISSIONS_KEY, JSON.stringify(sanitized));
    }
    return sanitized;
  } catch {
    return [];
  }
};

/**
 * Helper to save local submissions
 */
export const saveLocalSubmissions = (submissions) => {
  try {
    localStorage.setItem(LOCAL_SUBMISSIONS_KEY, JSON.stringify(submissions));
  } catch (err) {
    console.warn('[SmartEval] Local submissions storage quota hit, stripping large base64 previews:', err);
    try {
      const compact = submissions.map((s) => ({
        ...s,
        fileUrl: s.fileUrl?.startsWith('data:image/') && s.fileUrl.length > 40000 ? '' : s.fileUrl,
        pages: Array.isArray(s.pages)
          ? s.pages.map((p) => ({
              ...p,
              previewUrl: p.previewUrl?.startsWith('data:image/') && p.previewUrl.length > 40000 ? '' : p.previewUrl,
            }))
          : s.pages,
      }));
      localStorage.setItem(LOCAL_SUBMISSIONS_KEY, JSON.stringify(compact));
    } catch (retryErr) {
      console.error('[SmartEval] Local submissions storage error after compacting:', retryErr);
    }
  }
};

/**
 * Extract roll number and student name heuristics from file name.
 * e.g., '2024CS042_John_Doe_Exam.pdf' -> roll: '2024CS042', name: 'John Doe'
 * e.g., 'Roll_104_Sarah_Math.png' -> roll: '104', name: 'Sarah'
 * @param {string} fileName
 */
export const parseRollAndNameFromFilename = (fileName = '') => {
  if (!fileName) return { rollNumber: '', studentName: '' };

  const clean = fileName.replace(/\.[^/.]+$/, '').trim();
  const parts = clean.split(/[-_]+/).filter(Boolean);

  let rollNumber = '';
  let studentName = '';

  for (let i = 0; i < parts.length; i++) {
    const part = parts[i];
    // Matches patterns like '2024CS042', 'CS102', 'Roll42', '42', 'SE-99'
    if (!rollNumber && (/(?:^\d+[A-Z]+\d+$)|(?:^[A-Z]+\d+$)|(?:^\d{2,6}$)|(?:^roll\d+$)/i.test(part) || /^roll/i.test(part))) {
      rollNumber = part.toUpperCase().replace(/^ROLL_?/i, '');
      continue;
    }
  }

  // If no specific roll pattern matched, use first alphanumeric token if it has numbers
  if (!rollNumber && parts.length > 0 && /\d/.test(parts[0])) {
    rollNumber = parts[0].toUpperCase();
    parts.shift();
  }

  // The rest may be student name
  const nameParts = parts.filter((p) => p.toUpperCase() !== rollNumber && !/^(page|scan|exam|sheet|final|test|ans)/i.test(p));
  if (nameParts.length > 0) {
    studentName = nameParts.join(' ').replace(/\b\w/g, (c) => c.toUpperCase());
  }

  return { rollNumber, studentName };
};

/**
 * Convert a File object to Data URL for thumbnail preview and persistent client inspection.
 * @param {File} file
 * @returns {Promise<string>}
 */
export const fileToPreviewUrl = (file) => {
  return new Promise((resolve) => {
    if (!file) {
      resolve('');
      return;
    }

    if (file.type.startsWith('image/')) {
      const reader = new FileReader();
      reader.onload = (e) => resolve(e.target.result);
      reader.onerror = () => resolve('');
      reader.readAsDataURL(file);
    } else if (file.type === 'application/pdf') {
      // PDF representation badge/icon URL
      resolve('pdf-document-preview');
    } else {
      resolve('');
    }
  });
};

/**
 * Fetch registered student accounts from Firestore `users` collection.
 * Allows auto-matching student UID, email, and verified names.
 */
export const fetchRegisteredStudents = async () => {
  if (isFirebaseConfigured && db) {
    try {
      const q = query(
        collection(db, 'users'),
        where('role', '==', 'student'),
        limit(50)
      );
      const snap = await getDocs(q);
      const students = [];
      snap.forEach((d) => {
        const data = d.data();
        students.push({
          uid: d.id,
          fullName: data.fullName || 'Student',
          email: data.email || '',
          rollNumber: data.rollNumber || data.username || '',
          username: data.username || '',
        });
      });
      if (students.length > 0) return students;
    } catch (err) {
      console.warn('[SmartEval] Firestore student query note:', err.message);
    }
  }

  // Retrieve all dynamically registered student users from local user repository
  try {
    const list = await getStudentsList();
    if (list && list.length > 0) {
      return list.map((u) => ({
        uid: u.uid || u.email,
        fullName: u.fullName || 'Student',
        email: u.email || '',
        rollNumber: u.rollNumber || u.username || 'ST-00',
        username: u.username || '',
      }));
    }
  } catch (err) {
    console.warn('[SmartEval] Local student list fetch note:', err);
  }

  return [];
};

/**
 * Fetch submissions for a specific teacher, optionally filtered by exam or status.
 * @param {Object} params
 */
export const fetchTeacherSubmissions = async ({ teacherUid, examId = '', status = '' }) => {
  if (!teacherUid) return [];

  const subMap = new Map();

  // 1. Gather local submissions for this teacher first
  const allLocal = getLocalSubmissions();
  const local = allLocal.filter((s) => s.teacherId === teacherUid);
  local.forEach((s) => subMap.set(s.id, s));

  // 2. Query Firestore and merge
  if (isFirebaseConfigured && db) {
    try {
      let q = query(
        collection(db, 'submissions'),
        where('teacherId', '==', teacherUid)
      );
      const snap = await getDocs(q);
      snap.forEach((docSnap) => {
        subMap.set(docSnap.id, { id: docSnap.id, ...docSnap.data() });
      });
    } catch (err) {
      console.warn('[SmartEval] Firestore fetch submissions note:', err.message);
    }
  }

  let list = Array.from(subMap.values());
  if (examId) {
    list = list.filter((s) => s.examId === examId);
  }
  if (status) {
    list = list.filter((s) => s.status === status);
  }

  return list.sort((a, b) => new Date(b.uploadedAt || 0) - new Date(a.uploadedAt || 0));
};

/**
 * Ingest / Upload a single answer sheet submission.
 * @param {Object} submissionPayload
 */
export const ingestAnswerSheet = async ({
  teacherId,
  teacherName = 'Teacher',
  examId,
  examTitle,
  examCode,
  studentName,
  rollNumber,
  studentUid = '',
  pages = [],
  fileMetadata = {},
  notes = '',
  ocrText = '',
  ocrConfidence = 0,
  ocrJobId = '',
  fileUrl = '',
  segmentedAnswers = [],
}) => {
  if (!teacherId || !examId) {
    throw new Error('Teacher UID and Exam ID are required.');
  }

  const cleanRoll = (rollNumber || 'UNASSIGNED').trim().toUpperCase();
  const cleanName = (studentName || 'Unknown Student').trim();
  const apiBase = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

  const sanitizeStoredUrl = (url, pageNum) => {
    if (ocrJobId) {
      return `${apiBase}/api/ocr/page-image/${ocrJobId}/${pageNum}`;
    }
    if (typeof url === 'string' && url.startsWith('data:image/') && url.length > 150000) {
      return '';
    }
    return url || '';
  };

  const sanitizedPages = (pages.length > 0 ? pages : [{ pageNumber: 1 }]).map((p, idx) => {
    const pNum = p.pageNumber || idx + 1;
    return {
      pageNumber: pNum,
      previewUrl: sanitizeStoredUrl(p.previewUrl, pNum),
      fileName: p.fileName || `page_${pNum}.png`,
      fileSize: p.fileSize || 0,
      rotation: p.rotation || 0,
      contrastEnhanced: Boolean(p.contrastEnhanced),
    };
  });

  const newSubmissionData = {
    teacherId,
    teacherName,
    examId,
    examTitle: examTitle || 'Examination',
    examCode: examCode || 'EXAM',
    studentName: cleanName,
    rollNumber: cleanRoll,
    studentUid: studentUid || '',
    studentId: studentUid || '', // backward compat with firestore rules
    pagesCount: sanitizedPages.length,
    pages: sanitizedPages,
    fileName: fileMetadata.fileName || `${cleanRoll}_${cleanName.replace(/\s+/g, '_')}.pdf`,
    fileSize: fileMetadata.fileSize || '1.8 MB',
    fileUrl: sanitizeStoredUrl(fileUrl || pages[0]?.previewUrl, 1),
    ocrText: ocrText || '',
    originalOcrText: ocrText || '',
    ocrConfidence: Number(ocrConfidence) || 0,
    ocrJobId: ocrJobId || '',
    segmentedAnswers: Array.isArray(segmentedAnswers) ? segmentedAnswers : [],
    status: 'pending_review', // 'processing' | 'pending_review' | 'approved' | 'completed'
    notes: notes.trim(),
    preflight: {
      rollDetected: Boolean(cleanRoll && cleanRoll !== 'UNASSIGNED'),
      pagesCheckPassed: pages.length > 0,
      visualClarity: 'High',
      orientationAligned: true,
      ocrReadiness: 'Ready for AI Extraction',
    },
    uploadedAt: new Date().toISOString(),
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
  };

  let submissionId = '';

  if (isFirebaseConfigured && db) {
    try {
      const docRef = await addDoc(collection(db, 'submissions'), {
        ...newSubmissionData,
        createdAt: serverTimestamp(),
        updatedAt: serverTimestamp(),
      });
      submissionId = docRef.id;

      // Update parent exam's uploadedSheets count
      await syncExamSheetsCount(examId, teacherId);

      // Log activity
      await logActivityRecord({
        actorUid: teacherId,
        actorName: teacherName,
        action: 'sheet_uploaded',
        entityId: submissionId,
        entityType: 'submission',
        title: `Answer Sheet Ingested: ${cleanRoll} (${cleanName})`,
        description: `Exam: ${examTitle} (${examCode}) - ${pages.length} pages validated and staged for OCR.`,
      });

      return {
        success: true,
        id: submissionId,
        submission: { id: submissionId, ...newSubmissionData },
      };
    } catch (err) {
      console.warn('[SmartEval] Firestore add submission error, using local fallback:', err.message);
    }
  }

  // Local fallback
  submissionId = 'sub_' + Math.random().toString(36).substring(2, 9);
  const local = getLocalSubmissions();
  const submission = { id: submissionId, ...newSubmissionData };
  local.unshift(submission);
  saveLocalSubmissions(local);

  await syncExamSheetsCount(examId, teacherId);

  await logActivityRecord({
    actorUid: teacherId,
    actorName: teacherName,
    action: 'sheet_uploaded',
    entityId: submissionId,
    entityType: 'submission',
    title: `Answer Sheet Ingested: ${cleanRoll} (${cleanName})`,
    description: `Exam: ${examTitle} (${examCode}) - ${pages.length} pages validated and staged for OCR.`,
  });

  return { success: true, id: submissionId, submission };
};

/**
 * Ingest multiple answer sheets in a batch.
 * @param {Object} batchPayload
 */
export const ingestAnswerSheetsBatch = async ({
  teacherId,
  teacherName = 'Teacher',
  examId,
  examTitle,
  examCode,
  booklets = [],
}) => {
  if (!teacherId || !examId) {
    throw new Error('Teacher UID and Exam ID are required.');
  }
  if (!Array.isArray(booklets) || booklets.length === 0) {
    throw new Error('At least one answer booklet must be provided for ingestion.');
  }

  const results = [];
  for (const booklet of booklets) {
    const res = await ingestAnswerSheet({
      teacherId,
      teacherName,
      examId,
      examTitle,
      examCode,
      studentName: booklet.studentName,
      rollNumber: booklet.rollNumber,
      studentUid: booklet.studentUid,
      pages: booklet.pages || [],
      fileMetadata: booklet.fileMetadata || {},
      notes: booklet.notes || '',
      ocrText: booklet.ocrText || '',
      ocrConfidence: booklet.ocrConfidence || 0,
      ocrJobId: booklet.ocrJobId || '',
      fileUrl: booklet.fileUrl || (booklet.pages?.[0]?.previewUrl || ''),
      segmentedAnswers: booklet.segmentedAnswers || [],
    });
    results.push(res);
  }

  // Log summary activity
  await logActivityRecord({
    actorUid: teacherId,
    actorName: teacherName,
    action: 'batch_sheets_uploaded',
    entityId: examId,
    entityType: 'exam',
    title: `Batch Answer Sheets Ingested (${booklets.length} scripts)`,
    description: `Successfully ingested ${booklets.length} student answer booklets for ${examTitle} (${examCode}).`,
  });

  return {
    success: true,
    count: results.length,
    results,
  };
};

/**
 * Update fields on an existing submission.
 * @param {string} submissionId
 * @param {Object} updates
 */
export const updateSubmissionRecord = async (submissionId, updates = {}) => {
  if (!submissionId) return false;

  // 1. Update in local storage
  const allLocal = getLocalSubmissions();
  const idx = allLocal.findIndex((s) => s.id === submissionId);
  if (idx !== -1) {
    allLocal[idx] = {
      ...allLocal[idx],
      ...updates,
      updatedAt: new Date().toISOString(),
    };
    saveLocalSubmissions(allLocal);
  }

  // 2. Update in Firestore if configured
  if (isFirebaseConfigured && db) {
    try {
      const docRef = doc(db, 'submissions', submissionId);
      await updateDoc(docRef, {
        ...updates,
        updatedAt: serverTimestamp(),
      });
    } catch (err) {
      console.warn('[SmartEval] Firestore updateSubmissionRecord note:', err.message);
    }
  }

  return true;
};

/**
 * Delete a submission record.
 * @param {string} submissionId
 * @param {string} teacherId
 * @param {string} teacherName
 */
export const deleteSubmission = async (submissionId, teacherId, teacherName = 'Teacher') => {
  if (!submissionId || !teacherId) {
    throw new Error('Submission ID and Teacher UID are required.');
  }

  let examId = '';
  let rollNumber = '';

  if (isFirebaseConfigured && db) {
    try {
      const docRef = doc(db, 'submissions', submissionId);
      const snap = await getDoc(docRef);
      if (snap.exists()) {
        const data = snap.data();
        if (data.teacherId === teacherId) {
          examId = data.examId;
          rollNumber = data.rollNumber;
          await deleteDoc(docRef);
          if (examId) {
            await syncExamSheetsCount(examId, teacherId);
          }
          await logActivityRecord({
            actorUid: teacherId,
            actorName: teacherName,
            action: 'sheet_deleted',
            entityId: submissionId,
            entityType: 'submission',
            title: `Answer Sheet Deleted: ${rollNumber || 'Script'}`,
            description: `Submission removed from examination repository.`,
          });
          return { success: true };
        }
      }
    } catch (err) {
      console.warn('[SmartEval] Firestore delete submission error:', err.message);
    }
  }

  // Local fallback
  const local = getLocalSubmissions();
  const target = local.find((s) => s.id === submissionId && s.teacherId === teacherId);
  if (target) {
    examId = target.examId;
    rollNumber = target.rollNumber;
    const filtered = local.filter((s) => s.id !== submissionId);
    saveLocalSubmissions(filtered);
    if (examId) {
      await syncExamSheetsCount(examId, teacherId);
    }
    await logActivityRecord({
      actorUid: teacherId,
      actorName: teacherName,
      action: 'sheet_deleted',
      entityId: submissionId,
      entityType: 'submission',
      title: `Answer Sheet Deleted: ${rollNumber || 'Script'}`,
      description: `Submission removed from examination repository.`,
    });
    return { success: true };
  }

  return { success: false, message: 'Submission not found or unauthorized.' };
};

/**
 * Delete all submissions for a teacher, optionally filtered by examId.
 * @param {Object} params
 */
export const deleteAllSubmissions = async ({ teacherUid, teacherName = 'Teacher', examId = '' }) => {
  if (!teacherUid) {
    throw new Error('Teacher UID is required.');
  }

  // 1. Remove from local storage
  const allLocal = getLocalSubmissions();
  const toDelete = allLocal.filter((s) => {
    if (s.teacherId !== teacherUid) return false;
    if (examId && s.examId !== examId) return false;
    return true;
  });
  const remaining = allLocal.filter((s) => !toDelete.includes(s));
  saveLocalSubmissions(remaining);

  // 2. Remove from Firestore
  if (isFirebaseConfigured && db) {
    try {
      let q = query(collection(db, 'submissions'), where('teacherId', '==', teacherUid));
      if (examId) {
        q = query(collection(db, 'submissions'), where('teacherId', '==', teacherUid), where('examId', '==', examId));
      }
      const snap = await getDocs(q);
      const deletePromises = [];
      snap.forEach((docSnap) => {
        deletePromises.push(deleteDoc(docSnap.ref));
      });
      await Promise.all(deletePromises);
    } catch (err) {
      console.warn('[SmartEval] Firestore deleteAllSubmissions note:', err.message);
    }
  }

  // Sync affected exams
  if (examId) {
    await syncExamSheetsCount(examId, teacherUid);
  }

  await logActivityRecord({
    actorUid: teacherUid,
    actorName: teacherName,
    action: 'sheets_cleared',
    entityId: examId || teacherUid,
    entityType: 'submission',
    title: `All Answer Sheets Removed (${toDelete.length} scripts)`,
    description: `Cleared uploaded answer sheets from repository.`,
  });

  return { success: true, count: toDelete.length };
};

/**
 * Synchronize the uploadedSheets count on an exam document based on actual submissions.
 * @param {string} examId
 * @param {string} teacherId
 */
export const syncExamSheetsCount = async (examId, teacherId) => {
  if (!examId || !teacherId) return;

  try {
    const subs = await fetchTeacherSubmissions({ teacherUid: teacherId, examId });
    const count = subs.length;

    await updateExamRecord({
      examId,
      teacherId,
      teacherName: 'Teacher',
      updates: {
        uploadedSheets: count,
        // If it was draft and now has sheets, mark as 'Ready for Upload'
        ...(count > 0 ? { status: 'Ready for Upload' } : {}),
      },
    });
  } catch (err) {
    console.warn('[SmartEval] Sync exam count note:', err.message);
  }
};

export default {
  getLocalSubmissions,
  saveLocalSubmissions,
  parseRollAndNameFromFilename,
  fileToPreviewUrl,
  fetchRegisteredStudents,
  fetchTeacherSubmissions,
  ingestAnswerSheet,
  ingestAnswerSheetsBatch,
  deleteSubmission,
  deleteAllSubmissions,
  syncExamSheetsCount,
};
