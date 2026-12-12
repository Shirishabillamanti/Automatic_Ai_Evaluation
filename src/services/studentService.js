import {
  collection,
  query,
  where,
  getDocs,
  getDoc,
  doc,
} from 'firebase/firestore';
import { db, isFirebaseConfigured } from '../firebase/firebase';

const LOCAL_RESULTS_KEY = 'smarteval_results_db';

/**
 * Empty baseline - no default fake/seed results.
 * Results strictly appear only after a teacher evaluates and publishes an answer sheet.
 */
export const DEFAULT_RESULTS_SEED = [];

export const getLocalResults = () => {
  try {
    const raw = localStorage.getItem(LOCAL_RESULTS_KEY);
    if (!raw) {
      return [];
    }
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    // Clean out any legacy demo results
    const cleaned = parsed.filter((r) => !r.id?.startsWith('res_demo_'));
    if (cleaned.length !== parsed.length) {
      localStorage.setItem(LOCAL_RESULTS_KEY, JSON.stringify(cleaned));
    }
    return cleaned;
  } catch {
    return [];
  }
};

export const saveLocalResults = (results) => {
  try {
    localStorage.setItem(LOCAL_RESULTS_KEY, JSON.stringify(results));
  } catch (err) {
    console.error('[SmartEval] Local results storage error:', err);
  }
};

/**
 * Fetch published examination results for the authenticated student.
 * Real-time matching by student UID, roll number, or email.
 * Only returns records where status == 'published'.
 * @param {string} studentUid
 * @param {Object} studentProfile
 */
export const fetchStudentResults = async (studentUid, studentProfile = null) => {
  if (!studentUid && !studentProfile) return [];

  const uid = studentUid || studentProfile?.uid || '';
  const roll = (studentProfile?.rollNumber || studentProfile?.username || '').trim().toUpperCase();
  const email = (studentProfile?.email || '').trim().toLowerCase();

  const matchesStudent = (record) => {
    if (!record || record.status !== 'published') return false;
    if (uid && record.studentUid === uid) return true;
    if (roll && record.rollNumber && record.rollNumber.trim().toUpperCase() === roll) return true;
    if (email && record.studentEmail && record.studentEmail.trim().toLowerCase() === email) return true;
    return false;
  };

  const resultsMap = new Map();

  // 1. Gather local persistent evaluated results first
  const localResults = getLocalResults();
  localResults.forEach((r) => {
    if (matchesStudent(r)) {
      resultsMap.set(r.id || r.submissionId, r);
    }
  });

  // 2. LIVE FIRESTORE MODE (merge if available)
  if (isFirebaseConfigured && db) {
    try {
      const q = query(
        collection(db, 'results'),
        where('status', '==', 'published')
      );
      const snap = await getDocs(q);
      snap.forEach((docSnap) => {
        const data = { id: docSnap.id, ...docSnap.data() };
        if (matchesStudent(data)) {
          resultsMap.set(docSnap.id, data);
        }
      });
    } catch (err) {
      console.warn('[SmartEval] Firestore student results fetch note:', err.message);
    }
  }

  const combined = Array.from(resultsMap.values());
  // Strictly return only real evaluated and published results; never return dummy seed data.
  return combined.sort((a, b) => new Date(b.publishedAt || b.examDate || 0) - new Date(a.publishedAt || a.examDate || 0));
};

/**
 * Compute student dashboard statistics based exclusively on approved/published results.
 * @param {string} studentUid
 * @param {Object} studentProfile
 */
