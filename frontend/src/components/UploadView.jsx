import React, { useState } from "react";
import { formatBytes, getScoreTheme } from "../utils/formatters.js";
import {
  AlertCircleIcon,
  CheckIcon,
  CloseIcon,
  FileTextIcon,
  SparklesIcon,
  UploadCloudIcon
} from "./Icons.jsx";

export default function UploadView({
  jobPresets,
  jobRole,
  setJobRole,
  requiredSkills,
  setRequiredSkills,
  selectedFile,
  setSelectedFile,
  uploadStage,
  uploadStepIndex,
  uploadError,
  uploading,
  lastAnalyzed,
  onSubmit,
  onViewCandidates
}) {
  const [dragActive, setDragActive] = useState(false);

  const handleFiles = (fileList) => {
    const file = fileList?.[0] || null;
    if (file) {
      setSelectedFile(file);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer?.files?.length) {
      handleFiles(e.dataTransfer.files);
    }
  };

  const steps = [
    "1. Request S3 Pre-signed URL",
    "2. Direct Upload to Amazon S3",
    "3. Parse Skills & Rank Candidate"
  ];

  const fileExt = selectedFile
    ? selectedFile.name.split(".").pop()?.toUpperCase() || "FILE"
    : "";

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      {/* Left: Drag-and-Drop Upload Form */}
      <section className="rounded-2xl border border-slate-800/80 bg-slate-900/70 p-6 shadow-lg shadow-black/20 lg:col-span-7">
        <div className="mb-5">
          <h2 className="text-lg font-semibold text-white">Resume Upload &amp; AI Analysis</h2>
          <p className="mt-1 text-xs text-slate-400">
            Resumes upload directly via S3 pre-signed URLs, then Lambda extracts skills and stores ranked results in DynamoDB.
          </p>
        </div>

        {/* Role Presets */}
        <div className="mb-5">
          <span className="mb-2 block text-xs font-medium text-slate-400">Quick Role Presets</span>
          <div className="flex flex-wrap gap-2">
            {jobPresets.map((preset) => {
              const active = jobRole === preset.role;
              return (
                <button
                  key={preset.role}
                  type="button"
                  onClick={() => {
                    setJobRole(preset.role);
                    setRequiredSkills(preset.skills);
                  }}
                  className={`rounded-full border px-3 py-1.5 text-xs font-medium transition ${
                    active
                      ? "border-indigo-500/60 bg-indigo-500/20 text-indigo-200"
                      : "border-slate-700/80 bg-slate-950/60 text-slate-300 hover:border-slate-600 hover:text-white"
                  }`}
                >
                  {preset.role}
                </button>
              );
            })}
          </div>
        </div>

        <form onSubmit={onSubmit} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="upload-job-role" className="mb-1.5 block text-xs font-medium text-slate-300">
                Target Job Role
              </label>
              <input
                id="upload-job-role"
                type="text"
                required
                value={jobRole}
                onChange={(e) => setJobRole(e.target.value)}
                className="w-full rounded-xl border border-slate-700/80 bg-slate-950/70 px-3.5 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
              />
            </div>

            <div>
              <label htmlFor="upload-required-skills" className="mb-1.5 block text-xs font-medium text-slate-300">
                Required Skills (comma-separated)
              </label>
              <input
                id="upload-required-skills"
                type="text"
                required
                value={requiredSkills}
                onChange={(e) => setRequiredSkills(e.target.value)}
                className="w-full rounded-xl border border-slate-700/80 bg-slate-950/70 px-3.5 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
              />
            </div>
          </div>

          {/* Drag-and-Drop Zone */}
          <div>
            <label htmlFor="resume-file-input" className="mb-1.5 block text-xs font-medium text-slate-300">
              Resume Document (.pdf or .txt, max 5 MB)
            </label>
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={handleDrop}
              className={`relative flex flex-col items-center justify-center rounded-2xl border-2 border-dashed p-8 text-center transition ${
                dragActive
                  ? "border-indigo-400 bg-indigo-500/10"
                  : "border-slate-700/80 bg-slate-950/50 hover:border-indigo-500/50"
              }`}
            >
              <input
                id="resume-file-input"
                type="file"
                accept=".pdf,.txt"
                onChange={(e) => handleFiles(e.target.files)}
                className="absolute inset-0 cursor-pointer opacity-0"
              />
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-500/15 text-indigo-400 ring-1 ring-indigo-500/30">
                <UploadCloudIcon className="h-6 w-6" />
              </div>
              <p className="mt-3 text-sm font-medium text-slate-200">
                Drag and drop a resume here, or <span className="text-indigo-400 underline">browse files</span>
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Supports text-based PDF and TXT resumes up to 5 MB
              </p>
            </div>
          </div>

          {/* Selected File Info Card */}
          {selectedFile && (
            <div className="flex items-center justify-between gap-3 rounded-xl border border-slate-700/80 bg-slate-950/70 px-4 py-3">
              <div className="flex min-w-0 items-center gap-3">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-blue-500/15 text-xs font-bold text-blue-300 ring-1 ring-blue-500/30">
                  {fileExt}
                </div>
                <div className="min-w-0">
                  <div className="truncate text-sm font-medium text-white">{selectedFile.name}</div>
                  <div className="text-xs text-slate-400">
                    {formatBytes(selectedFile.size)} • {selectedFile.type || (fileExt === "PDF" ? "application/pdf" : "text/plain")}
                  </div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => {
                  setSelectedFile(null);
                  const el = document.getElementById("resume-file-input");
                  if (el) el.value = "";
                }}
                aria-label="Remove selected file"
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <CloseIcon className="h-4 w-4" />
              </button>
            </div>
          )}

          {/* Upload Progress Stepper */}
          {uploading && (
            <div className="space-y-3 rounded-xl border border-indigo-500/30 bg-indigo-500/10 p-4">
              <div className="flex items-center justify-between text-xs font-medium text-indigo-200">
                <span>{uploadStage || "Processing..."}</span>
                <span className="tabular-nums">{Math.round((uploadStepIndex / 3) * 100)}%</span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-slate-950">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-blue-500 to-violet-500 transition-all duration-300"
                  style={{ width: `${Math.max(15, (uploadStepIndex / 3) * 100)}%` }}
                />
              </div>
              <div className="grid gap-2 sm:grid-cols-3">
                {steps.map((step, idx) => {
                  const stepNum = idx + 1;
                  const done = uploadStepIndex > stepNum;
                  const current = uploadStepIndex === stepNum;
                  return (
                    <div
                      key={step}
                      className={`rounded-lg px-2.5 py-1.5 text-[11px] font-medium ${
                        done
                          ? "bg-emerald-500/15 text-emerald-300"
                          : current
                          ? "bg-indigo-500/25 text-white ring-1 ring-indigo-400/40"
                          : "bg-slate-950/50 text-slate-500"
                      }`}
                    >
                      {step}
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {uploadError && (
            <div
              role="alert"
              className="flex items-center gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-200"
            >
              <AlertCircleIcon className="h-4 w-4 shrink-0 text-rose-400" />
              <span>{uploadError}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={uploading}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-violet-600 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-950/50 transition hover:from-blue-500 hover:to-violet-500 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <SparklesIcon className="h-4 w-4" />
            {uploading ? "Uploading & Analyzing Resume..." : "Upload to S3 & Analyze Candidate"}
          </button>
        </form>
      </section>

      {/* Right: Analysis Status Panel */}
      <section className="rounded-2xl border border-slate-800/80 bg-slate-900/70 p-6 shadow-lg shadow-black/20 lg:col-span-5">
        <h3 className="text-base font-semibold text-white">Analysis Status &amp; Result</h3>
        <p className="mt-1 text-xs text-slate-400">
          Real-time parsing summary returned from Lambda &amp; stored in DynamoDB.
        </p>

        {!lastAnalyzed ? (
          <div className="mt-6 flex h-72 flex-col items-center justify-center rounded-2xl border border-dashed border-slate-800 bg-slate-950/40 p-6 text-center">
            <FileTextIcon className="h-9 w-9 text-slate-600" />
            <p className="mt-3 text-sm font-medium text-slate-300">Ready for resume ingestion</p>
            <p className="mt-1 text-xs text-slate-500">
              Select a role, drop a PDF or TXT resume, and launch the S3 pre-signed upload pipeline.
            </p>
          </div>
        ) : (
          <div className="mt-5 space-y-4">
            <div className="flex items-center justify-between rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3">
              <div className="flex items-center gap-2 text-xs font-semibold text-emerald-300">
                <CheckIcon className="h-4 w-4" />
                <span>Status: {lastAnalyzed.status || "ANALYZED"}</span>
              </div>
              <span className="text-xs text-emerald-200 tabular-nums">
                {lastAnalyzed.processing_ms} ms
              </span>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h4 className="text-base font-bold text-white">{lastAnalyzed.candidate_name}</h4>
                  <p className="text-xs text-slate-400">
                    {lastAnalyzed.candidate_email} • {lastAnalyzed.experience_years} yrs exp
                  </p>
                  <p className="mt-1 text-xs text-indigo-300">{lastAnalyzed.job_role}</p>
                </div>
                <span
                  className={`rounded-full border px-3 py-1 text-sm font-bold tabular-nums ${
                    getScoreTheme(lastAnalyzed.match_score).badge
                  }`}
                >
                  {lastAnalyzed.match_score}%
                </span>
              </div>
              <p className="mt-3 text-xs leading-relaxed text-slate-300">{lastAnalyzed.summary}</p>
            </div>

            <div>
              <p className="mb-1.5 text-xs font-medium text-slate-400">Matched Skills</p>
              <div className="flex flex-wrap gap-1.5">
                {(lastAnalyzed.matched_skills || []).length ? (
                  lastAnalyzed.matched_skills.map((skill) => (
                    <span
                      key={skill}
                      className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-xs text-emerald-300"
                    >
                      {skill}
                    </span>
                  ))
                ) : (
                  <span className="text-xs text-slate-500">None</span>
                )}
              </div>
            </div>

            <div>
              <p className="mb-1.5 text-xs font-medium text-slate-400">Missing Skills</p>
              <div className="flex flex-wrap gap-1.5">
                {(lastAnalyzed.missing_skills || []).length ? (
                  lastAnalyzed.missing_skills.map((skill) => (
                    <span
                      key={skill}
                      className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-xs text-amber-300"
                    >
                      {skill}
                    </span>
                  ))
                ) : (
                  <span className="text-xs text-emerald-400">Full skill coverage</span>
                )}
              </div>
            </div>

            <button
              type="button"
              onClick={onViewCandidates}
              className="w-full rounded-xl border border-slate-700 bg-slate-800/80 py-2.5 text-xs font-semibold text-white transition hover:border-indigo-500/50 hover:bg-slate-800"
            >
              Open Candidate Ranking Table
            </button>
          </div>
        )}
      </section>
    </div>
  );
}
