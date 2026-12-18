import React, { useMemo } from "react";
import { formatDateTime, getScoreTheme } from "../utils/formatters.js";
import {
  ActivityIcon,
  AlertCircleIcon,
  AwardIcon,
  ChatIcon,
  FileTextIcon,
  RefreshIcon,
  SparklesIcon,
  UploadCloudIcon,
  UsersIcon
} from "./Icons.jsx";

export default function DashboardView({
  resumes,
  analytics,
  loadingResumes,
  resumesError,
  onRefresh,
  onNavigate,
  onInspectCandidate
}) {
  const recentUploads = useMemo(() => {
    return [...resumes]
      .sort((a, b) => new Date(b.uploaded_at || 0) - new Date(a.uploaded_at || 0))
      .slice(0, 5);
  }, [resumes]);

  const pool = analytics || {
    total_candidates: resumes.length,
    fit_distribution: { strong_fit: 0, moderate_fit: 0, weak_fit: 0 },
    score_buckets: [
      { label: "90–100%", sub: "Elite Fit", count: 0 },
      { label: "75–89%", sub: "Strong Fit", count: 0 },
      { label: "50–74%", sub: "Moderate Fit", count: 0 },
      { label: "0–49%", sub: "Weak Fit", count: 0 }
    ],
    average_match_score: 0,
    average_experience_years: 0,
    average_skill_coverage_pct: 0,
    most_matched_skills: [],
    most_missing_skills: [],
    skill_gap_distribution: [
      { label: "0 missing", count: 0 },
      { label: "1–2 missing", count: 0 },
      { label: "3+ missing", count: 0 }
    ],
    ranking_insights: [],
    skill_coverage_insights: []
  };

  const total = pool.total_candidates || 0;
  const fit = pool.fit_distribution || { strong_fit: 0, moderate_fit: 0, weak_fit: 0 };
  const maxBucket = Math.max(1, ...(pool.score_buckets || []).map((b) => b.count || 0));
  const maxGapBucket = Math.max(1, ...(pool.skill_gap_distribution || []).map((b) => b.count || 0));

  if (loadingResumes && resumes.length === 0) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[1, 2, 3, 4].map((n) => (
            <div
              key={n}
              className="h-32 animate-pulse rounded-2xl border border-slate-800/80 bg-slate-900/60"
            />
          ))}
        </div>
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="h-72 animate-pulse rounded-2xl border border-slate-800/80 bg-slate-900/60 lg:col-span-7" />
          <div className="h-72 animate-pulse rounded-2xl border border-slate-800/80 bg-slate-900/60 lg:col-span-5" />
        </div>
      </div>
    );
  }

  const kpis = [
    {
      label: "Total Candidates Analyzed",
      value: total,
      sub: total === 1 ? "1 candidate in pool" : `${total} candidates in pool`,
      icon: UsersIcon,
      accent: "from-blue-500/20 to-indigo-500/10 text-blue-400 ring-blue-500/30"
    },
    {
      label: "Fit Distribution",
      value: `${fit.strong_fit} / ${fit.moderate_fit} / ${fit.weak_fit}`,
      sub: "Strong (≥75%) • Moderate • Weak (<50%)",
      icon: AwardIcon,
      accent: "from-emerald-500/20 to-teal-500/10 text-emerald-400 ring-emerald-500/30"
    },
    {
      label: "Average Match Score",
      value: `${pool.average_match_score}%`,
      sub: `Avg required-skill coverage: ${pool.average_skill_coverage_pct}%`,
      icon: ActivityIcon,
      accent: "from-violet-500/20 to-purple-500/10 text-violet-400 ring-violet-500/30"
    },
    {
      label: "Avg Relevant Experience",
      value: `${pool.average_experience_years} yrs`,
      sub: recentUploads[0] ? `Latest upload: ${formatDateTime(recentUploads[0].uploaded_at)}` : "No uploads yet",
      icon: UploadCloudIcon,
      accent: "from-cyan-500/20 to-blue-500/10 text-cyan-400 ring-cyan-500/30"
    }
  ];

  const bucketColors = [
    "from-emerald-500 to-teal-400",
    "from-blue-500 to-indigo-400",
    "from-amber-500 to-orange-400",
    "from-rose-500 to-pink-500"
  ];

  return (
    <div className="space-y-6">
      {resumesError && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-200"
        >
          <div className="flex items-center gap-2">
            <AlertCircleIcon className="h-4 w-4 shrink-0 text-rose-400" />
            <span>Failed to load analytics: {resumesError}</span>
          </div>
          <button
            type="button"
            onClick={onRefresh}
            className="inline-flex items-center gap-1.5 rounded-lg border border-rose-400/40 bg-rose-500/20 px-3 py-1 font-medium text-white hover:bg-rose-500/30"
          >
            <RefreshIcon className="h-3.5 w-3.5" />
            Retry
          </button>
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <div
              key={kpi.label}
              className="rounded-2xl border border-slate-800/80 bg-slate-900/70 p-5 shadow-lg shadow-black/20 backdrop-blur transition hover:border-indigo-500/40"
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-medium text-slate-400">{kpi.label}</p>
                  <p className="mt-2 text-2xl font-bold tracking-tight text-white tabular-nums sm:text-3xl">
                    {kpi.value}
                  </p>
                </div>
                <div
                  className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br ring-1 ${kpi.accent}`}
                >
                  <Icon className="h-5 w-5" />
                </div>
              </div>
              <p className="mt-3 truncate text-xs text-slate-400">{kpi.sub}</p>
            </div>
          );
        })}
      </div>

      {/* Score Distribution + Fit Breakdown & Insights */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Candidate Score Distribution Chart */}
        <section className="rounded-2xl border border-slate-800/80 bg-slate-900/70 p-6 shadow-lg shadow-black/20 lg:col-span-7">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-white">Candidate Score Distribution</h2>
              <p className="text-xs text-slate-400">
                Real-time histogram across fit thresholds and recommendation tiers
              </p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate("candidates")}
              className="rounded-lg border border-slate-700/80 bg-slate-800/70 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-indigo-500/50 hover:text-white"
            >
              View Rankings
            </button>
          </div>

          {total === 0 ? (
            <div className="flex h-52 flex-col items-center justify-center rounded-xl border border-dashed border-slate-800 bg-slate-950/40 p-6 text-center">
              <p className="text-sm font-medium text-slate-300">No candidate analytics yet</p>
              <p className="mt-1 text-xs text-slate-500">
                Upload resumes to generate real-time score distributions and skill-gap analytics.
              </p>
              <button
                type="button"
                onClick={() => onNavigate("upload")}
                className="mt-4 rounded-xl bg-gradient-to-r from-blue-600 to-violet-600 px-4 py-2 text-xs font-semibold text-white transition hover:from-blue-500 hover:to-violet-500"
              >
                Upload First Resume
              </button>
            </div>
          ) : (
            <div className="space-y-4">
              {pool.score_buckets.map((bucket, idx) => {
                const pctOfPool = Math.round((bucket.count / total) * 100);
                const widthPct =
                  bucket.count === 0 ? 0 : Math.max(8, Math.round((bucket.count / maxBucket) * 100));
                return (
                  <div key={bucket.label} className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-slate-200 tabular-nums">{bucket.label}</span>
                        <span className="text-slate-400">• {bucket.sub}</span>
                      </div>
                      <span className="font-medium text-slate-300 tabular-nums">
                        {bucket.count} candidate{bucket.count === 1 ? "" : "s"} ({pctOfPool}%)
                      </span>
                    </div>
                    <div className="h-3 w-full overflow-hidden rounded-full bg-slate-950/80 ring-1 ring-slate-800/80">
                      <div
                        className={`h-full rounded-full bg-gradient-to-r ${bucketColors[idx] || bucketColors[0]} transition-all duration-500`}
                        style={{ width: `${widthPct}%` }}
                      />
                    </div>
                  </div>
                );
              })}

              {/* Strong / Moderate / Weak Fit Segmented Bar */}
              <div className="border-t border-slate-800/80 pt-4">
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-medium text-slate-300">Fit Tier Proportions</span>
                  <span className="text-slate-400">
                    Strong {fit.strong_fit} • Moderate {fit.moderate_fit} • Weak {fit.weak_fit}
                  </span>
                </div>
                <div className="flex h-3 w-full overflow-hidden rounded-full bg-slate-950 ring-1 ring-slate-800">
                  {fit.strong_fit > 0 && (
                    <div
                      className="bg-emerald-500"
                      style={{ width: `${(fit.strong_fit / total) * 100}%` }}
                      title={`Strong Fit: ${fit.strong_fit}`}
                    />
                  )}
                  {fit.moderate_fit > 0 && (
                    <div
                      className="bg-amber-500"
                      style={{ width: `${(fit.moderate_fit / total) * 100}%` }}
                      title={`Moderate Fit: ${fit.moderate_fit}`}
                    />
                  )}
                  {fit.weak_fit > 0 && (
                    <div
                      className="bg-rose-500"
                      style={{ width: `${(fit.weak_fit / total) * 100}%` }}
                      title={`Weak Fit: ${fit.weak_fit}`}
                    />
                  )}
                </div>
              </div>
            </div>
          )}
        </section>

        {/* Recent Analysis Activity */}
        <section className="flex flex-col rounded-2xl border border-slate-800/80 bg-slate-900/70 p-6 shadow-lg shadow-black/20 lg:col-span-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-white">Recent Analysis Activity</h2>
              <p className="text-xs text-slate-400">Latest resume parsing &amp; scoring events</p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate("chat")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-500/30 bg-indigo-500/10 px-2.5 py-1.5 text-xs font-medium text-indigo-300 transition hover:bg-indigo-500/20"
            >
              <ChatIcon className="h-3.5 w-3.5" />
              Ask Copilot
            </button>
          </div>

          {recentUploads.length === 0 ? (
            <div className="flex flex-1 flex-col items-center justify-center rounded-xl border border-dashed border-slate-800 bg-slate-950/40 p-6 text-center">
              <FileTextIcon className="h-8 w-8 text-slate-600" />
              <p className="mt-2 text-xs text-slate-400">
                Recent upload and parsing logs will appear here.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {recentUploads.map((item) => {
                const theme = getScoreTheme(item.match_score);
                return (
                  <button
                    key={item.resume_id}
                    type="button"
                    onClick={() => onInspectCandidate(item)}
                    className="flex w-full items-center justify-between gap-3 rounded-xl border border-slate-800/80 bg-slate-950/50 p-3 text-left transition hover:border-indigo-500/40 hover:bg-slate-900"
                  >
                    <div className="min-w-0">
                      <div className="truncate text-sm font-semibold text-white">
                        {item.candidate_name}
                      </div>
                      <div className="truncate text-xs text-slate-400">
                        {item.filename} • {item.job_role}
                      </div>
                      <div className="mt-1 text-[11px] text-slate-500">
                        {formatDateTime(item.uploaded_at)} • {item.experience_years} yrs • {item.processing_ms} ms
                      </div>
                    </div>
                    <span
                      className={`shrink-0 rounded-full border px-2.5 py-1 text-xs font-semibold tabular-nums ${theme.badge}`}
                    >
                      {item.match_score}%
                    </span>
                  </button>
                );
              })}
            </div>
          )}
        </section>
      </div>

      {/* Role-Level Skill Gap Analytics (Most Matched, Most Missing, Gap Distribution) */}
      <div className="grid gap-6 lg:grid-cols-12">
        <section className="rounded-2xl border border-slate-800/80 bg-slate-900/70 p-6 shadow-lg shadow-black/20 lg:col-span-4">
          <h2 className="text-sm font-semibold text-white">Most Frequently Matched Skills</h2>
          <p className="mb-4 text-xs text-slate-400">Required skills present across candidate pool</p>
          {pool.most_matched_skills.length === 0 ? (
            <p className="text-xs text-slate-500">No matched skill data available yet.</p>
          ) : (
            <div className="space-y-3">
              {pool.most_matched_skills.map((row) => (
                <div key={row.skill} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium text-slate-200">{row.skill}</span>
                    <span className="text-emerald-300 tabular-nums">
                      {row.count}/{total} ({row.pct}%)
                    </span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-950">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-emerald-500 to-teal-400"
                      style={{ width: `${Math.max(6, row.pct)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="rounded-2xl border border-slate-800/80 bg-slate-900/70 p-6 shadow-lg shadow-black/20 lg:col-span-4">
          <h2 className="text-sm font-semibold text-white">Most Frequently Missing Skills</h2>
          <p className="mb-4 text-xs text-slate-400">Top required-skill bottlenecks across candidates</p>
          {pool.most_missing_skills.length === 0 ? (
            <p className="text-xs text-slate-500">
              {total === 0 ? "No candidates analyzed yet." : "No missing required skills detected."}
            </p>
          ) : (
            <div className="space-y-3">
              {pool.most_missing_skills.map((row) => (
                <div key={row.skill} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium text-slate-200">{row.skill}</span>
                    <span className="text-amber-300 tabular-nums">
                      {row.count}/{total} ({row.pct}%)
                    </span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-950">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-amber-500 to-orange-400"
                      style={{ width: `${Math.max(6, row.pct)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="rounded-2xl border border-slate-800/80 bg-slate-900/70 p-6 shadow-lg shadow-black/20 lg:col-span-4">
          <h2 className="text-sm font-semibold text-white">Skill-Gap Distribution &amp; Insights</h2>
          <p className="mb-4 text-xs text-slate-400">Missing required skills per candidate</p>

          <div className="space-y-2.5">
            {pool.skill_gap_distribution.map((g) => {
              const w = g.count === 0 ? 0 : Math.max(8, Math.round((g.count / maxGapBucket) * 100));
              return (
                <div key={g.label} className="space-y-1">
                  <div className="flex justify-between text-xs">
                    <span className="text-slate-300">{g.label}</span>
                    <span className="font-medium text-slate-200 tabular-nums">{g.count}</span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-950">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-blue-500 to-violet-500"
                      style={{ width: `${w}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>

          {(pool.ranking_insights.length > 0 || pool.skill_coverage_insights.length > 0) && (
            <div className="mt-5 space-y-2 border-t border-slate-800/80 pt-4">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-indigo-300">
                <SparklesIcon className="h-3.5 w-3.5" />
                <span>Ranking &amp; Coverage Insights</span>
              </div>
              <ul className="space-y-1.5 text-xs text-slate-300">
                {[...pool.ranking_insights, ...pool.skill_coverage_insights].map((line, i) => (
                  <li key={i} className="leading-relaxed text-slate-400">
                    • {line}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
