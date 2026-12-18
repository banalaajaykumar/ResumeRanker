# Ranking Quality Evaluation Report (Phase 2.5 → Phase 3)

**Project:** ResumeRanker  
**Target Role:** `AWS Cloud Engineer`  
**Required Skills (9):** `Python, AWS, S3, AWS Lambda, API Gateway, DynamoDB, IAM, CloudWatch, AWS SAM`

---

## 1. Why ResumeRanker Is Rule-Based (Not Genuine Machine Learning)

ResumeRanker uses **deterministic, rule-based algorithms** in [backend/app.py](file:///Users/kingajay/Desktop/ai%20resume/ResumeRanker/backend/app.py):
- **Skill Extraction:** Regex matching against `SKILL_CATALOG` and `SKILL_ALIASES`, section header classification, clause-level negation filtering (`_is_negated_occurrence`), and non-practitioner verb filtering (`_is_non_practitioner_clause`).
- **Experience Extraction:** Regex date-range parsing (`_DATE_RANGE_RE`), education keyword exclusion (`_INLINE_EDU_RE`), and chronological interval merging.
- **Scoring & Ranking:** Transparent arithmetic over 4 weighted components (`55 + 15 + 25 + 5 = 100`) and deterministic tuple sorting (`_candidate_sort_key`).
- **Chatbot:** Rule-based intent detection over DynamoDB candidate records.

There are **no** trained weights, neural networks, embeddings, or LLM calls. Every score is reproducible and explainable.

---

## 2. Final Phase 3 Mathematical Scoring Formula

$$\text{MatchScore} = \text{clamp}_{0..100}\Big(\text{round}\big(S_{\text{req}} + E_{\text{evid}} + X_{\text{exp}} + P_{\text{prof}}\big)\Big)$$

1. **Required Skill Coverage ($S_{\text{req}}$, max `55` pts):**
   $$S_{\text{req}} = 55 \times \frac{|M_{\text{evid}}| + 0.50 \cdot |M_{\text{listed}}|}{|R|}$$
   - Evidenced skills ($M_{\text{evid}}$): `100%` credit (`1.0`).
   - Listed-only skills ($M_{\text{listed}}$): `50%` credit (`0.50`).
   - Missing or negated skills: `0` credit. Unrelated extra skills contribute `0`.
2. **Practical Evidence ($E_{\text{evid}}$, max `15` pts):**
   $$E_{\text{evid}} = 15 \times \frac{|M_{\text{evid}}|}{|R|}$$
   - Only contextually evidenced skills (in `Experience:` or `Projects:`, excluding recruiting/JD-writing/admin clauses) earn points here.
3. **Relevant Work Experience ($X_{\text{exp}}$, max `25` pts):**
   $$\rho = \Big(0.10 + 0.90 \cdot \frac{|M_{\text{evid}}|}{|R|}\Big) \times \tau, \qquad X_{\text{exp}} = \min(25,\; 5Y) \times \rho$$
   - $Y$: merged non-education work years (year-only `2022–2025` normalized to `3` yrs; month-year `Jan 2022–Jan 2025` = `3` yrs; `Present`/`Current` = current UTC month).
   - $\tau$: `1.0` when `employment_evidenced_skills > 0` without non-technical role conflicts, `0.75` for mixed context, and `0.25` when employment has zero hands-on technical evidence or reflects non-technical roles.
4. **Profile Completeness ($P_{\text{prof}}$, max `5` pts):**
   - Email (`+2`), Education (`+2`, now supporting `B.Sc.`, `BSc`, `M.Sc.`, `MSc`), Phone (`+1`).

---

## 3. Before (Phase 2.5) vs. After (Phase 3) Benchmark Ranking

Evaluated across all 10 synthetic resumes in [benchmark_resumes/](file:///Users/kingajay/Desktop/ai%20resume/ResumeRanker/benchmark_resumes):

| Resume & Candidate | Phase 2.5 Rank & Score | Phase 3 Rank & Score | Phase 3 Breakdown (`S / E / X / P`) | Resolution of Phase 2.5 Weakness |
| :--- | :---: | :---: | :---: | :--- |
| [06_experienced_incomplete_profile.txt](file:///Users/kingajay/Desktop/ai%20resume/ResumeRanker/benchmark_resumes/06_experienced_incomplete_profile.txt) — **Devon Brooks** (7y, 9/9 evid, no contact) | #4 (`90`) | **#1 (`95`, Strong Fit)** | `55 / 15 / 25 / 0` | Reducing `P_prof` to `5` pts & lifting `X_exp` to `25` pts prevents missing contact info from penalizing the strongest engineer. |
| [10_aliases_alternative_terms.txt](file:///Users/kingajay/Desktop/ai%20resume/ResumeRanker/benchmark_resumes/10_aliases_alternative_terms.txt) — **Ananya Rao** (4y, 9/9 aliases) | #2 (`96`) | **#2 (`95`, Strong Fit)** | `55 / 15 / 20 / 5` | Tied at `95%` with Devon; deterministic tie-breaker places 7y Devon #1 and 4y Ananya #2. |
| [02_strong_exp_missing_one.txt](file:///Users/kingajay/Desktop/ai%20resume/ResumeRanker/benchmark_resumes/02_strong_exp_missing_one.txt) — **Elena Rostova** (6y, 8/9 evid) | #3 (`91`) | **#3 (`90`, Strong Fit)** | `49 / 13 / 22 / 5` | Properly ranks below 9/9 evidenced engineers while staying Strong Fit. |
| [01_perfect_skills_low_exp.txt](file:///Users/kingajay/Desktop/ai%20resume/ResumeRanker/benchmark_resumes/01_perfect_skills_low_exp.txt) — **Aarav Mehta** (1y, 9/9 evid) | #5 (`84`) | **#4 (`80`, Strong Fit)** | `55 / 15 / 5 / 5` | Clean separation between 1y junior and 4–7y engineers. |
| [05_fresh_grad_strong_projects.txt](file:///Users/kingajay/Desktop/ai%20resume/ResumeRanker/benchmark_resumes/05_fresh_grad_strong_projects.txt) — **Nadia Chen** (0y, 9/9 projects) | #6 (`80`) | **#5 (`75`, Strong Fit)** | `55 / 15 / 0 / 5` | Remains competitive (`Strong Fit`) via project evidence; B.Tech `2022–2026` excluded from work years. |
| [08_overlapping_dates.txt](file:///Users/kingajay/Desktop/ai%20resume/ResumeRanker/benchmark_resumes/08_overlapping_dates.txt) — **Sophia Alvarez** (3y merged, 6/9 evid) | #8 (`66`) | **#6 (`62`, Moderate Fit)** | `37 / 10 / 10 / 5` | Concurrent roles merge to 3 yrs; now properly outranks listed-only `Kiran` (`33`). |
| [09_missing_dates.txt](file:///Users/kingajay/Desktop/ai%20resume/ResumeRanker/benchmark_resumes/09_missing_dates.txt) — **Liam O'Connor** (0y missing dates, 7/9 evid) | #9 (`64`) | **#7 (`59`, Moderate Fit)** | `43 / 12 / 0 / 5` | Does not invent dates (`0` yrs), still outranks listed-only `Kiran` (`33`). |
| [07_negative_skill_statements.txt](file:///Users/kingajay/Desktop/ai%20resume/ResumeRanker/benchmark_resumes/07_negative_skill_statements.txt) — **Tariq Hassan** (4y, 4/9 evid, 5 negated) | #10 (`50`) | **#8 (`46`, Needs Review)** | `24 / 7 / 10 / 5` | Negative statements excluded accurately; now outranks zero-evidence `Kiran` and Recruiter `Marcus`. |
| [03_all_listed_no_evidence.txt](file:///Users/kingajay/Desktop/ai%20resume/ResumeRanker/benchmark_resumes/03_all_listed_no_evidence.txt) — **Kiran Desai** (2y IT Support, 0 evid) | #7 (`75`) | **#9 (`33`, Needs Review)** | `28 / 0 / 0 / 5` | `50%` listed-only penalty + `0/15` evidence + `0/25` relevant exp + `B.Sc.` recognized (`5/5` profile). |
| [04_unrelated_exp_matching_keywords.txt](file:///Users/kingajay/Desktop/ai%20resume/ResumeRanker/benchmark_resumes/04_unrelated_exp_matching_keywords.txt) — **Marcus Vance** (6y Recruiter) | #1 (`100`) | **#10 (`18`, Needs Review)** | `12 / 0 / 1 / 5` | Non-practitioner recruiting/JD clauses blocked from granting `evidenced` skills; experience gated to `1/25`. |

---

## 4. Remaining Limitations
- **Rule-based extraction:** Unlisted conceptual synonyms or heavily formatted tables/columns in scanned PDFs are not captured without OCR or semantic embeddings.
- **Action-verb dependency:** Unconventional non-technical sentences mentioning technical tools without recruiting/admin keywords could still require pattern expansion over time.
- **Missing dates:** Resumes that omit employment dates receive `0` work-experience points rather than estimated tenure.
