import React, { useEffect, useMemo, useState } from "react";
import AuthView from "./components/AuthView.jsx";
import CandidatesView from "./components/CandidatesView.jsx";
import ChatbotView from "./components/ChatbotView.jsx";
import CompareView from "./components/CompareView.jsx";
import DashboardView from "./components/DashboardView.jsx";
import { AlertCircleIcon, CheckIcon, CloseIcon, MenuIcon } from "./components/Icons.jsx";
import Sidebar from "./components/Sidebar.jsx";
import UploadView from "./components/UploadView.jsx";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/+$/, "");

const JOB_PRESETS = [
  {
    role: "AWS Cloud Engineer",
    skills: "Python, AWS, S3, Lambda, API Gateway, DynamoDB, IAM, CloudWatch, AWS SAM"
  },
  {
    role: "Full Stack React Developer",
    skills: "React, JavaScript, Tailwind CSS, Python, REST API, SQL, Git"
  },
  {
    role: "AI / ML Engineer",
    skills: "Python, Machine Learning, NLP, TensorFlow, PyTorch, Pandas, AWS"
  }
];

const DEFAULT_CHAT_SUGGESTIONS = [
  "Why is this candidate ranked first?",
  "Which candidates have the highest practical evidence?",
  "Which skills are most commonly missing?",
  "Who has the most relevant experience?",
  "Compare the top 2 candidates"
];

