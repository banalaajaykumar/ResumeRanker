import React, { useMemo } from "react";
import { getScoreTheme } from "../utils/formatters.js";
import { AlertCircleIcon, AwardIcon, CheckIcon, CompareIcon } from "./Icons.jsx";

function analyzeComparisonVerdict(comparedResumes) {
  if (comparedResumes.length < 2) return null;
  const sorted = [...comparedResumes].sort(
    (a, b) => Number(b.match_score || 0) - Number(a.match_score || 0)
  );
  const top = sorted[0];
  const second = sorted[1];

  const missingInfoCandidates = sorted
    .map((c) => {
      const missingFields = [];
      if (Number(c.experience_years || 0) === 0) missingFields.push("verified employment dates");
      if (!c.education || c.education === "Not specified") missingFields.push("education");
      if ((c.score_breakdown?.required_count ?? (c.required_skills || []).length) === 0) {
        missingFields.push("required skills criteria");
      }
      return missingFields.length ? `${c.candidate_name} (missing ${missingFields.join(", ")})` : null;
    })
    .filter(Boolean);

  const scoreDiff = Number(top.match_score || 0) - Number(second.match_score || 0);
  const topSb = top.score_breakdown || {};
  const secSb = second.score_breakdown || {};

  const deltaNotes = [];
  const skillDelta = Number(topSb.required_skills_score || 0) - Number(secSb.required_skills_score || 0);
  const evidDelta = Number(topSb.evidence_score || 0) - Number(secSb.evidence_score || 0);
  const expDelta = Number(topSb.experience_score || 0) - Number(secSb.experience_score || 0);
  if (skillDelta !== 0) deltaNotes.push(`Required Skills ${skillDelta > 0 ? `+${skillDelta}` : skillDelta} pts`);
  if (evidDelta !== 0) deltaNotes.push(`Practical Evidence ${evidDelta > 0 ? `+${evidDelta}` : evidDelta} pts`);
  if (expDelta !== 0) deltaNotes.push(`Relevant Experience ${expDelta > 0 ? `+${expDelta}` : expDelta} pts`);

  if (missingInfoCandidates.length > 0) {
    return {
      canDeclareWinner: false,
      title: "Overall Winner Not Declared — Incomplete Candidate Information",
      reason: `Cannot reliably declare an overall winner because important evaluation details are unavailable for: ${missingInfoCandidates.join("; ")}.`,
      deltaSummary:
        deltaNotes.length > 0
          ? `Observed score difference (${top.candidate_name} ${top.match_score}% vs ${second.candidate_name} ${second.match_score}%): ${deltaNotes.join(", ")}.`
          : `Both candidates currently share ${top.match_score}% overall match score.`
    };
  }

  if (scoreDiff === 0) {
    return {
      canDeclareWinner: false,
      title: `Score Tie (${top.match_score}%) — Deterministic Tie-Breaker Applies`,
      reason: `${top.candidate_name} and ${second.candidate_name} tied at ${top.match_score}%. Ranking order (#${top.rank} vs #${second.rank}) is resolved by verified work experience (${top.experience_years} vs ${second.experience_years} yrs) and practical skill evidence.`,
      deltaSummary: deltaNotes.join(", ")
    };
  }

  return {
    canDeclareWinner: true,
    title: `Leading Candidate: ${top.candidate_name} (${top.match_score}% vs ${second.match_score}%)`,
    reason: `${top.candidate_name} leads #${second.rank} ${second.candidate_name} by ${scoreDiff} point(s) with complete profile and employment verification.`,
    deltaSummary: deltaNotes.length > 0 ? `Key drivers: ${deltaNotes.join(", ")}.` : ""
  };
}

