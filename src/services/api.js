import axios from 'axios';

/**
 * Axios instance configured for FastAPI backend integration.
 * Base URL defaults to localhost:8000, or can be overridden via VITE_API_BASE_URL.
 */
const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000',
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 25000,
});

// Request interceptor to attach JWT token to headers if present
api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('smarteval_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response interceptor to handle unified error messages & 401 unauthenticated responses
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('smarteval_token');
      localStorage.removeItem('smarteval_user');
    }
    const message =
      error.response?.data?.detail ||
      error.response?.data?.message ||
      error.message ||
      'An unexpected error occurred';
    return Promise.reject(new Error(message));
  }
);

/**
 * OCR Service Client communicating with FastAPI /api/ocr endpoints
 */
export const ocrService = {
  async checkHealth() {
    return api.get('/api/health');
  },

  async uploadAnswerSheet(fileOrFiles, { rollNumber = '', studentName = '', examId = '', provider = '', onUploadProgress = null } = {}) {
    const formData = new FormData();
    if (Array.isArray(fileOrFiles)) {
      fileOrFiles.forEach((f) => {
        if (f) formData.append('files', f);
      });
    } else if (fileOrFiles) {
      formData.append('file', fileOrFiles);
    }
    if (rollNumber) formData.append('roll_number', rollNumber);
    if (studentName) formData.append('student_name', studentName);
    if (examId) formData.append('exam_id', examId);
    if (provider) formData.append('provider', provider);

    const res = await api.post('/api/ocr/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 300000,
      ...(onUploadProgress ? { onUploadProgress } : {}),
    });
    return res.data;
  },

  async extractText(file) {
    const formData = new FormData();
    formData.append('file', file);
    const res = await api.post('/api/ocr/extract', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 300000,
    });
    return res.data;
  },

  async processOcr(jobId) {
    const formData = new FormData();
    formData.append('job_id', jobId);
    const res = await api.post('/api/ocr/process', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 300000,
    });
    return res.data;
  },

  async getStatus(jobId) {
    const res = await api.get(`/api/ocr/status/${jobId}`);
    return res.data;
  },

  async getResult(jobId) {
    const res = await api.get(`/api/ocr/result/${jobId}`);
    return res.data;
  },

  async getProviders() {
    const res = await api.get('/api/ocr/providers');
    return res.data;
  },

  async saveCorrection(jobId, { pageNumber, correctedText, teacherUid = 'teacher', teacherName = 'Teacher' }) {
    const res = await api.put(`/api/ocr/correct/${jobId}`, {
      page_number: pageNumber,
      corrected_text: correctedText,
      teacher_uid: teacherUid,
      teacher_name: teacherName,
    });
    return res.data;
  },

  async saveAnswerCorrection(jobId, { questionNumber, correctedAnswerText, teacherUid = 'teacher', teacherName = 'Teacher' }) {
    const res = await api.put(`/api/ocr/correct-answer/${jobId}`, {
      question_number: questionNumber,
      corrected_answer_text: correctedAnswerText,
      teacher_uid: teacherUid,
      teacher_name: teacherName,
    });
    return res.data;
  },

  getPageImageUrl(jobId, pageNum, variant = null) {
    const base = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
    if (variant && variant !== 'original') {
      return `${base}/api/ocr/page-image/${jobId}/${pageNum}?variant=${variant}`;
    }
    return `${base}/api/ocr/page-image/${jobId}/${pageNum}`;
  },

  async reprocessPageVariant(jobId, pageNum, variant = 'clahe', psm = 6) {
    const formData = new FormData();
    formData.append('variant', variant);
    formData.append('psm', psm.toString());
    const res = await api.post(`/api/ocr/reprocess/${jobId}/${pageNum}`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 180000,
    });
    return res.data;
  },
};

/**
 * Evaluation Service Client communicating with FastAPI /api/evaluation endpoints
 */
export const evaluationBackendService = {
  async parseQuestionPaper(file) {
    const formData = new FormData();
    formData.append('file', file);
    const res = await api.post('/api/evaluation/parse-question-paper', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 180000,
    });
    return res.data;
  },

  async parseQuestionPaperText(extractedText, filename = 'edited_question_paper.txt') {
    const res = await api.post('/api/evaluation/parse-question-paper-text', {
      extracted_text: extractedText,
      filename,
    });
    return res.data;
  },

  async parseRubric(file) {
    const formData = new FormData();
    formData.append('file', file);
    const res = await api.post('/api/evaluation/parse-rubric', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 180000,
    });
    return res.data;
  },

  async generateExpectedAnswers(questions) {
    const res = await api.post('/api/evaluation/generate-expected-answers', { questions });
    return res.data;
  },

  async evaluateAnswers(payload) {
    const res = await api.post('/api/evaluation/evaluate', payload);
    return res.data;
  },

  async computeSimilarity({ studentAnswer, expectedAnswer, questionNumber = 1, questionText = '' }) {
    const res = await api.post('/api/evaluation/similarity', {
      student_answer: studentAnswer,
      expected_answer: expectedAnswer,
      question_number: questionNumber,
      question_text: questionText,
    });
    return res.data;
  },

  async computeBatchSimilarity(pairs) {
    const res = await api.post('/api/evaluation/batch-similarity', { pairs });
    return res.data;
  },

  async getEvaluation(evaluationId) {
    const res = await api.get(`/api/evaluation/${evaluationId}`);
    return res.data;
  },

  async reviewEvaluation(evaluationId, reviewPayload) {
    const res = await api.put(`/api/evaluation/${evaluationId}/review`, reviewPayload);
    return res.data;
  },
};

/**
 * Summarization Service Client communicating with FastAPI /api/summarize endpoints
 */
export const summarizationService = {
  async summarizeAnswer({ questionNumber = 1, studentAnswer, questionText = '', expectedAnswer = '', keywords = [] }) {
    const res = await api.post('/api/summarize/answer', {
      question_number: questionNumber,
      student_answer: studentAnswer,
      question_text: questionText,
      expected_answer: expectedAnswer,
      keywords,
    });
    return res.data;
  },

  async summarizeBatch(answers) {
    const res = await api.post('/api/summarize/batch', { answers });
    return res.data;
  },
};

/**
 * Authentication service endpoints mapped to FastAPI auth routes.
 */
export const authService = {
  async login(credentials) {
    return api.post('/auth/login', credentials);
  },
  async register(userData) {
    return api.post('/auth/register', userData);
  },
  async forgotPassword(data) {
    return api.post('/auth/forgot-password', data);
  },
  async getCurrentUser() {
    return api.get('/auth/me');
  },
};

export default api;