export const fetchStudentStats = async (studentUid, studentProfile = null) => {
  const defaultStats = {
    totalPublishedResults: 0,
    totalMarksObtained: 0,
    totalMaxMarks: 0,
    averagePercentage: 0,
    examsCompleted: 0,
    highestPercentage: 0,
  };

  if (!studentUid && !studentProfile) return defaultStats;

  const results = await fetchStudentResults(studentUid, studentProfile);

  if (!results || results.length === 0) {
    return defaultStats;
  }

  let totalObtained = 0;
  let totalMax = 0;
  let percentageSum = 0;
  let highest = 0;

  results.forEach((res) => {
    const obtained = Number(res.obtainedMarks) || 0;
    const max = Number(res.maximumMarks) || 100;
    const pct = Number(res.percentage) || Math.round((obtained / max) * 100);

    totalObtained += obtained;
    totalMax += max;
    percentageSum += pct;
    if (pct > highest) highest = pct;
  });

  const averagePercentage = Math.round(percentageSum / results.length);

  return {
    totalPublishedResults: results.length,
    totalMarksObtained: totalObtained,
    totalMaxMarks: totalMax,
    averagePercentage,
    examsCompleted: results.length,
    highestPercentage: highest,
  };
};

/**
 * Fetch a specific result's details ensuring student ownership.
 * @param {string} resultId
 * @param {string} studentUid
 * @param {Object} studentProfile
 */
export const fetchResultDetails = async (resultId, studentUid, studentProfile = null) => {
  if (!resultId) return null;

  const uid = studentUid || studentProfile?.uid || '';
  const roll = (studentProfile?.rollNumber || studentProfile?.username || '').trim().toUpperCase();
  const email = (studentProfile?.email || '').trim().toLowerCase();

  const isOwner = (data) => {
    if (!data || data.status !== 'published') return false;
    if (uid && data.studentUid === uid) return true;
    if (roll && data.rollNumber && data.rollNumber.trim().toUpperCase() === roll) return true;
    if (email && data.studentEmail && data.studentEmail.trim().toLowerCase() === email) return true;
    return false;
  };

  if (isFirebaseConfigured && db) {
    try {
      const docRef = doc(db, 'results', resultId);
      const docSnap = await getDoc(docRef);

      if (docSnap.exists()) {
        const data = { id: docSnap.id, ...docSnap.data() };
        if (isOwner(data)) {
          return data;
        }
      }
      return null;
    } catch (err) {
      console.warn('[SmartEval] Firestore result details error:', err.message);
    }
  }

  // Local fallback
  const localResults = getLocalResults();
  const record = localResults.find((r) => r.id === resultId && isOwner(r));
  return record || null;
};

/**
 * Compute performance breakdown by subject based strictly on published results.
 * @param {string} studentUid
 * @param {Object} studentProfile
 */
export const fetchStudentPerformance = async (studentUid, studentProfile = null) => {
  const results = await fetchStudentResults(studentUid, studentProfile);
  if (!results || results.length === 0) return { subjects: [], history: [] };

  const subjectMap = {};

  results.forEach((r) => {
    const subj = r.subject || 'General';
    const obtained = Number(r.obtainedMarks) || 0;
    const max = Number(r.maximumMarks) || 100;
    const pct = Number(r.percentage) || Math.round((obtained / max) * 100);

    if (!subjectMap[subj]) {
      subjectMap[subj] = {
        subject: subj,
        count: 0,
        totalPercentage: 0,
        totalObtained: 0,
        totalMax: 0,
      };
    }

    subjectMap[subj].count += 1;
    subjectMap[subj].totalPercentage += pct;
    subjectMap[subj].totalObtained += obtained;
    subjectMap[subj].totalMax += max;
  });

  const subjects = Object.values(subjectMap).map((s) => ({
    subject: s.subject,
    count: s.count,
    averagePercentage: Math.round(s.totalPercentage / s.count),
    totalObtained: s.totalObtained,
    totalMax: s.totalMax,
  }));

  const history = results.map((r) => ({
    id: r.id,
    title: r.examTitle,
    subject: r.subject,
    date: r.examDate,
    percentage: Number(r.percentage) || Math.round((Number(r.obtainedMarks) / Number(r.maximumMarks)) * 100),
    obtained: r.obtainedMarks,
    max: r.maximumMarks,
  }));

  return { subjects, history };
};

export default {
  fetchStudentResults,
  fetchStudentStats,
  fetchResultDetails,
  fetchStudentPerformance,
  getLocalResults,
  saveLocalResults,
  DEFAULT_RESULTS_SEED,
};
