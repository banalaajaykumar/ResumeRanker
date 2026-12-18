import React, { useState } from "react";
import { AlertCircleIcon, CheckIcon, ShieldIcon, SparklesIcon } from "./Icons.jsx";

export default function AuthView({
  authMode,
  setAuthMode,
  fullName,
  setFullName,
  email,
  setEmail,
  password,
  setPassword,
  authError,
  setAuthError,
  authLoading,
  onSubmit,
  healthStatus,
  apiConfigured
}) {
  const [showPassword, setShowPassword] = useState(false);

  return (
    <div className="flex min-h-screen flex-col justify-center px-4 py-10 sm:px-6 lg:px-8">
      <div className="mx-auto grid w-full max-w-5xl overflow-hidden rounded-3xl border border-slate-800/80 bg-slate-900/75 shadow-2xl shadow-black/60 backdrop-blur-xl lg:grid-cols-12">
        {/* Left Brand & Value Proposition Panel */}
        <div className="relative flex flex-col justify-between bg-gradient-to-br from-slate-900 via-[#0d152b] to-[#13112b] p-8 lg:col-span-6 lg:p-10">
          <div className="pointer-events-none absolute -right-12 -top-12 h-48 w-48 rounded-full bg-indigo-500/20 blur-3xl" />
          <div className="pointer-events-none absolute -bottom-12 -left-12 h-48 w-48 rounded-full bg-blue-500/15 blur-3xl" />

          <div className="relative">
            <div className="inline-flex items-center gap-2.5 rounded-xl border border-indigo-500/30 bg-indigo-500/10 px-3 py-1.5 text-xs font-medium text-indigo-300">
              <SparklesIcon className="h-4 w-4 text-violet-400" />
              <span>AI Talent Intelligence Platform</span>
            </div>

            <h1 className="mt-6 text-3xl font-bold tracking-tight text-white sm:text-4xl">
              ResumeRanker <span className="bg-gradient-to-r from-blue-400 to-violet-400 bg-clip-text text-transparent">AI</span>
            </h1>
            <p className="mt-3 text-sm leading-relaxed text-slate-300">
              Automate resume screening, skill extraction, candidate ranking, and recruiter Q&amp;A on a secure serverless AWS pipeline.
            </p>

            <div className="mt-8 space-y-4">
              {[
                {
                  title: "Direct S3 Pre-signed Uploads",
                  desc: "Encrypted document ingestion without exposing credentials or proxying bytes."
                },
                {
                  title: "Instant Skill & Fit Scoring",
                  desc: "Rank candidates 0–100% against role skill requirements with clear gap insights."
                },
                {
                  title: "AI Recruiter Copilot",
                  desc: "Compare shortlisted talent and ask natural-language questions across your pool."
                }
              ].map((item) => (
                <div key={item.title} className="flex items-start gap-3">
                  <div className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-blue-500/15 text-blue-400 ring-1 ring-blue-500/30">
                    <CheckIcon className="h-3.5 w-3.5" />
                  </div>
                  <div>
                    <h2 className="text-sm font-semibold text-slate-100">{item.title}</h2>
                    <p className="text-xs text-slate-400">{item.desc}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="relative mt-8 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-5 text-xs text-slate-400">
            <span className="inline-flex items-center gap-1.5">
              <ShieldIcon className="h-4 w-4 text-emerald-400" />
              bcrypt + JWT Security
            </span>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 font-medium ${
                healthStatus === "connected"
                  ? "bg-emerald-500/15 text-emerald-300"
                  : healthStatus === "unconfigured"
                  ? "bg-amber-500/15 text-amber-300"
                  : healthStatus === "checking"
                  ? "bg-slate-800 text-slate-300"
                  : "bg-rose-500/15 text-rose-300"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  healthStatus === "connected"
                    ? "bg-emerald-400"
                    : healthStatus === "unconfigured"
                    ? "bg-amber-400"
                    : healthStatus === "checking"
                    ? "bg-slate-400 animate-pulse"
                    : "bg-rose-400"
                }`}
              />
              {healthStatus === "connected"
                ? "API Connected"
                : healthStatus === "unconfigured"
                ? "Configure VITE_API_BASE_URL"
                : healthStatus === "checking"
                ? "Checking API..."
                : "API Offline"}
            </span>
          </div>
        </div>

        {/* Right Auth Form Panel */}
        <div className="flex flex-col justify-center p-8 lg:col-span-6 lg:p-10">
          {!apiConfigured && (
            <div className="mb-5 flex items-start gap-2.5 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3.5 text-xs text-amber-200">
              <AlertCircleIcon className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
              <div>
                Set <code className="rounded bg-amber-950/60 px-1 py-0.5">VITE_API_BASE_URL</code> in{" "}
                <code className="rounded bg-amber-950/60 px-1 py-0.5">frontend/.env</code> and restart{" "}
                <code className="rounded bg-amber-950/60 px-1 py-0.5">npm run dev</code>.
              </div>
            </div>
          )}

          <div className="mb-6 grid grid-cols-2 rounded-xl border border-slate-800 bg-slate-950/70 p-1">
            <button
              type="button"
              onClick={() => {
                setAuthMode("login");
                setAuthError("");
              }}
              className={`rounded-lg py-2 text-sm font-medium transition ${
                authMode === "login"
                  ? "bg-gradient-to-r from-blue-600 to-violet-600 text-white shadow-md shadow-indigo-950/50"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setAuthMode("register");
                setAuthError("");
              }}
              className={`rounded-lg py-2 text-sm font-medium transition ${
                authMode === "register"
                  ? "bg-gradient-to-r from-blue-600 to-violet-600 text-white shadow-md shadow-indigo-950/50"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Create Account
            </button>
          </div>

          <h2 className="text-xl font-semibold text-white">
            {authMode === "login" ? "Welcome back, recruiter" : "Create your recruiter workspace"}
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            {authMode === "login"
              ? "Sign in with your credentials to access candidate rankings and AI insights."
              : "Register an account secured with bcrypt password hashing and signed JWT sessions."}
          </p>

          {authError && (
            <div
              role="alert"
              className="mt-4 flex items-center gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200"
            >
              <AlertCircleIcon className="h-4 w-4 shrink-0 text-rose-400" />
              <span>{authError}</span>
            </div>
          )}

          <form onSubmit={onSubmit} className="mt-6 space-y-4">
            {authMode === "register" && (
              <div>
                <label htmlFor="auth-fullname" className="mb-1.5 block text-xs font-medium text-slate-300">
                  Full Name
                </label>
                <input
                  id="auth-fullname"
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Alex Recruiter"
                  className="w-full rounded-xl border border-slate-700/80 bg-slate-950/70 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 transition focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                />
              </div>
            )}

            <div>
              <label htmlFor="auth-email" className="mb-1.5 block text-xs font-medium text-slate-300">
                Work Email
              </label>
              <input
                id="auth-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="recruiter@company.com"
                className="w-full rounded-xl border border-slate-700/80 bg-slate-950/70 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 transition focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
              />
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <label htmlFor="auth-password" className="block text-xs font-medium text-slate-300">
                  Password (minimum 6 characters)
                </label>
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  className="text-xs text-indigo-400 hover:text-indigo-300"
                >
                  {showPassword ? "Hide" : "Show"}
                </button>
              </div>
              <input
                id="auth-password"
                type={showPassword ? "text" : "password"}
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••"
                className="w-full rounded-xl border border-slate-700/80 bg-slate-950/70 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 transition focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
              />
            </div>

            <button
              type="submit"
              disabled={authLoading}
              className="mt-2 w-full rounded-xl bg-gradient-to-r from-blue-600 to-violet-600 py-2.5 text-sm font-semibold text-white shadow-lg shadow-indigo-950/50 transition hover:from-blue-500 hover:to-violet-500 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {authLoading
                ? "Authenticating..."
                : authMode === "login"
                ? "Sign In to Workspace"
                : "Create Recruiter Account"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
