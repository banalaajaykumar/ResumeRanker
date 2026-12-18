"""
Phase 2.5 & Phase 3 Benchmark Evaluation Tests for ResumeRanker.

Evaluates the 10 synthetic benchmark resumes in benchmark_resumes/ against
the AWS Cloud Engineer job description and verifies all Phase 3 corrections.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

import app  # noqa: E402

BENCHMARK_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "benchmark_resumes"))
AWS_ROLE = "AWS Cloud Engineer"
AWS_SKILLS = "Python, AWS, S3, AWS Lambda, API Gateway, DynamoDB, IAM, CloudWatch, AWS SAM"


def evaluate_benchmark_pool():
    req = app.parse_required_skills(AWS_SKILLS)
    files = sorted(f for f in os.listdir(BENCHMARK_DIR) if f.endswith(".txt"))
    results = []
    for fname in files:
        with open(os.path.join(BENCHMARK_DIR, fname), encoding="utf-8") as fh:
            text = fh.read()
        analysis = app.analyze_resume_text(text, fname, AWS_ROLE, req)
        analysis["filename"] = fname
        analysis["resume_id"] = fname
        results.append(analysis)
    results.sort(key=app._candidate_sort_key)
    for idx, item in enumerate(results, start=1):
        item["rank"] = idx
    return results


class RankingBenchmarkEvaluationTests(unittest.TestCase):
    def test_benchmark_dataset_has_10_synthetic_resumes(self):
        files = sorted(f for f in os.listdir(BENCHMARK_DIR) if f.endswith(".txt"))
        self.assertEqual(len(files), 10)

    def test_phase3_benchmark_expectations_and_determinism(self):
        run1 = evaluate_benchmark_pool()
        run2 = evaluate_benchmark_pool()
        self.assertEqual(run1, run2)

        by_file = {r["filename"]: r for r in run1}

        # 1. Marcus Vance (technical recruiter) must NOT receive full engineering experience credit
        marcus = by_file["04_unrelated_exp_matching_keywords.txt"]
        self.assertEqual(marcus["evidenced_skills"], [])
        self.assertLess(marcus["score_breakdown"]["experience_score"], 5)
        self.assertEqual(marcus["recommendation"], "Needs Review")
        self.assertEqual(marcus["rank"], 10)

        # 2. Kiran Desai (zero practical evidence) receives reduced skill credit & B.Sc. recognized
        kiran = by_file["03_all_listed_no_evidence.txt"]
        self.assertEqual(len(kiran["evidenced_skills"]), 0)
        self.assertEqual(len(kiran["listed_only_skills"]), 9)
        self.assertEqual(kiran["score_breakdown"]["required_skills_score"], 28)  # 50% listed credit
        self.assertEqual(kiran["score_breakdown"]["evidence_score"], 0)
        self.assertIn("B.Sc.", kiran["education"])
        self.assertEqual(kiran["recommendation"], "Needs Review")

        # 3. Devon Brooks (7y Principal AWS, 9/9) does not lose 10 pts (max 5 pts profile) and ranks #1
        devon = by_file["06_experienced_incomplete_profile.txt"]
        self.assertEqual(devon["score_breakdown"]["profile_score"], 0)
        self.assertEqual(devon["match_score"], 95)
        self.assertEqual(devon["rank"], 1)

        # 4. Nadia Chen (fresh grad with relevant projects) stays Strong Fit & beats listed-only Kiran
        nadia = by_file["05_fresh_grad_strong_projects.txt"]
        self.assertEqual(nadia["experience_years"], 0)
        self.assertEqual(len(nadia["project_evidenced_skills"]), 9)
        self.assertEqual(nadia["recommendation"], "Strong Fit")
        self.assertGreater(nadia["match_score"], kiran["match_score"])

        # 5. Parser invariants across remaining archetypes
        neg = by_file["07_negative_skill_statements.txt"]
        self.assertEqual(neg["matched_skills"], ["Python", "AWS", "S3", "IAM"])
        self.assertEqual(len(neg["missing_skills"]), 5)

        ov = by_file["08_overlapping_dates.txt"]
        self.assertEqual(ov["experience_years"], 3)

        missing = by_file["09_missing_dates.txt"]
        self.assertEqual(missing["experience_years"], 0)

        aliases = by_file["10_aliases_alternative_terms.txt"]
        self.assertEqual(len(aliases["matched_skills"]), 9)
        self.assertEqual(len(aliases["missing_skills"]), 0)

        # 6. Pool analytics over the 10-resume benchmark
        analytics = app.compute_pool_analytics(run1)
        self.assertEqual(analytics["total_candidates"], 10)
        self.assertEqual(analytics["fit_distribution"], {"strong_fit": 5, "moderate_fit": 2, "weak_fit": 3})


if __name__ == "__main__":
    unittest.main()
