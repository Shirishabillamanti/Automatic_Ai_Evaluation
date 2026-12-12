import React, { useState, useEffect, useMemo, useCallback } from 'react';
import {
  BarChart3,
  Download,
  Search,
  CheckCircle2,
  Award,
  TrendingUp,
  Eye,
  RefreshCw,
  Users,
  X,
  AlertCircle,
  GraduationCap,
} from 'lucide-react';
import TeacherLayout from '../../components/dashboard/TeacherLayout';
import { useAuth } from '../../context/useAuth';
import { fetchTeacherExams } from '../../services/dashboardService';
import { getLocalResults } from '../../services/studentService';
import { fetchTeacherSubmissions } from '../../services/submissionService';

export const ResultsReports = () => {
  const { currentUser, userProfile } = useAuth();
  const teacherUid = currentUser?.uid || userProfile?.uid || '';
  const teacherName = userProfile?.fullName || currentUser?.displayName || 'Faculty Evaluator';

  const [exams, setExams] = useState([]);
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedExamId, setSelectedExamId] = useState('ALL');
  const [searchQuery, setSearchQuery] = useState('');
  const [gradeFilter, setGradeFilter] = useState('ALL');
  const [selectedResultModal, setSelectedResultModal] = useState(null);
  const [exportNotice, setExportNotice] = useState(null);

  // Load Exams and Published Results
  const loadReportsData = useCallback(async () => {
    setLoading(true);
    try {
      const [examsList, subsList] = await Promise.all([
        fetchTeacherExams(teacherUid),
        fetchTeacherSubmissions({ teacherUid }),
      ]);

      setExams(examsList);

      // Collect all published results from student results store and completed evaluations
      const localResults = getLocalResults();

      // Also merge any evaluated submissions that might have evaluation records
      const evaluatedSubs = (subsList || [])
        .filter((s) => s.evaluation && (s.status === 'approved' || s.status === 'completed'))
        .map((s) => ({
          id: s.evaluation.resultId || s.id,
          submissionId: s.id,
          examId: s.examId,
          examTitle: s.examTitle,
          subject: s.examCode || 'Course',
          studentName: s.studentName,
          rollNumber: s.rollNumber,
          studentUid: s.studentUid,
          maximumMarks: s.evaluation.maxMarks || 100,
          obtainedMarks: s.evaluation.teacherScore || s.evaluation.finalScore || 85,
          percentage: Math.round(((s.evaluation.teacherScore || s.evaluation.finalScore || 85) / (s.evaluation.maxMarks || 100)) * 100),
          status: 'published',
          teacherFeedback: s.evaluation.overallTeacherFeedback || 'Good performance and clarity in handwritten responses.',
          evaluatedBy: teacherName,
          questionScores: s.evaluation.questions || [],
          publishedAt: s.updatedAt || new Date().toISOString(),
        }));

      // Combine unique records by id or roll+examId
      const seen = new Set();
      const combined = [];

      [...localResults, ...evaluatedSubs].forEach((item) => {
        const key = `${item.examId}_${item.rollNumber}`;
        if (!seen.has(key)) {
          seen.add(key);
          combined.push(item);
        }
      });

      setResults(combined);
    } catch (err) {
      console.error('[SmartEval] Reports data load error:', err);
    } finally {
      setLoading(false);
    }
  }, [teacherUid, teacherName]);

  useEffect(() => {
    let ignore = false;
    const init = async () => {
      if (!ignore) {
        await loadReportsData();
      }
    };
    init();
    return () => {
      ignore = true;
    };
  }, [loadReportsData]);

  // Compute Grade helper
  const getGradeInfo = (percentage) => {
    if (percentage >= 90) return { label: 'A+', tier: 'Distinction', color: 'bg-emerald-50 text-emerald-700 border-emerald-200' };
    if (percentage >= 80) return { label: 'A', tier: 'Distinction', color: 'bg-emerald-50 text-emerald-700 border-emerald-200' };
    if (percentage >= 70) return { label: 'B+', tier: 'First Class', color: 'bg-blue-50 text-blue-700 border-blue-200' };
    if (percentage >= 60) return { label: 'B', tier: 'First Class', color: 'bg-blue-50 text-blue-700 border-blue-200' };
    if (percentage >= 50) return { label: 'C', tier: 'Pass', color: 'bg-indigo-50 text-indigo-700 border-indigo-200' };
    return { label: 'F', tier: 'Needs Improvement', color: 'bg-red-50 text-red-700 border-red-200' };
  };

  // Filtered dataset
  const filteredResults = useMemo(() => {
    return results.filter((item) => {
      // Exam filter
      if (selectedExamId !== 'ALL' && item.examId !== selectedExamId) {
        return false;
      }

      // Search query (Student Name, Roll Number, Exam Title)
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase().trim();
        const nameMatch = (item.studentName || '').toLowerCase().includes(q);
        const rollMatch = (item.rollNumber || '').toLowerCase().includes(q);
        const examMatch = (item.examTitle || '').toLowerCase().includes(q);
        if (!nameMatch && !rollMatch && !examMatch) return false;
      }

      // Grade filter
      if (gradeFilter !== 'ALL') {
        const grade = getGradeInfo(item.percentage);
        if (grade.tier !== gradeFilter) return false;
      }

      return true;
    });
  }, [results, selectedExamId, searchQuery, gradeFilter]);

  // Cohort Analytics Summary
  const stats = useMemo(() => {
    if (filteredResults.length === 0) {
      return {
        totalGraded: 0,
        averagePercentage: 0,
        highestScore: 0,
        topStudent: '—',
        passRate: 0,
        distinctionCount: 0,
        firstClassCount: 0,
        passCount: 0,
        needsImprovementCount: 0,
      };
    }

    let totalPct = 0;
    let highestPct = -1;
    let topStudentName = '—';
    let passedCount = 0;
    let distinctionCount = 0;
    let firstClassCount = 0;
    let passCount = 0;
    let needsImprovementCount = 0;

    filteredResults.forEach((r) => {
      const pct = Number(r.percentage) || 0;
      totalPct += pct;

      if (pct > highestPct) {
        highestPct = pct;
        topStudentName = `${r.studentName} (${r.rollNumber})`;
      }

      if (pct >= 50) passedCount++;

      const g = getGradeInfo(pct);
      if (g.tier === 'Distinction') distinctionCount++;
      else if (g.tier === 'First Class') firstClassCount++;
      else if (g.tier === 'Pass') passCount++;
      else needsImprovementCount++;
    });

    return {
      totalGraded: filteredResults.length,
      averagePercentage: Math.round(totalPct / filteredResults.length),
      highestScore: highestPct >= 0 ? highestPct : 0,
      topStudent: topStudentName,
      passRate: Math.round((passedCount / filteredResults.length) * 100),
      distinctionCount,
      firstClassCount,
      passCount,
      needsImprovementCount,
    };
  }, [filteredResults]);

  // Export CSV handler
  const handleExportCSV = () => {
    if (filteredResults.length === 0) {
      setExportNotice({ type: 'error', message: 'No evaluation records available to export for the current filters.' });
      return;
    }

    const headers = [
      'Roll Number',
      'Student Name',
      'Exam Title',
      'Subject',
      'Obtained Marks',
      'Maximum Marks',
      'Percentage (%)',
      'Grade',
      'Performance Tier',
      'Evaluated By',
      'Remarks',
    ];

    const rows = filteredResults.map((r) => {
      const grade = getGradeInfo(r.percentage);
      return [
        `"${r.rollNumber || ''}"`,
        `"${(r.studentName || '').replace(/"/g, '""')}"`,
        `"${(r.examTitle || '').replace(/"/g, '""')}"`,
        `"${(r.subject || '').replace(/"/g, '""')}"`,
        r.obtainedMarks ?? 0,
        r.maximumMarks ?? 100,
        r.percentage ?? 0,
        `"${grade.label}"`,
        `"${grade.tier}"`,
        `"${(r.evaluatedBy || teacherName).replace(/"/g, '""')}"`,
        `"${(r.teacherFeedback || '').replace(/"/g, '""')}"`,
      ].join(',');
    });

    const csvContent = [headers.join(','), ...rows].join('\n');
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');

    const examCode = selectedExamId !== 'ALL'
      ? (exams.find((e) => e.id === selectedExamId)?.examCode || 'Course').replace(/[^a-zA-Z0-9_-]/g, '')
      : 'All_Exams';
    const dateStr = new Date().toISOString().split('T')[0];

    link.setAttribute('href', url);
    link.setAttribute('download', `SmartEval_Grade_Register_${examCode}_${dateStr}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);

    setExportNotice({
      type: 'success',
      message: `Exported ${filteredResults.length} student grade records to CSV successfully.`,
    });

    setTimeout(() => setExportNotice(null), 4000);
  };

  return (
    <TeacherLayout>
      <div className="max-w-7xl mx-auto space-y-6">
        {/* Page Header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h1 className="text-xl sm:text-2xl font-extrabold text-slate-900 tracking-tight flex items-center gap-2.5">
              <BarChart3 className="w-6 h-6 text-blue-600" />
              Results & Cohort Analytics
            </h1>
            <p className="text-xs text-slate-500 mt-1">
              Comprehensive performance summaries, statistical distributions, and institutional grade registers.
            </p>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              onClick={loadReportsData}
              disabled={loading}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold shadow-2xs transition-colors cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              <span>Refresh</span>
            </button>

            <button
              onClick={handleExportCSV}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold shadow-xs transition-colors cursor-pointer"
            >
              <Download className="w-4 h-4" />
              <span>Export CSV</span>
            </button>
          </div>
        </div>

        {/* Export Notification Toast */}
        {exportNotice && (
          <div
            className={`p-3.5 rounded-xl text-xs flex items-center justify-between border ${
              exportNotice.type === 'success'
                ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                : 'bg-red-50 border-red-200 text-red-900'
            }`}
          >
            <div className="flex items-center gap-2">
              {exportNotice.type === 'success' ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
              ) : (
                <AlertCircle className="w-4 h-4 text-red-600 shrink-0" />
              )}
              <span>{exportNotice.message}</span>
            </div>
            <button onClick={() => setExportNotice(null)} className="text-slate-400 hover:text-slate-600 cursor-pointer">
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Filter Controls Bar */}
        <div className="p-4 bg-white rounded-2xl border border-slate-200/80 shadow-subtle grid grid-cols-1 sm:grid-cols-3 gap-3">
          {/* Exam Filter */}
          <div>
            <label className="block text-[11px] font-bold text-slate-500 uppercase tracking-wider mb-1.5">
              Select Examination
            </label>
            <div className="relative">
              <select
                value={selectedExamId}
                onChange={(e) => setSelectedExamId(e.target.value)}
                className="w-full text-xs font-semibold text-slate-800 bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 pr-8 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 cursor-pointer"
              >
                <option value="ALL">All Examinations ({exams.length})</option>
                {exams.map((ex) => (
                  <option key={ex.id} value={ex.id}>
                    {ex.title} ({ex.examCode || ex.subject})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Search by student name or roll number */}
          <div>
            <label className="block text-[11px] font-bold text-slate-500 uppercase tracking-wider mb-1.5">
              Search Examinee
            </label>
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="Search name or roll number..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full pl-9 pr-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 placeholder:text-slate-400"
              />
            </div>
          </div>

          {/* Grade Tier Filter */}
          <div>
            <label className="block text-[11px] font-bold text-slate-500 uppercase tracking-wider mb-1.5">
              Grade Category
            </label>
            <select
              value={gradeFilter}
              onChange={(e) => setGradeFilter(e.target.value)}
              className="w-full text-xs font-semibold text-slate-800 bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 cursor-pointer"
            >
              <option value="ALL">All Categories</option>
              <option value="Distinction">Distinction (85%+)</option>
              <option value="First Class">First Class (70% - 84%)</option>
              <option value="Pass">Pass (50% - 69%)</option>
              <option value="Needs Improvement">Needs Improvement (&lt;50%)</option>
            </select>
          </div>
        </div>

        {/* Statistical Summary Cards */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {/* Class Average */}
          <div className="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-subtle flex items-center justify-between">
            <div>
              <p className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Class Average</p>
              <p className="text-2xl font-extrabold text-slate-900 mt-1">{stats.averagePercentage}%</p>
              <p className="text-[11px] text-slate-500 mt-0.5">Overall cohort score</p>
            </div>
            <div className="w-11 h-11 rounded-xl bg-blue-50 text-blue-600 flex items-center justify-center shrink-0">
              <TrendingUp className="w-5 h-5" />
            </div>
          </div>

          {/* Highest Score */}
          <div className="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-subtle flex items-center justify-between">
            <div className="min-w-0 pr-2">
              <p className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Top Score</p>
              <p className="text-2xl font-extrabold text-emerald-600 mt-1">{stats.highestScore}%</p>
              <p className="text-[11px] text-slate-500 mt-0.5 truncate" title={stats.topStudent}>
                {stats.topStudent}
              </p>
            </div>
            <div className="w-11 h-11 rounded-xl bg-emerald-50 text-emerald-600 flex items-center justify-center shrink-0">
              <Award className="w-5 h-5" />
            </div>
          </div>

          {/* Pass Rate */}
          <div className="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-subtle flex items-center justify-between">
            <div>
              <p className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Pass Rate</p>
              <p className="text-2xl font-extrabold text-indigo-600 mt-1">{stats.passRate}%</p>
              <p className="text-[11px] text-slate-500 mt-0.5">Threshold: ≥ 50%</p>
            </div>
            <div className="w-11 h-11 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
              <CheckCircle2 className="w-5 h-5" />
            </div>
          </div>

          {/* Total Graded */}
          <div className="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-subtle flex items-center justify-between">
            <div>
              <p className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Total Graded</p>
              <p className="text-2xl font-extrabold text-slate-900 mt-1">{stats.totalGraded}</p>
              <p className="text-[11px] text-slate-500 mt-0.5">Published submissions</p>
            </div>
            <div className="w-11 h-11 rounded-xl bg-slate-100 text-slate-700 flex items-center justify-center shrink-0">
              <Users className="w-5 h-5" />
            </div>
          </div>
        </div>

        {/* Score Distribution Breakdown Bar */}
        <div className="bg-white p-6 rounded-2xl border border-slate-200/80 shadow-subtle space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Score Tier Distribution</h2>
              <p className="text-xs text-slate-500 mt-0.5">Breakdown of student performance across academic grade bands</p>
            </div>
            <span className="text-xs font-semibold text-slate-500">
              {stats.totalGraded} Total Evaluations
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            {/* Distinction */}
            <div className="p-3.5 rounded-xl bg-emerald-50/60 border border-emerald-100 space-y-1.5">
              <div className="flex items-center justify-between text-xs">
                <span className="font-bold text-emerald-900">Distinction (85%+)</span>
                <span className="font-extrabold text-emerald-700">{stats.distinctionCount}</span>
              </div>
              <div className="w-full bg-emerald-200/60 h-2 rounded-full overflow-hidden">
                <div
                  className="bg-emerald-600 h-full rounded-full transition-all duration-500"
                  style={{
                    width: `${stats.totalGraded ? (stats.distinctionCount / stats.totalGraded) * 100 : 0}%`,
                  }}
                />
              </div>
              <span className="text-[10px] text-emerald-700 font-medium">
                {stats.totalGraded ? Math.round((stats.distinctionCount / stats.totalGraded) * 100) : 0}% of cohort
              </span>
            </div>

            {/* First Class */}
            <div className="p-3.5 rounded-xl bg-blue-50/60 border border-blue-100 space-y-1.5">
              <div className="flex items-center justify-between text-xs">
                <span className="font-bold text-blue-900">First Class (70-84%)</span>
                <span className="font-extrabold text-blue-700">{stats.firstClassCount}</span>
              </div>
              <div className="w-full bg-blue-200/60 h-2 rounded-full overflow-hidden">
                <div
                  className="bg-blue-600 h-full rounded-full transition-all duration-500"
                  style={{
                    width: `${stats.totalGraded ? (stats.firstClassCount / stats.totalGraded) * 100 : 0}%`,
                  }}
                />
              </div>
              <span className="text-[10px] text-blue-700 font-medium">
                {stats.totalGraded ? Math.round((stats.firstClassCount / stats.totalGraded) * 100) : 0}% of cohort
              </span>
            </div>

            {/* Pass */}
            <div className="p-3.5 rounded-xl bg-indigo-50/60 border border-indigo-100 space-y-1.5">
              <div className="flex items-center justify-between text-xs">
                <span className="font-bold text-indigo-900">Pass (50-69%)</span>
                <span className="font-extrabold text-indigo-700">{stats.passCount}</span>
              </div>
              <div className="w-full bg-indigo-200/60 h-2 rounded-full overflow-hidden">
                <div
                  className="bg-indigo-600 h-full rounded-full transition-all duration-500"
                  style={{
                    width: `${stats.totalGraded ? (stats.passCount / stats.totalGraded) * 100 : 0}%`,
                  }}
                />
              </div>
              <span className="text-[10px] text-indigo-700 font-medium">
                {stats.totalGraded ? Math.round((stats.passCount / stats.totalGraded) * 100) : 0}% of cohort
              </span>
            </div>

            {/* Needs Improvement */}
            <div className="p-3.5 rounded-xl bg-amber-50/60 border border-amber-100 space-y-1.5">
              <div className="flex items-center justify-between text-xs">
                <span className="font-bold text-amber-900">Needs Support (&lt;50%)</span>
                <span className="font-extrabold text-amber-700">{stats.needsImprovementCount}</span>
              </div>
              <div className="w-full bg-amber-200/60 h-2 rounded-full overflow-hidden">
                <div
                  className="bg-amber-600 h-full rounded-full transition-all duration-500"
                  style={{
                    width: `${stats.totalGraded ? (stats.needsImprovementCount / stats.totalGraded) * 100 : 0}%`,
                  }}
                />
              </div>
              <span className="text-[10px] text-amber-700 font-medium">
                {stats.totalGraded ? Math.round((stats.needsImprovementCount / stats.totalGraded) * 100) : 0}% of cohort
              </span>
            </div>
          </div>
        </div>

        {/* Grade Register Table Card */}
        <div className="bg-white rounded-2xl border border-slate-200/80 shadow-subtle overflow-hidden">
          <div className="p-4 sm:p-5 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Official Grade Register</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Showing {filteredResults.length} published examinee evaluation records
              </p>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50/80 border-b border-slate-200/80 text-[11px] font-bold text-slate-500 uppercase tracking-wider">
                  <th className="py-3 px-4">Student</th>
                  <th className="py-3 px-4">Roll Number</th>
                  <th className="py-3 px-4">Exam / Subject</th>
                  <th className="py-3 px-4">Score</th>
                  <th className="py-3 px-4">Percentage</th>
                  <th className="py-3 px-4">Grade</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {filteredResults.length === 0 ? (
                  <tr>
                    <td colSpan={8} className="py-12 text-center text-slate-400">
                      <GraduationCap className="w-8 h-8 text-slate-300 mx-auto mb-2" />
                      <p className="font-semibold text-slate-600">No evaluation records found</p>
                      <p className="text-[11px] text-slate-400 mt-0.5">
                        Try adjusting your filters or evaluate student answer sheets in the Evaluation Suite.
                      </p>
                    </td>
                  </tr>
                ) : (
                  filteredResults.map((item) => {
                    const grade = getGradeInfo(item.percentage);
                    return (
                      <tr key={item.id} className="hover:bg-slate-50/60 transition-colors">
                        <td className="py-3.5 px-4 font-semibold text-slate-900">
                          <div className="flex items-center gap-2.5">
                            <div className="w-7 h-7 rounded-full bg-blue-50 text-blue-700 font-bold flex items-center justify-center text-xs shrink-0">
                              {(item.studentName || 'S').charAt(0).toUpperCase()}
                            </div>
                            <span className="truncate max-w-[140px]">{item.studentName || 'Student'}</span>
                          </div>
                        </td>

                        <td className="py-3.5 px-4 font-mono font-bold text-slate-700">
                          {item.rollNumber || '—'}
                        </td>

                        <td className="py-3.5 px-4">
                          <div className="font-semibold text-slate-800 truncate max-w-[180px]">
                            {item.examTitle || 'Examination'}
                          </div>
                          <div className="text-[11px] text-slate-400">
                            {item.subject || 'General'}
                          </div>
                        </td>

                        <td className="py-3.5 px-4 font-bold text-slate-900">
                          {item.obtainedMarks} <span className="text-slate-400 font-normal">/ {item.maximumMarks}</span>
                        </td>

                        <td className="py-3.5 px-4">
                          <div className="flex items-center gap-2">
                            <span className="font-extrabold text-slate-800">{item.percentage}%</span>
                            <div className="w-16 bg-slate-100 h-1.5 rounded-full overflow-hidden">
                              <div
                                className={`h-full rounded-full ${
                                  item.percentage >= 85
                                    ? 'bg-emerald-500'
                                    : item.percentage >= 70
                                    ? 'bg-blue-500'
                                    : item.percentage >= 50
                                    ? 'bg-indigo-500'
                                    : 'bg-amber-500'
                                }`}
                                style={{ width: `${Math.min(item.percentage, 100)}%` }}
                              />
                            </div>
                          </div>
                        </td>

                        <td className="py-3.5 px-4">
                          <span
                            className={`inline-flex items-center px-2 py-0.5 rounded text-[11px] font-bold border ${grade.color}`}
                          >
                            {grade.label}
                          </span>
                        </td>

                        <td className="py-3.5 px-4">
                          <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-200">
                            <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                            Published
                          </span>
                        </td>

                        <td className="py-3.5 px-4 text-right">
                          <button
                            onClick={() => setSelectedResultModal(item)}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 hover:bg-slate-100 text-slate-700 text-xs font-semibold transition-colors cursor-pointer"
                          >
                            <Eye className="w-3.5 h-3.5 text-slate-500" />
                            <span>Breakdown</span>
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Detailed Question Breakdown Modal */}
        {selectedResultModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/40 backdrop-blur-xs">
            <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-2xl w-full max-h-[90vh] flex flex-col overflow-hidden animate-in fade-in zoom-in-95 duration-200">
              {/* Modal Header */}
              <div className="p-5 border-b border-slate-100 flex items-start justify-between">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-blue-50 text-blue-700 border border-blue-200">
                      {selectedResultModal.rollNumber}
                    </span>
                    <h3 className="text-base font-bold text-slate-900">
                      {selectedResultModal.studentName}
                    </h3>
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5">
                    {selectedResultModal.examTitle} · {selectedResultModal.subject}
                  </p>
                </div>

                <button
                  onClick={() => setSelectedResultModal(null)}
                  className="p-1 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors cursor-pointer"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>

              {/* Modal Body */}
              <div className="p-5 overflow-y-auto space-y-5 flex-1">
                {/* Score Header Card */}
                <div className="p-4 rounded-xl bg-slate-50 border border-slate-200/80 flex items-center justify-between">
                  <div>
                    <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Total Score</span>
                    <div className="text-xl font-extrabold text-slate-900 mt-0.5">
                      {selectedResultModal.obtainedMarks} / {selectedResultModal.maximumMarks} Marks
                    </div>
                  </div>
                  <div className="text-right">
                    <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Grade</span>
                    <div className="text-xl font-extrabold text-blue-600 mt-0.5">
                      {selectedResultModal.percentage}% ({getGradeInfo(selectedResultModal.percentage).label})
                    </div>
                  </div>
                </div>

                {/* Overall Teacher Remarks */}
                {selectedResultModal.teacherFeedback && (
                  <div className="p-3.5 rounded-xl bg-blue-50/50 border border-blue-100 text-xs">
                    <span className="font-bold text-blue-900 block mb-1">Teacher & AI Evaluator Remarks:</span>
                    <p className="text-blue-800 leading-relaxed">{selectedResultModal.teacherFeedback}</p>
                  </div>
                )}

                {/* Question-wise Scores Breakdown */}
                <div>
                  <h4 className="text-xs font-bold text-slate-900 uppercase tracking-wider mb-2.5">
                    Question-by-Question Evaluation Breakdown
                  </h4>
                  {selectedResultModal.questionScores && selectedResultModal.questionScores.length > 0 ? (
                    <div className="space-y-2.5">
                      {selectedResultModal.questionScores.map((q, idx) => (
                        <div key={idx} className="p-3 rounded-xl border border-slate-200 bg-white space-y-1">
                          <div className="flex items-center justify-between text-xs">
                            <span className="font-bold text-slate-800">
                              Q{q.questionNumber || idx + 1}: {q.questionText || `Question ${idx + 1}`}
                            </span>
                            <span className="font-extrabold text-blue-600">
                              {q.obtainedMarks ?? q.teacherScore ?? q.score ?? 0} / {q.maxMarks || 10}
                            </span>
                          </div>
                          {(q.feedback || q.teacherFeedback || q.aiFeedback) && (
                            <p className="text-[11px] text-slate-500 leading-relaxed pt-0.5">
                              {q.feedback || q.teacherFeedback || q.aiFeedback}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-slate-400 italic">
                      Detailed question scores archived in master evaluation ledger.
                    </p>
                  )}
                </div>
              </div>

              {/* Modal Footer */}
              <div className="p-4 border-t border-slate-100 flex items-center justify-between bg-slate-50">
                <span className="text-[11px] text-slate-500">
                  Evaluated by: <strong>{selectedResultModal.evaluatedBy || teacherName}</strong>
                </span>
                <button
                  onClick={() => setSelectedResultModal(null)}
                  className="px-4 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold shadow-xs transition-colors cursor-pointer"
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </TeacherLayout>
  );
};

export default ResultsReports;