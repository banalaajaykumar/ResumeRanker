import React, { useMemo, useState } from "react";
import { formatDateTime, getScoreTheme } from "../utils/formatters.js";
import {
  CloseIcon,
  CompareIcon,
  EyeIcon,
  RefreshIcon,
  SearchIcon,
  TrashIcon,
  UsersIcon
} from "./Icons.jsx";

export default function CandidatesView({
  resumes,
  filteredResumes,
  loadingResumes,
  searchQuery,
  setSearchQuery,
  minScore,
  setMinScore,
  roleFilter,
  setRoleFilter,
  sortBy,
  setSortBy,
  compareIds,
  onToggleCompare,
  onOpenCompare,
  onRefresh,
  onDelete,
  onGoUpload,
  selectedCandidate,
  setSelectedCandidate
}) {
  const [confirmDeleteId, setConfirmDeleteId] = useState(null);

  const uniqueRoles = useMemo(() => {
    const roles = new Set(resumes.map((r) => r.job_role).filter(Boolean));
    return Array.from(roles);
  }, [resumes]);

  const handleDeleteClick = (resumeId, candidateName) => {
    if (confirmDeleteId === resumeId) {
      setConfirmDeleteId(null);
      onDelete(resumeId, candidateName);
      if (selectedCandidate?.resume_id === resumeId) {
        setSelectedCandidate(null);
      }
    } else {
      setConfirmDeleteId(resumeId);
    }
  };

  return (
    <div className="space-y-5">
      {/* Search, Filter & Compare Toolbar */}
      <section className="rounded-2xl border border-slate-800/80 bg-slate-900/70 p-4 shadow-lg shadow-black/20">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="relative flex-1">
            <SearchIcon className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search candidates by name, email, role, filename, or skill..."
              aria-label="Search candidates"
              className="w-full rounded-xl border border-slate-700/80 bg-slate-950/70 py-2.5 pl-10 pr-4 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <select
              aria-label="Filter by target role"
              value={roleFilter}
              onChange={(e) => setRoleFilter(e.target.value)}
              className="rounded-xl border border-slate-700/80 bg-slate-950/70 px-3 py-2 text-xs font-medium text-slate-200 focus:border-indigo-500 focus:outline-none"
            >
              <option value="">All Roles</option>
              {uniqueRoles.map((role) => (
                <option key={role} value={role}>
                  {role}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter by minimum score"
              value={minScore}
              onChange={(e) => setMinScore(Number(e.target.value))}
              className="rounded-xl border border-slate-700/80 bg-slate-950/70 px-3 py-2 text-xs font-medium text-slate-200 focus:border-indigo-500 focus:outline-none"
            >
              <option value={0}>All Scores</option>
              <option value={50}>Score ≥ 50%</option>
              <option value={75}>Strong Fit ≥ 75%</option>
            </select>

            <select
              aria-label="Sort candidates"
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              className="rounded-xl border border-slate-700/80 bg-slate-950/70 px-3 py-2 text-xs font-medium text-slate-200 focus:border-indigo-500 focus:outline-none"
            >
              <option value="score_desc">Sort: Highest Score</option>
              <option value="newest">Sort: Most Recent</option>
              <option value="exp_desc">Sort: Most Experience</option>
            </select>

            <button
              type="button"
              onClick={onRefresh}
              disabled={loadingResumes}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700/80 bg-slate-800/70 px-3 py-2 text-xs font-medium text-slate-200 transition hover:border-indigo-500/50 hover:text-white disabled:opacity-60"
            >
              <RefreshIcon className={`h-3.5 w-3.5 ${loadingResumes ? "animate-spin" : ""}`} />
              {loadingResumes ? "Syncing..." : "Refresh"}
            </button>

            {compareIds.length >= 2 && (
              <button
                type="button"
                onClick={onOpenCompare}
                className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-blue-600 to-violet-600 px-3.5 py-2 text-xs font-semibold text-white shadow-md shadow-indigo-950/50 transition hover:from-blue-500 hover:to-violet-500"
              >
                <CompareIcon className="h-3.5 w-3.5" />
                Compare ({compareIds.length})
              </button>
            )}
          </div>
        </div>
      </section>

      {/* Candidate Table / Empty State */}
      {filteredResumes.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-800 bg-slate-900/50 p-12 text-center">
          <UsersIcon className="h-10 w-10 text-slate-600" />
          <h3 className="mt-3 text-base font-semibold text-slate-200">No matching candidates found</h3>
          <p className="mt-1 max-w-md text-xs text-slate-400">
            {resumes.length === 0
              ? "Upload resumes on the Resume Upload page to analyze skills and rank candidates."
              : "Try clearing your search query or lowering the minimum score filter."}
          </p>
          {resumes.length === 0 && (
            <button
              type="button"
              onClick={onGoUpload}
              className="mt-4 rounded-xl bg-gradient-to-r from-blue-600 to-violet-600 px-4 py-2 text-xs font-semibold text-white"
            >
              Upload Resume
            </button>
          )}
        </div>
      ) : (
        <section className="overflow-hidden rounded-2xl border border-slate-800/80 bg-slate-900/70 shadow-lg shadow-black/20">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-slate-800 bg-slate-950/60 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  <th className="px-3 py-3">Compare</th>
                  <th className="px-3 py-3">Rank</th>
                  <th className="px-3 py-3">Candidate</th>
                  <th className="px-3 py-3">Target Role</th>
                  <th className="px-3 py-3">Match Score</th>
                  <th className="px-3 py-3">Skills</th>
                  <th className="px-3 py-3">Uploaded</th>
                  <th className="px-3 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {filteredResumes.map((r) => {
                  const theme = getScoreTheme(r.match_score);
                  const isCompared = compareIds.includes(r.resume_id);
                  const confirming = confirmDeleteId === r.resume_id;
                  return (
                    <tr
                      key={r.resume_id}
                      className="transition hover:bg-slate-800/35"
                    >
                      <td className="px-3 py-3">
                        <input
                          type="checkbox"
                          checked={isCompared}
                          onChange={() => onToggleCompare(r.resume_id)}
                          aria-label={`Select ${r.candidate_name} for comparison`}
                          className="h-4 w-4 rounded border-slate-600 bg-slate-950 text-indigo-500 focus:ring-indigo-500"
                        />
                      </td>
                      <td className="px-3 py-3">
                        <span
                          className={`inline-flex h-7 min-w-[2rem] items-center justify-center rounded-lg px-2 text-xs font-bold tabular-nums ${
                            r.rank === 1
                              ? "bg-gradient-to-br from-amber-400/20 to-yellow-500/10 text-amber-300 ring-1 ring-amber-400/40"
                              : "bg-slate-800 text-slate-300"
                          }`}
                        >
                          #{r.rank}
                        </span>
                      </td>
                      <td className="px-3 py-3">
                        <button
                          type="button"
                          onClick={() => setSelectedCandidate(r)}
                          className="text-left group"
                        >
                          <div className="font-semibold text-white group-hover:text-indigo-300">
                            {r.candidate_name}
                          </div>
                          <div className="text-xs text-slate-400">
                            {r.candidate_email} • {r.experience_years} yrs exp
                          </div>
                        </button>
                      </td>
                      <td className="px-3 py-3 text-xs text-slate-300">{r.job_role}</td>
                      <td className="px-3 py-3">
                        <div className="w-32 space-y-1.5">
                          <div className="flex items-center justify-between text-xs">
                            <span className={`font-bold tabular-nums ${theme.text}`}>
                              {r.match_score}%
                            </span>
                            <span className={`whitespace-nowrap rounded-full border px-2 py-0.5 text-[10px] font-medium ${theme.badge}`}>
                              {r.recommendation}
                            </span>
                          </div>
                          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-950">
                            <div
                              className={`h-full rounded-full bg-gradient-to-r ${theme.bar}`}
                              style={{ width: `${Math.max(4, Number(r.match_score || 0))}%` }}
                            />
                          </div>
                        </div>
                      </td>
                      <td className="px-3 py-3">
                        <div className="flex max-w-[230px] flex-wrap gap-1">
                          {(r.matched_skills || []).slice(0, 4).map((skill) => (
                            <span
                              key={skill}
                              className="whitespace-nowrap rounded-md border border-emerald-500/25 bg-emerald-500/10 px-1.5 py-0.5 text-[11px] text-emerald-300"
                            >
                              {skill}
                            </span>
                          ))}
                          {(r.matched_skills || []).length > 4 && (
                            <span className="whitespace-nowrap rounded-md bg-slate-800 px-1.5 py-0.5 text-[11px] text-slate-400">
                              +{r.matched_skills.length - 4}
                            </span>
                          )}
                          {(r.missing_skills || []).slice(0, 2).map((skill) => (
                            <span
                              key={`miss-${skill}`}
                              className="whitespace-nowrap rounded-md border border-amber-500/25 bg-amber-500/10 px-1.5 py-0.5 text-[11px] text-amber-300"
                            >
                              -{skill}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td className="px-3 py-3 text-xs text-slate-400">
                        <div className="max-w-[125px] truncate font-medium text-slate-300">
                          {r.filename}
                        </div>
                        <div className="whitespace-nowrap text-[11px] text-slate-500">
                          {formatDateTime(r.uploaded_at)} • {r.processing_ms} ms
                        </div>
                      </td>
                      <td className="px-3 py-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => setSelectedCandidate(r)}
                            title="View candidate profile"
                            aria-label={`View ${r.candidate_name}`}
                            className="rounded-lg border border-slate-700/80 bg-slate-800/70 p-1.5 text-slate-300 transition hover:border-indigo-500/50 hover:text-white"
                          >
                            <EyeIcon className="h-4 w-4" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDeleteClick(r.resume_id, r.candidate_name)}
                            title={confirming ? "Click again to confirm delete" : "Delete candidate"}
                            aria-label={`Delete ${r.candidate_name}`}
                            className={`rounded-lg border px-2 py-1.5 text-xs font-medium transition ${
                              confirming
                                ? "border-rose-500 bg-rose-600 text-white"
                                : "border-rose-500/30 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20"
                            }`}
                          >
                            {confirming ? "Confirm" : <TrashIcon className="h-4 w-4" />}
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Candidate Profile Slide-over Drawer */}
      {selectedCandidate && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/65 backdrop-blur-sm">
          <div className="flex h-full w-full max-w-lg flex-col border-l border-slate-800 bg-[#0b1122] shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
              <div>
                <span className="text-xs font-medium text-indigo-400">
                  Rank #{selectedCandidate.rank} Candidate Profile
                </span>
                <h3 className="text-lg font-bold text-white">
                  {selectedCandidate.candidate_name}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setSelectedCandidate(null)}
                aria-label="Close candidate profile"
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <CloseIcon className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 space-y-5 overflow-y-auto p-6">
              <div className="flex items-center justify-between rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
                <div>
                  <p className="text-xs text-slate-400">Target Role</p>
                  <p className="text-sm font-semibold text-white">{selectedCandidate.job_role}</p>
                  <p className="mt-1 text-xs text-slate-400">{selectedCandidate.recommendation}</p>
                </div>
                <div className="text-right">
                  <span
                    className={`inline-block rounded-full border px-3.5 py-1 text-base font-bold tabular-nums ${
                      getScoreTheme(selectedCandidate.match_score).badge
                    }`}
                  >
                    {selectedCandidate.match_score}%
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                  <span className="text-slate-400">Email</span>
                  <div className="mt-1 truncate font-medium text-slate-200">
                    {selectedCandidate.candidate_email}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                  <span className="text-slate-400">Phone</span>
                  <div className="mt-1 truncate font-medium text-slate-200">
                    {selectedCandidate.candidate_phone}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                  <span className="text-slate-400">Experience</span>
                  <div className="mt-1 font-medium text-slate-200">
                    {selectedCandidate.experience_years} years
                  </div>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                  <span className="text-slate-400">Education</span>
                  <div className="mt-1 truncate font-medium text-slate-200" title={selectedCandidate.education}>
                    {selectedCandidate.education}
                  </div>
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Score Breakdown &amp; Explanation
                  </h4>
                  <span className="text-xs font-semibold text-indigo-300 tabular-nums">
                    {selectedCandidate.skill_coverage_pct ?? 0}% skill coverage
                  </span>
                </div>
                {selectedCandidate.score_breakdown && (
                  <div className="grid grid-cols-4 gap-2 text-center text-[11px] tabular-nums">
                    <div className="rounded-lg bg-slate-900/90 p-2">
                      <div className="text-slate-400">Skills</div>
                      <div className="font-bold text-white">
                        {selectedCandidate.score_breakdown.required_skills_score}/55
                      </div>
                    </div>
                    <div className="rounded-lg bg-slate-900/90 p-2">
                      <div className="text-slate-400">Evidence</div>
                      <div className="font-bold text-emerald-300">
                        {selectedCandidate.score_breakdown.evidence_score}/15
                      </div>
                    </div>
                    <div className="rounded-lg bg-slate-900/90 p-2">
                      <div className="text-slate-400">Experience</div>
                      <div className="font-bold text-blue-300">
                        {selectedCandidate.score_breakdown.experience_score}/25
                      </div>
                    </div>
                    <div className="rounded-lg bg-slate-900/90 p-2">
                      <div className="text-slate-400">Profile</div>
                      <div className="font-bold text-violet-300">
                        {selectedCandidate.score_breakdown.profile_score}/5
                      </div>
                    </div>
                  </div>
                )}
                <p className="text-xs leading-relaxed text-slate-200">
                  {selectedCandidate.score_explanation || selectedCandidate.summary}
                </p>
              </div>

              <div>
                <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Matched Required Skills ({(selectedCandidate.matched_skills || []).length})
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {(selectedCandidate.matched_skills || []).length ? (
                    selectedCandidate.matched_skills.map((s) => (
                      <span
                        key={s}
                        className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-xs text-emerald-300"
                      >
                        {s}
                      </span>
                    ))
                  ) : (
                    <span className="text-xs text-slate-500">None matched</span>
                  )}
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Evidenced Skills ({(selectedCandidate.evidenced_skills || []).length})
                  </h4>
                  <div className="flex flex-wrap gap-1.5">
                    {(selectedCandidate.evidenced_skills || []).length ? (
                      selectedCandidate.evidenced_skills.map((s) => (
                        <span
                          key={s}
                          className="rounded-lg border border-emerald-500/25 bg-emerald-500/10 px-2 py-0.5 text-[11px] text-emerald-300"
                        >
                          {s}
                        </span>
                      ))
                    ) : (
                      <span className="text-xs text-slate-500">None evidenced</span>
                    )}
                  </div>
                </div>
                <div>
                  <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Listed-Only Skills ({(selectedCandidate.listed_only_skills || []).length})
                  </h4>
                  <div className="flex flex-wrap gap-1.5">
                    {(selectedCandidate.listed_only_skills || []).length ? (
                      selectedCandidate.listed_only_skills.map((s) => (
                        <span
                          key={s}
                          className="rounded-lg border border-blue-500/25 bg-blue-500/10 px-2 py-0.5 text-[11px] text-blue-300"
                        >
                          {s}
                        </span>
                      ))
                    ) : (
                      <span className="text-xs text-slate-500">None</span>
                    )}
                  </div>
                </div>
              </div>

              <div>
                <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Missing Required Skills &amp; Gaps ({(selectedCandidate.missing_skills || []).length})
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {(selectedCandidate.missing_skills || []).length ? (
                    selectedCandidate.missing_skills.map((s) => (
                      <span
                        key={s}
                        className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 text-xs text-amber-300"
                      >
                        {s}
                      </span>
                    ))
                  ) : (
                    <span className="text-xs text-emerald-400">No missing skills</span>
                  )}
                </div>
              </div>

              {(selectedCandidate.strengths?.length > 0 || selectedCandidate.weaknesses?.length > 0) && (
                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-2 text-xs">
                  {selectedCandidate.strengths?.length > 0 && (
                    <div>
                      <span className="font-semibold text-emerald-300">Key Strengths:</span>
                      <ul className="mt-1 space-y-1 text-slate-300">
                        {selectedCandidate.strengths.map((st, idx) => (
                          <li key={idx}>• {st}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {selectedCandidate.weaknesses?.length > 0 && (
                    <div>
                      <span className="font-semibold text-amber-300">Skill &amp; Profile Gaps:</span>
                      <ul className="mt-1 space-y-1 text-slate-400">
                        {selectedCandidate.weaknesses.map((wk, idx) => (
                          <li key={idx}>• {wk}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}

              <div>
                <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  All Extracted Resume Skills
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {(selectedCandidate.extracted_skills || []).map((s) => (
                    <span
                      key={s}
                      className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-300"
                    >
                      {s}
                    </span>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3 text-[11px] text-slate-400">
                <div>File: {selectedCandidate.filename}</div>
                <div className="truncate">S3 Key: {selectedCandidate.s3_key}</div>
                <div>
                  Analyzed: {formatDateTime(selectedCandidate.uploaded_at)} ({selectedCandidate.processing_ms} ms)
                </div>
              </div>
            </div>

            <div className="flex items-center gap-3 border-t border-slate-800 px-6 py-4">
              <button
                type="button"
                onClick={() => onToggleCompare(selectedCandidate.resume_id)}
                className="flex-1 rounded-xl border border-indigo-500/40 bg-indigo-500/15 py-2.5 text-xs font-semibold text-indigo-200 transition hover:bg-indigo-500/25"
              >
                {compareIds.includes(selectedCandidate.resume_id)
                  ? "Remove from Compare"
                  : "Add to Compare"}
              </button>
              <button
                type="button"
                onClick={() => handleDeleteClick(selectedCandidate.resume_id, selectedCandidate.candidate_name)}
                className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs font-semibold text-rose-300 transition hover:bg-rose-500/20"
              >
                {confirmDeleteId === selectedCandidate.resume_id ? "Confirm Delete" : "Delete"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