export default function CompareView({
  resumes,
  comparedResumes,
  compareIds,
  onToggleCompare,
  onClearCompare,
  onGoUpload
}) {
  const verdict = useMemo(() => analyzeComparisonVerdict(comparedResumes), [comparedResumes]);

  return (
    <div className="space-y-6">
      {/* Selector Bar */}
      <section className="rounded-2xl border border-slate-800/80 bg-slate-900/70 p-5 shadow-lg shadow-black/20">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-white">Candidate Comparison Matrix</h2>
            <p className="text-xs text-slate-400">
              Select 2 or more candidates to compare match scores, evidenced vs listed skills, gaps, experience, and strengths/weaknesses.
            </p>
          </div>
          {compareIds.length > 0 && (
            <button
              type="button"
              onClick={onClearCompare}
              className="rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs font-medium text-slate-300 hover:text-white"
            >
              Clear Selection ({compareIds.length})
            </button>
          )}
        </div>

        {resumes.length === 0 ? (
          <div className="mt-4 rounded-xl border border-dashed border-slate-800 bg-slate-950/40 p-6 text-center">
            <p className="text-xs text-slate-400">No candidates uploaded yet.</p>
            <button
              type="button"
              onClick={onGoUpload}
              className="mt-3 rounded-xl bg-gradient-to-r from-blue-600 to-violet-600 px-4 py-2 text-xs font-semibold text-white"
            >
              Upload Resumes
            </button>
          </div>
        ) : (
          <div className="mt-4 flex flex-wrap gap-2">
            {resumes.map((r) => {
              const selected = compareIds.includes(r.resume_id);
              return (
                <button
                  key={r.resume_id}
                  type="button"
                  onClick={() => onToggleCompare(r.resume_id)}
                  className={`inline-flex items-center gap-2 rounded-xl border px-3 py-1.5 text-xs font-medium transition ${
                    selected
                      ? "border-indigo-500/60 bg-indigo-500/20 text-white"
                      : "border-slate-700/80 bg-slate-950/60 text-slate-300 hover:border-slate-600"
                  }`}
                >
                  {selected && <CheckIcon className="h-3.5 w-3.5 text-indigo-300" />}
                  <span>{r.candidate_name}</span>
                  <span className="text-slate-400 tabular-nums">({r.match_score}%)</span>
                </button>
              );
            })}
          </div>
        )}
      </section>

      {comparedResumes.length < 2 ? (
        <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-800 bg-slate-900/50 p-12 text-center">
          <CompareIcon className="h-10 w-10 text-slate-600" />
          <h3 className="mt-3 text-base font-semibold text-slate-200">
            Select at least 2 candidates to compare
          </h3>
          <p className="mt-1 text-xs text-slate-400">
            Click two or more candidate chips above or check them in the Candidates table.
          </p>
        </div>
      ) : (
        <>
          {/* Winner / Ranking Difference Banner */}
          {verdict && (
            <section
              className={`rounded-2xl border p-5 shadow-lg shadow-black/20 ${
                verdict.canDeclareWinner
                  ? "border-emerald-500/30 bg-emerald-500/10"
                  : "border-amber-500/30 bg-amber-500/10"
              }`}
            >
              <div className="flex items-start gap-3">
                {verdict.canDeclareWinner ? (
                  <AwardIcon className="mt-0.5 h-5 w-5 shrink-0 text-emerald-400" />
                ) : (
                  <AlertCircleIcon className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
                )}
                <div className="space-y-1">
                  <h3 className="text-sm font-semibold text-white">{verdict.title}</h3>
                  <p className="text-xs leading-relaxed text-slate-200">{verdict.reason}</p>
                  {verdict.deltaSummary && (
                    <p className="text-xs text-slate-300">{verdict.deltaSummary}</p>
                  )}
                </div>
              </div>
            </section>
          )}

          {/* Visual Score & Component Comparison Bars */}
          <section className="rounded-2xl border border-slate-800/80 bg-slate-900/70 p-6 shadow-lg shadow-black/20">
            <h3 className="mb-4 text-sm font-semibold text-white">Visual Score Comparison</h3>
            <div className="space-y-5">
              {comparedResumes.map((c) => {
                const theme = getScoreTheme(c.match_score);
                const sb = c.score_breakdown || {};
                const cov = c.skill_coverage_pct ?? 0;
                return (
                  <div key={c.resume_id} className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-white">
                          #{c.rank} {c.candidate_name}
                        </span>
                        <span className="text-slate-400">
                          • {c.experience_years} yrs ({c.experience_relevance_pct ?? 100}% rel) • {cov}% skill coverage
                        </span>
                      </div>
                      <span className={`font-bold tabular-nums ${theme.text}`}>
                        {c.match_score}% ({c.recommendation})
                      </span>
                    </div>
                    <div className="h-3 w-full overflow-hidden rounded-full bg-slate-950 ring-1 ring-slate-800">
                      <div
                        className={`h-full rounded-full bg-gradient-to-r ${theme.bar} transition-all duration-500`}
                        style={{ width: `${Math.max(4, Number(c.match_score || 0))}%` }}
                      />
                    </div>
                    <div className="flex flex-wrap gap-3 text-[11px] text-slate-400 tabular-nums">
                      <span>Required Skills: {sb.required_skills_score ?? 0}/55</span>
                      <span>Evidence: {sb.evidence_score ?? 0}/15</span>
                      <span>Experience: {sb.experience_score ?? 0}/25</span>
                      <span>Profile: {sb.profile_score ?? 0}/5</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>

          {/* Detailed Side-by-Side Candidate Cards */}
          <div
            className={`grid gap-4 md:grid-cols-2 ${
              comparedResumes.length >= 3 ? "xl:grid-cols-3" : ""
            }`}
          >
            {comparedResumes.map((c) => {
              const theme = getScoreTheme(c.match_score);
              const sb = c.score_breakdown || {};
              const prof = c.profile_completeness || {};
              const evidSkills = c.evidenced_skills || [];
              const listedSkills = c.listed_only_skills || [];
              const missingSkills = c.missing_skills || [];
              const cov = c.skill_coverage_pct ?? 0;

              return (
                <article
                  key={c.resume_id}
                  className="flex flex-col justify-between rounded-2xl border border-slate-800/80 bg-slate-900/70 p-5 shadow-lg shadow-black/20"
                >
                  <div className="space-y-4">
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <span className="text-[11px] font-semibold text-indigo-400">
                          Rank #{c.rank} • {c.job_role}
                        </span>
                        <h3 className="text-base font-bold text-white">{c.candidate_name}</h3>
                        <p className="text-xs text-slate-400">{c.candidate_email}</p>
                      </div>
                      <span
                        className={`rounded-full border px-2.5 py-0.5 text-xs font-bold tabular-nums ${theme.badge}`}
                      >
                        {c.match_score}%
                      </span>
                    </div>

                    {/* Metrics Grid */}
                    <div className="grid grid-cols-2 gap-2 text-xs">
                      <div className="rounded-xl bg-slate-950/70 p-2.5">
                        <span className="text-slate-500">Skill Coverage</span>
                        <div className="mt-0.5 font-semibold text-slate-200 tabular-nums">
                          {cov}% ({sb.matched_count ?? (c.matched_skills || []).length}/{sb.required_count ?? (c.required_skills || []).length})
                        </div>
                      </div>
                      <div className="rounded-xl bg-slate-950/70 p-2.5">
                        <span className="text-slate-500">Relevant Experience</span>
                        <div className="mt-0.5 font-semibold text-slate-200 tabular-nums">
                          {c.experience_years} yrs ({c.experience_relevance_pct ?? 100}%)
                        </div>
                      </div>
                      <div className="rounded-xl bg-slate-950/70 p-2.5">
                        <span className="text-slate-500">Profile Completeness</span>
                        <div className="mt-0.5 font-semibold text-slate-200 tabular-nums">
                          {prof.points ?? sb.profile_score ?? 0}/{prof.max_points ?? 5} pts
                        </div>
                      </div>
                      <div className="rounded-xl bg-slate-950/70 p-2.5">
                        <span className="text-slate-500">Evidence Split</span>
                        <div className="mt-0.5 font-semibold text-slate-200 tabular-nums">
                          {evidSkills.length} evid / {listedSkills.length} list
                        </div>
                      </div>
                    </div>

                    <div className="text-xs text-slate-400">
                      <span className="font-medium text-slate-300">Education:</span> {c.education}
                    </div>

                    {/* Evidenced Skills */}
                    <div>
                      <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                        Evidenced Skills ({evidSkills.length})
                      </p>
                      <div className="flex flex-wrap gap-1">
                        {evidSkills.length ? (
                          evidSkills.map((s) => (
                            <span
                              key={s}
                              className="rounded-md border border-emerald-500/25 bg-emerald-500/10 px-2 py-0.5 text-[11px] text-emerald-300"
                            >
                              {s}
                            </span>
                          ))
                        ) : (
                          <span className="text-xs text-slate-500">None evidenced in work/projects</span>
                        )}
                      </div>
                    </div>

                    {/* Listed-Only Skills */}
                    <div>
                      <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                        Listed-Only Skills ({listedSkills.length})
                      </p>
                      <div className="flex flex-wrap gap-1">
                        {listedSkills.length ? (
                          listedSkills.map((s) => (
                            <span
                              key={s}
                              className="rounded-md border border-blue-500/25 bg-blue-500/10 px-2 py-0.5 text-[11px] text-blue-300"
                            >
                              {s}
                            </span>
                          ))
                        ) : (
                          <span className="text-xs text-slate-500">None</span>
                        )}
                      </div>
                    </div>

                    {/* Missing Required Skills */}
                    <div>
                      <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                        Missing Required Skills ({missingSkills.length})
                      </p>
                      <div className="flex flex-wrap gap-1">
                        {missingSkills.length ? (
                          missingSkills.map((s) => (
                            <span
                              key={s}
                              className="rounded-md border border-amber-500/25 bg-amber-500/10 px-2 py-0.5 text-[11px] text-amber-300"
                            >
                              {s}
                            </span>
                          ))
                        ) : (
                          <span className="text-xs text-emerald-400">Full skill coverage</span>
                        )}
                      </div>
                    </div>

                    {/* Strengths & Weaknesses */}
                    {(c.strengths?.length > 0 || c.weaknesses?.length > 0) && (
                      <div className="space-y-2 border-t border-slate-800/80 pt-3 text-xs">
                        {c.strengths?.length > 0 && (
                          <div>
                            <span className="font-semibold text-emerald-300">Strengths:</span>
                            <ul className="mt-1 space-y-0.5 text-slate-300">
                              {c.strengths.slice(0, 2).map((st, idx) => (
                                <li key={idx}>• {st}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                        {c.weaknesses?.length > 0 && (
                          <div>
                            <span className="font-semibold text-amber-300">Weaknesses:</span>
                            <ul className="mt-1 space-y-0.5 text-slate-400">
                              {c.weaknesses.slice(0, 2).map((wk, idx) => (
                                <li key={idx}>• {wk}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}