const PAGE_META = {
  dashboard: {
    title: "Recruitment Overview",
    subtitle: "Candidate metrics, score distribution, and recent pipeline activity"
  },
  candidates: {
    title: "Candidate Ranking",
    subtitle: "Search, filter, inspect candidate profiles, and manage uploaded resumes"
  },
  upload: {
    title: "Resume Management",
    subtitle: "Drag-and-drop upload via S3 pre-signed URLs with instant skill scoring"
  },
  compare: {
    title: "Candidate Comparison",
    subtitle: "Side-by-side fit score, experience, and skill gap evaluation"
  },
  chat: {
    title: "AI Recruiter Assistant",
    subtitle: "Natural-language candidate search and insights powered by Lambda + DynamoDB"
  }
};

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem("resume_ranker_token") || "");
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem("resume_ranker_user");
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });

  // Navigation & layout state
  const [activeTab, setActiveTab] = useState("dashboard");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  // Backend health status
  const [healthStatus, setHealthStatus] = useState("checking");

  // Auth form state
  const [authMode, setAuthMode] = useState("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [authError, setAuthError] = useState("");
  const [authLoading, setAuthLoading] = useState(false);

  // Upload & analyze state
  const [jobRole, setJobRole] = useState(JOB_PRESETS[0].role);
  const [requiredSkills, setRequiredSkills] = useState(JOB_PRESETS[0].skills);
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploadStage, setUploadStage] = useState("");
  const [uploadStepIndex, setUploadStepIndex] = useState(0);
  const [uploadError, setUploadError] = useState("");
  const [uploading, setUploading] = useState(false);
  const [lastAnalyzed, setLastAnalyzed] = useState(null);

  // Candidate dashboard, filters & profile drawer
  const [resumes, setResumes] = useState([]);
  const [analytics, setAnalytics] = useState(null);
  const [loadingResumes, setLoadingResumes] = useState(false);
  const [resumesError, setResumesError] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [minScore, setMinScore] = useState(0);
  const [roleFilter, setRoleFilter] = useState("");
  const [sortBy, setSortBy] = useState("score_desc");
  const [compareIds, setCompareIds] = useState([]);
  const [selectedCandidate, setSelectedCandidate] = useState(null);
  const [actionMessage, setActionMessage] = useState("");

  // Chatbot assistant state
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const [chatSuggestions, setChatSuggestions] = useState(DEFAULT_CHAT_SUGGESTIONS);
  const [chatMessages, setChatMessages] = useState([
    {
      sender: "bot",
      text: "Hello! I am your AI Recruiter Copilot. Upload resumes and ask me questions like 'Who is the top candidate?' or 'Who knows Python and AWS?'."
    }
  ]);

  const apiConfigured = Boolean(API_BASE_URL && !API_BASE_URL.includes("YOUR_API_ID"));

  useEffect(() => {
    if (!apiConfigured) {
      setHealthStatus("unconfigured");
      return;
    }
    fetch(`${API_BASE_URL}/health`)
      .then((res) => (res.ok ? setHealthStatus("connected") : setHealthStatus("error")))
      .catch(() => setHealthStatus("error"));
  }, [apiConfigured]);

  function handleLogout() {
    localStorage.removeItem("resume_ranker_token");
    localStorage.removeItem("resume_ranker_user");
    setToken("");
    setUser(null);
    setResumes([]);
    setAnalytics(null);
    setResumesError("");
    setCompareIds([]);
    setSelectedCandidate(null);
    setLastAnalyzed(null);
    setActionMessage("");
    setAuthMode("login");
    setAuthError("");
    setFullName("");
    setPassword("");
    setActiveTab("dashboard");
  }

  async function apiFetch(path, options = {}) {
    const headers = { ...(options.headers || {}) };
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
    if (options.body && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }
    const response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      if (response.status === 401 && token) {
        handleLogout();
      }
      throw new Error(data.error || `Request failed (${response.status})`);
    }
    return data;
  }

  async function loadResumes() {
    if (!token || !apiConfigured) return;
    setLoadingResumes(true);
    setResumesError("");
    try {
      const data = await apiFetch("/resumes");
      setResumes(data.resumes || []);
      setAnalytics(data.analytics || null);
    } catch (err) {
      setResumesError(err.message);
      setActionMessage(`Could not load resumes: ${err.message}`);
    } finally {
      setLoadingResumes(false);
    }
  }

  useEffect(() => {
    if (token && apiConfigured) {
      loadResumes();
    }
  }, [token, apiConfigured]);

  async function handleAuthSubmit(e) {
    e.preventDefault();
    setAuthError("");
    if (!apiConfigured) {
      setAuthError("Set VITE_API_BASE_URL in frontend/.env first.");
      return;
    }
    setAuthLoading(true);
    try {
      const endpoint = authMode === "register" ? "/auth/register" : "/auth/login";
      const payload =
        authMode === "register" ? { fullName, email, password } : { email, password };
      const data = await apiFetch(endpoint, {
        method: "POST",
        body: JSON.stringify(payload)
      });
      localStorage.setItem("resume_ranker_token", data.token);
      localStorage.setItem("resume_ranker_user", JSON.stringify(data.user));
      setToken(data.token);
      setUser(data.user);
      setPassword("");
    } catch (err) {
      setAuthError(err.message);
    } finally {
      setAuthLoading(false);
    }
  }

  async function handleUploadAndAnalyze(e) {
    e.preventDefault();
    setUploadError("");
    setActionMessage("");
    if (!selectedFile) {
      setUploadError("Please choose or drop a .pdf or .txt resume file.");
      return;
    }
    if (selectedFile.size <= 0) {
      setUploadError("Selected file is empty.");
      return;
    }
    if (selectedFile.size > 5 * 1024 * 1024) {
      setUploadError("Resume file exceeds the 5 MB limit.");
      return;
    }

    setUploading(true);
    try {
      // Step 1: Request S3 Pre-signed PUT URL from Lambda
      setUploadStepIndex(1);
      setUploadStage("1/3 Requesting secure S3 pre-signed URL...");
      const presigned = await apiFetch("/resumes/upload-url", {
        method: "POST",
        body: JSON.stringify({ filename: selectedFile.name, fileSize: selectedFile.size })
      });

      // Step 2: Upload file directly from browser to S3 (or local S3 adapter)
      setUploadStepIndex(2);
      setUploadStage("2/3 Uploading resume directly to S3...");
      const s3Response = await fetch(presigned.uploadUrl, {
        method: "PUT",
        headers: { "Content-Type": presigned.contentType },
        body: selectedFile
      });
      if (!s3Response.ok) {
        throw new Error(`S3 direct upload failed (${s3Response.status}). Check S3 CORS settings.`);
      }

      // Step 3: Trigger Lambda resume parser & ranker behind API Gateway
      setUploadStepIndex(3);
      setUploadStage("3/3 Parsing skills, ranking candidate, and saving to DynamoDB...");
      const analyzed = await apiFetch("/resumes/analyze", {
        method: "POST",
        body: JSON.stringify({
          resumeId: presigned.resumeId,
          s3Key: presigned.s3Key,
          filename: selectedFile.name,
          jobRole,
          requiredSkills
        })
      });

      setLastAnalyzed(analyzed.resume);
      setActionMessage(
        `Analyzed ${analyzed.resume.candidate_name} (${analyzed.resume.match_score}% match in ${analyzed.resume.processing_ms} ms).`
      );
      setSelectedFile(null);
      const inputEl = document.getElementById("resume-file-input");
      if (inputEl) inputEl.value = "";
      await loadResumes();
    } catch (err) {
      setUploadError(err.message);
    } finally {
      setUploading(false);
      setUploadStage("");
      setUploadStepIndex(0);
    }
  }

  async function handleDeleteResume(resumeId, candidateName) {
    setActionMessage("");
    try {
      const data = await apiFetch(`/resumes/${encodeURIComponent(resumeId)}`, { method: "DELETE" });
      setCompareIds((prev) => prev.filter((id) => id !== resumeId));
      setActionMessage(
        data.warning || `Deleted ${candidateName} from S3 and DynamoDB.`
      );
      await loadResumes();
    } catch (err) {
      setActionMessage(`Delete failed: ${err.message}`);
    }
  }

  function toggleCompare(resumeId) {
    setCompareIds((prev) =>
      prev.includes(resumeId) ? prev.filter((id) => id !== resumeId) : [...prev, resumeId]
    );
  }

  async function sendChatMessage(customText) {
    const text = (customText ?? chatInput).trim();
    if (!text || chatLoading) return;

    setChatMessages((prev) => [...prev, { sender: "user", text }]);
    if (!customText) setChatInput("");
    setChatLoading(true);

    try {
      const data = await apiFetch("/chat", {
        method: "POST",
        body: JSON.stringify({ message: text })
      });
      setChatMessages((prev) => [
        ...prev,
        {
          sender: "bot",
          text: data.reply,
          matchedCandidates: data.matchedCandidates || []
        }
      ]);
      if (Array.isArray(data.suggestions) && data.suggestions.length > 0) {
        setChatSuggestions(data.suggestions);
      }
    } catch (err) {
      setChatMessages((prev) => [
        ...prev,
        { sender: "bot", text: `Error querying assistant: ${err.message}` }
      ]);
    } finally {
      setChatLoading(false);
    }
  }

  const filteredResumes = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const list = resumes.filter((r) => {
      if (Number(r.match_score) < Number(minScore)) return false;
      if (roleFilter && r.job_role !== roleFilter) return false;
      if (!q) return true;
      const hay = [
        r.candidate_name,
        r.candidate_email,
        r.job_role,
        r.filename,
        ...(r.extracted_skills || [])
      ]
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });

    if (sortBy === "newest") {
      return [...list].sort((a, b) => new Date(b.uploaded_at || 0) - new Date(a.uploaded_at || 0));
    }
    if (sortBy === "exp_desc") {
      return [...list].sort(
        (a, b) => Number(b.experience_years || 0) - Number(a.experience_years || 0)
      );
    }
    return list;
  }, [resumes, searchQuery, minScore, roleFilter, sortBy]);

  const comparedResumes = useMemo(
    () => resumes.filter((r) => compareIds.includes(r.resume_id)),
    [resumes, compareIds]
  );

  const stats = useMemo(() => {
    if (!resumes.length) {
      return { total: 0, avgScore: 0, topCandidate: "—", strongFits: 0, recentCount: 0 };
    }
    const total = resumes.length;
    const avgScore = Math.round(
      resumes.reduce((sum, r) => sum + Number(r.match_score || 0), 0) / total
    );
    const strongFits = resumes.filter((r) => Number(r.match_score || 0) >= 75).length;
    const cutoff = Date.now() - 24 * 60 * 60 * 1000;
    const recentCount = resumes.filter((r) => {
      const ts = new Date(r.uploaded_at || 0).getTime();
      return !Number.isNaN(ts) && ts >= cutoff;
    }).length;
    const top = resumes[0];
    return {
      total,
      avgScore,
      topCandidate: `${top.candidate_name} (${top.match_score}%)`,
      strongFits,
      recentCount
    };
  }, [resumes]);

  if (!token) {
    return (
      <AuthView
        authMode={authMode}
        setAuthMode={setAuthMode}
        fullName={fullName}
        setFullName={setFullName}
        email={email}
        setEmail={setEmail}
        password={password}
        setPassword={setPassword}
        authError={authError}
        setAuthError={setAuthError}
        authLoading={authLoading}
        onSubmit={handleAuthSubmit}
        healthStatus={healthStatus}
        apiConfigured={apiConfigured}
      />
    );
  }

  const meta = PAGE_META[activeTab] || PAGE_META.dashboard;

  return (
    <div className="flex min-h-screen bg-[#060913] text-slate-100">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
        user={user}
        onLogout={handleLogout}
        compareCount={compareIds.length}
        candidateCount={resumes.length}
        healthStatus={healthStatus}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Bar */}
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-slate-800/80 bg-[#080d1c]/85 px-4 backdrop-blur-xl sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="rounded-lg border border-slate-800 bg-slate-900 p-2 text-slate-300 hover:text-white lg:hidden"
              aria-label="Open navigation menu"
            >
              <MenuIcon className="h-5 w-5" />
            </button>
            <div>
              <h1 className="text-base font-bold tracking-tight text-white sm:text-lg">
                {meta.title}
              </h1>
              <p className="hidden text-xs text-slate-400 sm:block">{meta.subtitle}</p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {activeTab !== "upload" && (
              <button
                type="button"
                onClick={() => setActiveTab("upload")}
                className="rounded-xl bg-gradient-to-r from-blue-600 to-violet-600 px-3.5 py-2 text-xs font-semibold text-white shadow-md shadow-indigo-950/50 transition hover:from-blue-500 hover:to-violet-500"
              >
                + Upload Resume
              </button>
            )}
          </div>
        </header>

        {/* Main Workspace */}
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6">
          {!apiConfigured && (
            <div className="mb-5 flex items-center gap-2.5 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-200">
              <AlertCircleIcon className="h-4 w-4 shrink-0 text-amber-400" />
              <span>
                Set <code>VITE_API_BASE_URL</code> in <code>frontend/.env</code> and restart{" "}
                <code>npm run dev</code>.
              </span>
            </div>
          )}

          {actionMessage && (
            <div className="mb-5 flex items-center justify-between gap-3 rounded-xl border border-indigo-500/30 bg-indigo-500/10 px-4 py-3 text-xs font-medium text-indigo-200">
              <div className="flex items-center gap-2">
                <CheckIcon className="h-4 w-4 shrink-0 text-indigo-400" />
                <span>{actionMessage}</span>
              </div>
              <button
                type="button"
                onClick={() => setActionMessage("")}
                aria-label="Dismiss notification"
                className="rounded p-1 text-indigo-300 hover:bg-indigo-500/20"
              >
                <CloseIcon className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          {activeTab === "dashboard" && (
            <DashboardView
              resumes={resumes}
              analytics={analytics}
              loadingResumes={loadingResumes}
              resumesError={resumesError}
              onRefresh={loadResumes}
              onNavigate={setActiveTab}
              onInspectCandidate={(candidate) => {
                setSelectedCandidate(candidate);
                setActiveTab("candidates");
              }}
            />
          )}

          {activeTab === "candidates" && (
            <CandidatesView
              resumes={resumes}
              filteredResumes={filteredResumes}
              loadingResumes={loadingResumes}
              searchQuery={searchQuery}
              setSearchQuery={setSearchQuery}
              minScore={minScore}
              setMinScore={setMinScore}
              roleFilter={roleFilter}
              setRoleFilter={setRoleFilter}
              sortBy={sortBy}
              setSortBy={setSortBy}
              compareIds={compareIds}
              onToggleCompare={toggleCompare}
              onOpenCompare={() => setActiveTab("compare")}
              onRefresh={loadResumes}
              onDelete={handleDeleteResume}
              onGoUpload={() => setActiveTab("upload")}
              selectedCandidate={selectedCandidate}
              setSelectedCandidate={setSelectedCandidate}
            />
          )}

          {activeTab === "upload" && (
            <UploadView
              jobPresets={JOB_PRESETS}
              jobRole={jobRole}
              setJobRole={setJobRole}
              requiredSkills={requiredSkills}
              setRequiredSkills={setRequiredSkills}
              selectedFile={selectedFile}
              setSelectedFile={setSelectedFile}
              uploadStage={uploadStage}
              uploadStepIndex={uploadStepIndex}
              uploadError={uploadError}
              uploading={uploading}
              lastAnalyzed={lastAnalyzed}
              onSubmit={handleUploadAndAnalyze}
              onViewCandidates={() => setActiveTab("candidates")}
            />
          )}

          {activeTab === "compare" && (
            <CompareView
              resumes={resumes}
              comparedResumes={comparedResumes}
              compareIds={compareIds}
              onToggleCompare={toggleCompare}
              onClearCompare={() => setCompareIds([])}
              onGoUpload={() => setActiveTab("upload")}
            />
          )}

          {activeTab === "chat" && (
            <ChatbotView
              chatMessages={chatMessages}
              chatInput={chatInput}
              setChatInput={setChatInput}
              chatLoading={chatLoading}
              suggestions={chatSuggestions}
              onSend={sendChatMessage}
            />
          )}
        </main>
      </div>
    </div>
  );
}
