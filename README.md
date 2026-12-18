# ResumeRanker — AI-Based Resume Ranking & Candidate Filtering Platform

A serverless AWS cloud application built with **React (Vite + Tailwind CSS)**, **Python 3.12**, **AWS SAM**, **Amazon API Gateway**, **AWS Lambda**, **Amazon S3 (Pre-signed URLs)**, **Amazon DynamoDB**, **AWS IAM**, and **Amazon CloudWatch**, plus a zero-dependency local HTTP adapter for offline development.

> **Important Note on "AI" Implementation:** Resume parsing, skill extraction, scoring, ranking, analytics, and chatbot responses are **100% deterministic and rule-based** (regex + section/clause heuristics + weighted arithmetic). The system does **not** use machine learning models, neural embeddings, or external paid LLMs.

---

## Repository Structure

```text
ResumeRanker/
├── template.yaml                  # AWS SAM infrastructure & least-privilege IAM policies
├── backend/
│   ├── app.py                     # Lambda handlers (Auth JWT+bcrypt, S3 Pre-signed URLs, Scoring/Analytics, Chatbot)
│   ├── local_server.py            # Local HTTP <-> API Gateway adapter (offline mock AWS mode by default)
│   └── requirements.txt           # Python dependencies
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── .env.example
│   └── src/
│       ├── App.jsx                # Auth, API client, upload orchestration, view router
│       ├── utils/formatters.js    # Formatting & score badge helpers
│       └── components/
│           ├── AuthView.jsx       # Login & registration UI
│           ├── Sidebar.jsx        # Collapsible navigation sidebar
│           ├── DashboardView.jsx  # Pool analytics, fit/score/skill-gap charts, recent activity
│           ├── UploadView.jsx     # Drag-and-drop S3 pre-signed upload & status
│           ├── CandidatesView.jsx # Ranked table, filters & Skill Gap profile drawer
│           ├── CompareView.jsx    # Side-by-side comparison & ranking delta analysis
│           ├── ChatbotView.jsx    # Deterministic recruiter assistant UI
│           └── Icons.jsx          # Inline SVG icon components
├── sample_resumes/                # Synthetic sample resumes for testing
├── benchmark_resumes/             # 10 synthetic benchmark resumes for ranking evaluation
├── tests/
│   ├── test_backend.py            # Unit tests (security, reliability, scoring, analytics, chatbot)
│   └── test_ranking_benchmark.py  # 10-resume benchmark evaluation tests
├── RANKING_QUALITY_EVALUATION.md  # Phase 2.5 -> Phase 3 ranking evaluation & formula documentation
└── README.md
```

---

## Deterministic Scoring & Analytics Architecture

### 1. Final Scoring Formula (0–100)
When required skills $R$ are supplied ($|R| > 0$):
$$\text{MatchScore} = \text{clamp}_{0..100}\Big(\text{round}\big(S_{\text{req}} + E_{\text{evid}} + X_{\text{exp}} + P_{\text{prof}}\big)\Big)$$

- **Required Skill Coverage ($S_{\text{req}}$, max `55` pts):** Evidenced required skills receive `1.0` credit; listed-only skills receive `0.50` credit; missing or negated skills receive `0`:
  $$S_{\text{req}} = 55 \times \frac{|M_{\text{evid}}| + 0.50 \cdot |M_{\text{listed}}|}{|R|}$$
- **Practical Evidence ($E_{\text{evid}}$, max `15` pts):** Rewards hands-on evidence in `Experience:` or `Projects:` sections exclusively:
  $$E_{\text{evid}} = 15 \times \frac{|M_{\text{evid}}|}{|R|}$$
- **Relevant Experience ($X_{\text{exp}}$, max `25` pts):** Verified non-education work years $Y$ (with overlapping date intervals merged) scaled by demonstrated relevance $\rho$:
  $$\rho = \Big(0.10 + 0.90 \cdot \frac{|M_{\text{evid}}|}{|R|}\Big) \times \tau, \qquad X_{\text{exp}} = \min(25,\; 5Y) \times \rho$$
  where $\tau = 1.0$ for verified technical employment, $0.75$ for mixed context, and $0.25$ when employment lacks hands-on technical evidence or reflects non-technical roles (recruiting, support, admin).
- **Profile Completeness ($P_{\text{prof}}$, max `5` pts):** Email (`+2`), Education (`+2`), Phone (`+1`).

### 2. Evidence Classification & Negation Handling
- **Evidenced Skills:** Matched in `Experience:` (employment) or `Projects:` clauses with hands-on technical context (`employment_evidenced_skills` and `project_evidenced_skills`), excluding non-practitioner clauses (recruiting, writing job descriptions, marketing, admin).
- **Listed-Only Skills:** Matched only in `Skills:`, `Summary:`, or header lines (`50%` credit in $S_{\text{req}}$, `0` in $E_{\text{evid}}$).
- **Negated & Ambiguous Tokens:** Negative clauses (`"No experience with Python"`, `"Never used Docker"`) are excluded; short tokens (`Go`, `R`, `C`) use case-sensitive and context-checked matching; `Java` excludes `JavaScript`.

### 3. API Endpoints (`backend/app.py`)
- `GET /health` — Service health check
- `POST /auth/register`, `POST /auth/login` — Recruiter registration (`bcrypt`, max 72 UTF-8 bytes) & `HS256` JWT login
- `POST /resumes/upload-url` — Generates 5-minute S3 pre-signed `PUT` URL (`.pdf`/`.txt`, optional `fileSize` binding `<= 5 MB`)
- `POST /resumes/analyze` — Validates S3 key + `resumeId`, magic bytes (`%PDF-`, non-binary `.txt`, `<= 25` PDF pages), prevents duplicates (`409`), scores & saves to DynamoDB
- `GET /resumes` — Paginated DynamoDB query returning deterministically ranked `resumes`, `total`, and real-time pool `analytics`
- `DELETE /resumes/{resumeId}` — Deletes DynamoDB record first, then S3 object (with partial-failure handling)
- `POST /chat` — Deterministic recruiter Q&A over DynamoDB candidate records

---

## Local Development (Offline Mode)

### 1. Start Local Python Backend
```bash
cd "/Users/kingajay/Desktop/ai resume/ResumeRanker"
source backend/venv/bin/activate
python backend/local_server.py
```

### 2. Start React Frontend
```bash
cd "/Users/kingajay/Desktop/ai resume/ResumeRanker/frontend"
cp .env.example .env   # Set VITE_API_BASE_URL=http://127.0.0.1:8000
npm install
npm run dev
```

### 3. Run Unit & Benchmark Tests
```bash
"/Users/kingajay/Desktop/ai resume/ResumeRanker/backend/venv/bin/python" -m unittest discover -s tests -v
```

---

## AWS SAM Deployment (When Ready for Cloud)

```bash
sam build
sam deploy --guided
```
Cleanup:
```bash
aws s3 rm s3://<ResumesBucketName> --recursive
sam delete --stack-name resume-ranker-app --region us-east-1
```

## Limitations
- **Rule-based (not ML):** Relies on explicit keyword/alias catalogs and section headers; unlisted conceptual synonyms are not inferred.
- **Missing dates:** Resumes without employment dates receive `0` experience years rather than guessed tenure.
- **Local mocks:** `backend/local_server.py` stores in-memory data that resets on process restart.
