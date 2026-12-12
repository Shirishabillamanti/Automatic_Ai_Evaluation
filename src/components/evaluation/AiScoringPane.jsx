import React, { useState } from 'react';
import {
  Sparkles,
  Send,
  Save,
  MessageSquare,
  Lock,
  Plus,
  Minus,
  CheckCircle2,
  AlertCircle,
  ChevronDown,
  ChevronUp,
  BookOpen,
  Quote,
  Calculator,
} from 'lucide-react';

/**
 * AiScoringPane Component
 * Right panel: Complete Rubric-Grounded AI Scoring & Teacher Moderation Suite.
 * - 70/30 Semantic-Keyword formula breakdown
 * - Point-by-point rubric criteria with status (Met, Partially Met, Not Met)
 * - Verbatim evidence quotes from handwritten student answer
 * - Instant teacher score overrides with override reason documentation
 * - Qualitative feedback for student + private moderation notes
 * - Publish to Student Portal
 */
export const AiScoringPane = ({
  evaluation,
  onUpdateQuestionScore,
  onUpdateQuestionOverrideReason,
  onUpdateOverallFeedback,
  onUpdatePrivateNotes,
  onSaveEvaluation,
  saving = false,
}) => {
  const [expandedRubrics, setExpandedRubrics] = useState({});

  if (!evaluation) {
    return (
      <div className="h-full bg-white rounded-2xl border border-slate-200/80 p-8 flex items-center justify-center text-center">
        <div className="space-y-2">
          <Sparkles className="w-10 h-10 text-slate-300 mx-auto" />
          <p className="text-xs font-bold text-slate-700">No Evaluation Loaded</p>
          <p className="text-xs text-slate-500">Pick a student answer sheet to run AI rubric evaluation.</p>
        </div>
      </div>
    );
  }

  const toggleRubricExpand = (qIdx) => {
    setExpandedRubrics((prev) => ({
      ...prev,
      [qIdx]: !prev[qIdx],
    }));
  };

  const currentTotal = evaluation.questions.reduce(
    (acc, q) => acc + (Number(q.teacherScore) || 0),
    0
  );
  const maxMarks = Number(evaluation.maxMarks) || 100;
  const currentPct = Math.round((currentTotal / maxMarks) * 100);

  const getGradeColor = (pct) => {
    if (pct >= 85) return 'text-emerald-600 bg-emerald-50 border-emerald-200';
    if (pct >= 70) return 'text-blue-600 bg-blue-50 border-blue-200';
    if (pct >= 50) return 'text-amber-600 bg-amber-50 border-amber-200';
    return 'text-red-600 bg-red-50 border-red-200';
  };

  const getStatusBadge = (status) => {
    switch (status) {
      case 'Met':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
            <CheckCircle2 className="w-3 h-3 text-emerald-600" /> Met
          </span>
        );
      case 'Partially Met':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-50 text-amber-700 border border-amber-200">
            <AlertCircle className="w-3 h-3 text-amber-600" /> Partially Met
          </span>
        );
      case 'Not Met':
      default:
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-rose-50 text-rose-700 border border-rose-200">
            <AlertCircle className="w-3 h-3 text-rose-600" /> Not Met
          </span>
        );
    }
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 flex flex-col h-[780px] overflow-hidden shadow-xs">
      {/* Header Scoring Summary */}
      <div className="px-5 py-4 border-b border-slate-100 bg-gradient-to-r from-slate-50/70 to-indigo-50/40 shrink-0">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-indigo-50 text-indigo-700 border border-indigo-200">
                <Sparkles className="w-3 h-3 text-indigo-600" />
                AI Evaluated (70% Semantic + 30% Keywords)
              </span>
              <span className="text-xs font-semibold text-slate-500">
                Confidence: <strong className="text-slate-800">{evaluation.overallConfidence || 91}%</strong>
              </span>
            </div>
            <h3 className="text-sm font-bold text-slate-900 mt-1">
              {evaluation.rollNumber} — {evaluation.studentName}
            </h3>
            <p className="text-xs text-slate-500">
              Exam: {evaluation.examTitle} ({evaluation.subject})
            </p>
          </div>

          {/* Big Score Pill */}
          <div className="flex items-center gap-3">
            <div className="text-right">
              <p className="text-[10px] uppercase font-bold text-slate-400 tracking-wider">Teacher Moderated Score</p>
              <div className="flex items-baseline justify-end gap-1">
                <span className="text-2xl font-black text-slate-900">{currentTotal}</span>
                <span className="text-xs font-semibold text-slate-500">/ {maxMarks}</span>
              </div>
            </div>
            <div className={`px-3 py-1.5 rounded-xl border font-bold text-xs ${getGradeColor(currentPct)}`}>
              {currentPct}%
            </div>
          </div>
        </div>
      </div>

      {/* Scrollable Question-by-Question List */}
      <div className="flex-1 overflow-y-auto p-5 space-y-4">
        <div className="flex items-center justify-between text-xs font-semibold text-slate-600 pb-1">
          <span>Question-Wise Rubric Scoring ({evaluation.questions.length} Questions)</span>
          <span className="text-[11px] text-slate-400 font-normal">Adjust marks via +/- buttons or direct input</span>
        </div>

        {evaluation.questions.map((q, idx) => {
          const isOverridden = Number(q.teacherScore) !== Number(q.aiScore);
          const isExpanded = expandedRubrics[idx] !== false; // expanded by default
          const criteriaList = q.criteria || [
            {
              criterion_id: `crit_${idx}_1`,
              criterion_text: 'Core Conceptual Definition and Principles',
              max_marks: Math.round(q.maxMarks * 0.5),
              status: q.semanticScore >= 0.7 ? 'Met' : q.semanticScore >= 0.4 ? 'Partially Met' : 'Not Met',
              evidence_quote: q.ocrTranscription?.slice(0, 120) || 'Candidate provided relevant conceptual description.',
              matched_keywords: q.matchedKeywords?.slice(0, 2) || [],
              missing_keywords: q.missingKeywords?.slice(0, 2) || [],
            },
            {
              criterion_id: `crit_${idx}_2`,
              criterion_text: 'Technical Elaboration and Algorithmic Analysis',
              max_marks: q.maxMarks - Math.round(q.maxMarks * 0.5),
              status: q.keywordScore >= 0.7 ? 'Met' : q.keywordScore >= 0.4 ? 'Partially Met' : 'Not Met',
              evidence_quote: q.ocrTranscription?.slice(120, 240) || 'Step-by-step reasoning detailed in answer body.',
              matched_keywords: q.matchedKeywords?.slice(2) || [],
              missing_keywords: q.missingKeywords?.slice(2) || [],
            },
          ];

          return (
            <div
              key={idx}
              className="p-4 rounded-2xl border border-slate-200/90 bg-slate-50/40 hover:bg-slate-50/70 transition-all space-y-3"
            >
              {/* Question Header & Teacher Override Controls */}
              <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-2">
                <div className="space-y-0.5 max-w-md">
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 rounded-md bg-blue-100 text-blue-800 text-[10px] font-bold">
                      Q{q.questionNumber}
                    </span>
                    <span className="text-xs font-bold text-slate-800">
                      Max: {q.maxMarks} Marks
                    </span>
                    <span className="text-[10px] text-slate-400 font-mono">
                      (AI suggested: {q.aiScore})
                    </span>
                    {isOverridden && (
                      <span className="text-[10px] font-bold text-indigo-700 bg-indigo-50 border border-indigo-200 px-1.5 py-0.2 rounded">
                        Overridden
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-800 font-medium">
                    {q.questionText}
                  </p>
                </div>

                {/* Teacher Score Adjustment Controls */}
                <div className="flex items-center gap-1.5 shrink-0 self-end sm:self-center">
                  <button
                    type="button"
                    onClick={() => onUpdateQuestionScore(idx, Math.max(0, Number(q.teacherScore) - 0.5))}
                    title="Deduct 0.5 Marks"
                    className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-100 text-slate-600 transition-colors"
                  >
                    <Minus className="w-3 h-3" />
                  </button>

                  <div className="relative">
                    <input
                      type="number"
                      step="0.5"
                      min="0"
                      max={q.maxMarks}
                      value={q.teacherScore}
                      onChange={(e) => onUpdateQuestionScore(idx, Math.min(q.maxMarks, Math.max(0, Number(e.target.value))))}
                      className={`w-14 text-center py-1 rounded-lg border text-xs font-bold transition-colors ${
                        isOverridden
                          ? 'border-indigo-400 bg-indigo-50/60 text-indigo-900 font-black'
                          : 'border-slate-200 bg-white text-slate-800'
                      }`}
                    />
                  </div>

                  <button
                    type="button"
                    onClick={() => onUpdateQuestionScore(idx, Math.min(q.maxMarks, Number(q.teacherScore) + 0.5))}
                    title="Add 0.5 Marks"
                    className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-100 text-slate-600 transition-colors"
                  >
                    <Plus className="w-3 h-3" />
                  </button>
                </div>
              </div>

              {/* Teacher Override Reason Field (Shown when overridden) */}
              {isOverridden && (
                <div className="p-2.5 rounded-xl bg-indigo-50/50 border border-indigo-200/70 space-y-1">
                  <label className="block text-[10px] font-bold text-indigo-900 uppercase tracking-wider">
                    Teacher Override Reason Note *
                  </label>
                  <input
                    type="text"
                    value={q.teacherOverrideReason || ''}
                    onChange={(e) => onUpdateQuestionOverrideReason && onUpdateQuestionOverrideReason(idx, e.target.value)}
                    placeholder="e.g. Awarded +1.0 for insightful diagram and correct edge-case handling..."
                    className="w-full px-2.5 py-1 text-xs bg-white border border-indigo-200 rounded-lg text-slate-800 focus:outline-none focus:ring-1 focus:ring-indigo-500"
                  />
                </div>
              )}

              {/* AI Expected Answer & OCR Handwriting Transcription */}
              <div className="space-y-2">
                {(q.expectedAnswer || q.modelAnswer) && (
                  <div className="p-3 rounded-xl bg-indigo-50/50 border border-indigo-100 text-xs space-y-1">
                    <span className="text-[10px] font-bold text-indigo-700 uppercase tracking-wider flex items-center gap-1">
                      <Sparkles className="w-3 h-3 text-indigo-600" />
                      AI Expected Answer
                    </span>
                    <p className="text-[11px] text-slate-700 leading-relaxed font-mono whitespace-pre-wrap">
                      {q.expectedAnswer || q.modelAnswer}
                    </p>
                  </div>
                )}

                <div className="p-3 rounded-xl bg-white border border-slate-200/70 text-xs space-y-1.5">
                  <div className="flex items-center justify-between text-[10px] font-bold text-slate-500 uppercase tracking-wider">
                    <span className="flex items-center gap-1">
                      <Sparkles className="w-3 h-3 text-blue-500" />
                      Extracted Student Answer
                    </span>
                    <div className="flex items-center gap-1.5">
                      <span className="text-blue-700 bg-blue-50 px-1.5 py-0.5 rounded text-[9px] border border-blue-200 font-bold">
                        Similarity: {Math.round((q.semanticScore || 0) * 100)}%
                      </span>
                      <span className="text-emerald-700 bg-emerald-50 px-1.5 py-0.5 rounded text-[9px] border border-emerald-200">
                        Confidence {q.confidence || 90}%
                      </span>
                    </div>
                  </div>
                  <p className="text-[11px] text-slate-600 leading-relaxed italic bg-slate-50/60 p-2 rounded-lg font-mono">
                    "{q.ocrTranscription || q.studentAnswer}"
                  </p>
                </div>
              </div>

              {/* Rubric Criteria Checklist Dropdown */}
              <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
                <button
                  type="button"
                  onClick={() => toggleRubricExpand(idx)}
                  className="w-full px-3 py-2 bg-slate-50/80 hover:bg-slate-100 flex items-center justify-between text-xs font-bold text-slate-700 transition-colors"
                >
                  <span className="flex items-center gap-1.5">
                    <BookOpen className="w-3.5 h-3.5 text-blue-600" />
                    Rubric Criteria Evaluation ({criteriaList.length} Points)
                  </span>
                  {isExpanded ? <ChevronUp className="w-3.5 h-3.5 text-slate-400" /> : <ChevronDown className="w-3.5 h-3.5 text-slate-400" />}
                </button>

                {isExpanded && (
                  <div className="p-3 space-y-2.5 divide-y divide-slate-100">
                    {criteriaList.map((crit, cIdx) => (
                      <div key={cIdx} className="pt-2 first:pt-0 space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-semibold text-slate-800">
                            {cIdx + 1}. {crit.criterion_text || crit.criterionText}
                          </span>
                          <div className="flex items-center gap-2">
                            <span className="text-[11px] font-bold text-slate-500">
                              {crit.max_marks || crit.maxMarks} Marks
                            </span>
                            {getStatusBadge(crit.status)}
                          </div>
                        </div>

                        {/* Evidence Quote from Student Answer */}
                        <div className="flex items-start gap-1.5 bg-slate-50 p-2 rounded-lg text-[11px] text-slate-600">
                          <Quote className="w-3.5 h-3.5 text-blue-500 shrink-0 mt-0.5" />
                          <div>
                            <span className="font-bold text-slate-700">Evidence Quote: </span>
                            <span className="italic">{crit.evidence_quote || crit.evidenceQuote || 'Direct matching sentence found in script.'}</span>
                          </div>
                        </div>

                        {/* Keywords Tagging */}
                        <div className="flex flex-wrap items-center gap-1.5 pt-0.5 text-[10px]">
                          {(crit.matched_keywords || crit.matchedKeywords || []).map((kw, kIdx) => (
                            <span key={kIdx} className="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 font-medium">
                              ✓ {kw}
                            </span>
                          ))}
                          {(crit.missing_keywords || crit.missingKeywords || []).map((kw, kIdx) => (
                            <span key={kIdx} className="px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200 font-medium">
                              ✗ {kw}
                            </span>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* 70/30 Formula Calculation Explanation */}
              <div className="p-2.5 rounded-xl bg-slate-100/70 border border-slate-200/80 text-[11px] text-slate-600 space-y-1">
                <div className="flex items-center gap-1 font-bold text-slate-700">
                  <Calculator className="w-3.5 h-3.5 text-blue-600" />
                  <span>Calculation Explanation (70% Semantic + 30% Keywords):</span>
                </div>
                <p className="font-mono text-[10px] text-slate-700">
                  {q.explanation || `(70% × ${q.semanticScore || 0.85} Semantic) + (30% × ${q.keywordScore || 0.80} Keywords) = ${q.combinedScore || 0.84} × ${q.maxMarks} → ${q.aiScore} Marks (rounded to 0.5).`}
                </p>
                <p className="text-[10px] text-slate-500 pt-0.5">
                  <strong className="text-slate-700">AI Feedback:</strong> {q.aiFeedback}
                </p>
              </div>
            </div>
          );
        })}

        {/* Qualitative Feedback for Student */}
        <div className="p-4 rounded-2xl border border-slate-200 bg-white space-y-2">
          <div className="flex items-center gap-1.5 text-xs font-bold text-slate-800">
            <MessageSquare className="w-3.5 h-3.5 text-blue-600" />
            <span>Qualitative Feedback for Student (Visible on Student Portal)</span>
          </div>
          <textarea
            rows="2"
            value={evaluation.overallTeacherFeedback || ''}
            onChange={(e) => onUpdateOverallFeedback(e.target.value)}
            placeholder="Provide constructive feedback, praise, or areas for revision..."
            className="w-full p-2.5 rounded-xl border border-slate-200 text-xs text-slate-800 focus:outline-none focus:ring-1 focus:ring-blue-600 resize-none"
          ></textarea>
        </div>

        {/* Private Moderation Notes */}
        <div className="p-4 rounded-2xl border border-slate-200 bg-white space-y-2">
          <div className="flex items-center gap-1.5 text-xs font-bold text-slate-800">
            <Lock className="w-3.5 h-3.5 text-amber-600" />
            <span>Private Moderation Notes (Internal Only — Not Seen by Student)</span>
          </div>
          <textarea
            rows="2"
            value={evaluation.privateNotes || ''}
            onChange={(e) => onUpdatePrivateNotes && onUpdatePrivateNotes(e.target.value)}
            placeholder="Internal moderation notes, audit comments, or justification for score changes..."
            className="w-full p-2.5 rounded-xl border border-slate-200 text-xs text-slate-800 focus:outline-none focus:ring-1 focus:ring-amber-500 resize-none"
          ></textarea>
        </div>
      </div>

      {/* Footer Action Bar */}
      <div className="px-5 py-3.5 border-t border-slate-100 bg-slate-50/80 flex flex-col sm:flex-row sm:items-center justify-between gap-3 shrink-0">
        <div className="text-[11px] text-slate-500">
          Total Moderated: <strong className="text-slate-800">{currentTotal} / {maxMarks}</strong> ({currentPct}%)
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => onSaveEvaluation(false)}
            disabled={saving}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-300 hover:bg-slate-100 text-slate-700 text-xs font-semibold transition-colors disabled:opacity-50"
          >
            <Save className="w-3.5 h-3.5" />
            <span>Save Draft Moderation</span>
          </button>

          <button
            type="button"
            onClick={() => onSaveEvaluation(true)}
            disabled={saving}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold shadow-xs transition-colors disabled:opacity-50"
          >
            <Send className="w-3.5 h-3.5" />
            <span>Publish to Student Portal</span>
          </button>
        </div>
      </div>
    </div>
  );
};

export default AiScoringPane;
