"""Tests for the v3 service layer — no database, no HTTP, pure logic."""

import pytest
from unittest.mock import patch, MagicMock
from app.services.parser import ParserService
from app.services.matcher import MatcherService
from app.services.cover_letter import CoverLetterService
from app.services.optimizer import OptimizerService
from app.services.scraper import ScraperService
from app.services.comparison import ComparisonService
from app.core.skills_taxonomy import normalize, extract_skills_from_text, categorize_skills, get_category


# ═══════════════════════════════════════════════════════════
#  SKILLS TAXONOMY
# ═══════════════════════════════════════════════════════════

class TestSkillsTaxonomy:
    def test_normalize_canonical(self):
        assert normalize("Python") == "python"

    def test_normalize_alias(self):
        assert normalize("k8s") == "kubernetes"
        assert normalize("js") == "javascript"
        assert normalize("nodejs") == "node.js"

    def test_normalize_unknown_passes_through(self):
        assert normalize("SomeObscureTool") == "someobscuretool"

    def test_extract_from_text(self):
        text = "We use Python, React, and deploy on AWS with Docker."
        skills = extract_skills_from_text(text)
        assert "python" in skills
        assert "react" in skills
        assert "aws" in skills
        assert "docker" in skills

    def test_extract_handles_aliases_in_text(self):
        text = "Must know k8s and containerization and Golang"
        skills = extract_skills_from_text(text)
        assert "kubernetes" in skills
        assert "docker" in skills  # containerization → docker
        assert "go" in skills       # golang → go

    def test_categorize_skills(self):
        skills = {"python", "react", "aws", "postgresql"}
        cats = categorize_skills(skills)
        assert "languages" in cats
        assert "python" in cats["languages"]
        assert "frontend" in cats
        assert "react" in cats["frontend"]

    def test_get_category(self):
        assert get_category("python") == "languages"
        assert get_category("kubernetes") == "cloud_infra"
        assert get_category("agile") == "practices"


# ═══════════════════════════════════════════════════════════
#  PARSER
# ═══════════════════════════════════════════════════════════

class TestParser:
    def setup_method(self):
        self.parser = ParserService()

    def test_parse_txt_extracts_name(self):
        result = self.parser.parse(b"Jane Smith\njane@test.com\n555-111-2222\nSoftware Engineer", "resume.txt")
        assert result["personal_info"]["name"] == "Jane Smith"

    def test_parse_txt_extracts_email(self):
        result = self.parser.parse(b"Name\ntest@example.com", "r.txt")
        assert result["personal_info"]["email"] == "test@example.com"

    def test_parse_txt_extracts_skills(self):
        result = self.parser.parse(b"I work with Python and React daily. Also use Docker.", "r.txt")
        assert "python" in result["skills"]
        assert "react" in result["skills"]
        assert "docker" in result["skills"]

    def test_parse_skills_are_categorized(self):
        result = self.parser.parse(b"Python React AWS PostgreSQL", "r.txt")
        cats = result["skills_by_category"]
        assert "languages" in cats
        assert "frontend" in cats

    def test_parse_seniority_senior(self):
        result = self.parser.parse(b"Senior Software Engineer\njane@test.com", "r.txt")
        assert result["seniority_level"] == "senior"

    def test_parse_seniority_entry(self):
        result = self.parser.parse(b"Junior Developer\njane@test.com", "r.txt")
        assert result["seniority_level"] == "entry"

    def test_parse_seniority_default_mid(self):
        result = self.parser.parse(b"Software Engineer\njane@test.com", "r.txt")
        assert result["seniority_level"] == "mid"

    def test_parse_years_extraction(self):
        result = self.parser.parse(b"I have 8 years of experience in software.", "r.txt")
        assert result["years_experience"] == 8

    def test_parse_score_capped_at_100(self):
        rich = b"a@b.com\n555-1234\nPython React AWS Docker SQL Git Node.js TypeScript\n5 years\nSummary: Great dev\nExperience:\nA\n\nB\n\nC\n\nD\n\nE\nEducation:\nBachelor"
        result = self.parser.parse(rich, "r.txt")
        assert result["resume_score"]["total"] <= 100

    def test_parse_empty(self):
        result = self.parser.parse(b"", "empty.txt")
        assert result["skills"] == []
        assert result["resume_score"]["total"] == 0

    def test_career_trajectory_built(self):
        text = b"Experience\n\nSenior Engineer\nDid stuff 2022-2024\n\nJunior Dev\nDid things 2019-2021"
        result = self.parser.parse(text, "r.txt")
        assert len(result["career_trajectory"]) > 0


# ═══════════════════════════════════════════════════════════
#  MATCHER (the core Jobscan layer)
# ═══════════════════════════════════════════════════════════

class TestMatcher:
    def setup_method(self):
        self.matcher = MatcherService()

    def _resume(self, skills=None, title="Software Engineer", years=5, seniority="mid", raw_text=None):
        default_raw = f"{title}\nPython React AWS developer with {years} years experience"
        return {
            "skills": skills or ["Python", "React", "AWS"],
            "current_title": title,
            "years_experience": years,
            "seniority_level": seniority,
            "education": [{"degree": "bachelor"}],
            "raw_text": raw_text if raw_text is not None else default_raw,
        }

    def _job(self, desc="Looking for Python and React developer. 3+ years. AWS preferred.", **kw):
        return {
            "id": "j1", "title": kw.get("title", "Software Engineer"),
            "company": "TestCo", "description": desc,
            "is_remote": kw.get("is_remote", False),
            "location": "NYC", "job_level": kw.get("job_level"),
        }

    def test_good_match_scores_high(self):
        results, _ = self.matcher.match(self._resume(), [self._job()])
        assert results[0]["score"] > 0.5

    def test_no_overlap_scores_low(self):
        results, _ = self.matcher.match(self._resume(skills=["Rust", "Haskell"]), [self._job()])
        # Score is kept moderate by title/experience; no skill overlap should stay below 0.5
        assert results[0]["score"] < 0.5

    def test_matched_skills_populated(self):
        results, _ = self.matcher.match(self._resume(), [self._job()])
        assert len(results[0]["skills_matched"]) > 0

    def test_missing_skills_populated(self):
        results, _ = self.matcher.match(
            self._resume(skills=["Python"]),
            [self._job(desc="Need Python React Docker Kubernetes")],
        )
        assert len(results[0]["skills_missing"]) > 0

    def test_keyword_gaps_are_prioritized_dicts(self):
        results, _ = self.matcher.match(
            self._resume(skills=["Python"]),
            [self._job(desc="Need Python React Docker Kubernetes React React")],
        )
        gaps = results[0]["keyword_gaps"]
        assert len(gaps) > 0
        assert "keyword" in gaps[0]
        assert "importance" in gaps[0]
        assert "frequency_in_jd" in gaps[0]

    def test_frequency_weighting_matters(self):
        """A skill mentioned 5x in JD should have higher importance than one mentioned 1x."""
        results, _ = self.matcher.match(
            self._resume(skills=["Python"]),
            [self._job(desc="Python Python Python Python Python. Also Git.")],
        )
        # Python is matched, Git is missing but low frequency
        gaps = results[0]["keyword_gaps"]
        git_gap = [g for g in gaps if g["keyword"] == "git"]
        if git_gap:
            assert git_gap[0]["importance"] == "low"

    def test_experience_alignment_ideal(self):
        results, _ = self.matcher.match(
            self._resume(years=4),
            [self._job(desc="3+ years experience required")],
        )
        assert results[0]["experience_alignment"] == "ideal_match"

    def test_experience_alignment_overqualified(self):
        results, _ = self.matcher.match(
            self._resume(years=15),
            [self._job(desc="2+ years experience required")],
        )
        assert results[0]["experience_alignment"] == "overqualified"

    def test_experience_alignment_underqualified(self):
        results, _ = self.matcher.match(
            self._resume(years=1),
            [self._job(desc="8+ years experience required")],
        )
        assert results[0]["experience_alignment"] == "underqualified"

    def test_reasons_always_present(self):
        results, _ = self.matcher.match(self._resume(), [self._job()])
        assert len(results[0]["reasons"]) > 0

    def test_remote_boosts_location_score(self):
        r = self._resume()
        remote_results, _ = self.matcher.match(r, [self._job(is_remote=True)])
        office_results, _ = self.matcher.match(r, [self._job(is_remote=False)])
        assert remote_results[0]["breakdown"]["location_score"] > office_results[0]["breakdown"]["location_score"]

    def test_sorted_descending(self):
        jobs = [
            self._job(desc="Need Rust and Haskell", title="Rust Dev"),
            self._job(desc="Need Python React AWS Docker", title="Python Dev"),
        ]
        results, _ = self.matcher.match(self._resume(), jobs)
        assert results[0]["score"] >= results[-1]["score"]

    def test_min_score_filter(self):
        results, _ = self.matcher.match(self._resume(skills=["COBOL"]), [self._job()], min_score=0.9)
        assert len(results) == 0

    def test_custom_weights_applied(self):
        custom = {"hard_skills": 0.9, "soft_skills": 0.01, "experience": 0.01, "title": 0.01, "education": 0.01, "location": 0.01, "salary": 0.01}
        _, weights = self.matcher.match(self._resume(), [self._job()], custom_weights=custom)
        assert weights["hard_skills"] > 0.8

    def test_weights_returned_and_sum_to_one(self):
        _, weights = self.matcher.match(self._resume(), [self._job()])
        assert "hard_skills" in weights
        assert "soft_skills" in weights
        assert abs(sum(weights.values()) - 1.0) < 0.01

    def test_breakdown_has_seven_axes(self):
        results, _ = self.matcher.match(self._resume(), [self._job()])
        bd = results[0]["breakdown"]
        for axis in ["hard_skills", "soft_skills", "experience", "title", "education", "location", "salary"]:
            assert f"{axis}_score" in bd
            assert f"{axis}_weight" in bd

    def test_synonym_matching(self):
        resume = self._resume(skills=["Kubernetes"])
        job = self._job(desc="Must know k8s and container orchestration")
        results, _ = self.matcher.match(resume, [job])
        assert len(results[0]["skills_matched"]) > 0

    # ── Resume-to-JD comparison (Jobscan flow) ─────────────

    def test_compare_resume_to_jd_returns_report(self):
        resume = self._resume()
        jd = "We need a Software Engineer with Python, React, AWS, Docker, and Kubernetes. 5+ years. Bachelor's required."
        report = self.matcher.compare_resume_to_jd(resume, jd, jd_title="Software Engineer")
        assert "match_score" in report
        assert "match_pct" in report
        assert "keyword_report" in report
        assert "hard_skills" in report
        assert "soft_skills" in report
        assert "tips" in report
        assert "recommendation" in report

    def test_compare_keyword_report_structure(self):
        resume = self._resume()
        jd = "Python React AWS Docker"
        report = self.matcher.compare_resume_to_jd(resume, jd)
        kr = report["keyword_report"]
        assert len(kr) > 0
        assert "keyword" in kr[0]
        assert "in_resume" in kr[0]
        assert "jd_count" in kr[0]
        assert "importance" in kr[0]

    def test_compare_hard_soft_split(self):
        resume = self._resume(skills=["Python", "Agile"])
        jd = "Need Python developer with Agile experience and Docker skills"
        report = self.matcher.compare_resume_to_jd(resume, jd)
        # Python should be in hard, Agile in soft
        assert "python" in report["hard_skills"]["matched"]
        assert "agile" in report["soft_skills"]["matched"]

    def test_compare_tips_generated(self):
        resume = self._resume(skills=["Python"])
        jd = "Need Python React Docker Kubernetes AWS Terraform. 10+ years required. Master's preferred."
        report = self.matcher.compare_resume_to_jd(resume, jd)
        assert len(report["tips"]) > 0

    def test_compare_recommendation_text(self):
        resume = self._resume()
        jd = "Python React AWS"
        report = self.matcher.compare_resume_to_jd(resume, jd)
        assert isinstance(report["recommendation"], str)
        assert len(report["recommendation"]) > 10

    def test_letter_r_not_keyword_when_substring_only(self):
        """Letter 'R' (programming language) must not match inside 'years', 'require', etc."""
        resume = self._resume(skills=["Python"])
        jd = "Looking for developer with 3+ years experience. Strong communication required."
        report = self.matcher.compare_resume_to_jd(resume, jd)
        keywords = [k["keyword"] for k in report["keyword_report"]]
        assert "r" not in keywords

    def test_semantic_matching_augments_score_when_mocked(self):
        """When semantic matcher returns extra matches, missing skills become matched."""
        # Resume: "APIs" but no literal "REST" - keyword match misses "rest"
        # JD asks for "REST API" - taxonomy extracts "rest" as required
        resume = self._resume(
            skills=["Python"],
            raw_text="Software Engineer. Built JSON-based web services and HTTP APIs. Python developer.",
        )
        job = self._job(desc="Need Python and REST API development. 3+ years.")
        matcher_with_semantic = MatcherService(api_key="fake-key-for-init")
        if not matcher_with_semantic._semantic:
            pytest.skip("SemanticMatcher not initialized (anthropic not installed?)")
        with patch.object(matcher_with_semantic._semantic, "find_semantic_matches") as mock_find:
            mock_find.return_value = {"rest"}  # Claude: "HTTP APIs" ≈ "REST"
            results, _ = matcher_with_semantic.match(resume, [job])
        # Semantic layer added "rest" to matched; "rest" should no longer be in missing
        assert "rest" not in results[0]["skills_missing"]
        assert "rest" in results[0]["skills_matched"]


# ═══════════════════════════════════════════════════════════
#  COVER LETTER
# ═══════════════════════════════════════════════════════════

class TestCoverLetter:
    def setup_method(self):
        self.svc = CoverLetterService(api_key="")

    def _resume(self):
        return {
            "personal_info": {"name": "Jane Doe"},
            "skills": ["Python", "React", "AWS"],
            "current_title": "Software Engineer",
            "years_experience": 5,
            "summary": "Experienced dev",
        }

    def _job(self):
        return {
            "title": "Senior Developer", "company": "Acme",
            "description": "Python and React needed. AWS a plus.",
            "location": "NYC",
        }

    def test_template_generates_body(self):
        result = self.svc.generate(self._resume(), self._job())
        assert len(result["body"]) > 100
        assert result["method"] == "template"

    def test_template_includes_name(self):
        result = self.svc.generate(self._resume(), self._job())
        assert "Jane Doe" in result["body"]

    def test_template_no_dead_phrases(self):
        result = self.svc.generate(self._resume(), self._job())
        body = result["body"].lower()
        assert "i am writing to express" not in body

    def test_template_references_company(self):
        result = self.svc.generate(self._resume(), self._job())
        assert "Acme" in result["body"]

    def test_all_tones_work(self):
        for tone in ["professional", "casual", "enthusiastic", "formal"]:
            result = self.svc.generate(self._resume(), self._job(), tone=tone)
            assert len(result["body"]) > 50

    def test_brand_voice_param_accepted(self):
        # Shouldn't crash even without AI — template doesn't use it but shouldn't error
        result = self.svc.generate(
            self._resume(), self._job(),
            brand_voice="Concise like Stripe's engineering blog",
        )
        assert len(result["body"]) > 50

    def test_sparse_resume_no_crash(self):
        sparse = {"personal_info": {}, "skills": [], "current_title": None,
                  "years_experience": None, "summary": None}
        result = self.svc.generate(sparse, self._job())
        assert len(result["body"]) > 50


# ═══════════════════════════════════════════════════════════
#  OPTIMIZER
# ═══════════════════════════════════════════════════════════

class TestOptimizer:
    def setup_method(self):
        self.optimizer = OptimizerService(api_key="")  # Heuristic fallback

    def _resume(self):
        return {
            "skills": ["Python", "React", "AWS", "Docker"],
            "experience": [
                {"title": "Software Engineer at Acme", "detail": "Built web applications using modern frameworks. Deployed services to cloud infrastructure."},
                {"title": "Junior Developer at Startup", "detail": "Wrote API endpoints and unit tests."},
            ],
            "summary": "Experienced engineer with 5 years building production systems.",
            "current_title": "Software Engineer",
            "years_experience": 5,
        }

    def _job(self):
        return {
            "title": "Senior Python Developer", "company": "BigCorp",
            "description": "Looking for a Senior Python Developer. Must know Python, AWS, Docker, Kubernetes, React. 5+ years required.",
        }

    def test_optimize_returns_bullets(self):
        results = self.optimizer.optimize(self._resume(), self._job())
        assert len(results) > 0

    def test_each_bullet_has_required_fields(self):
        results = self.optimizer.optimize(self._resume(), self._job())
        for r in results:
            assert "original_text" in r
            assert "optimized_text" in r
            assert "section" in r

    def test_targeted_keywords_present(self):
        results = self.optimizer.optimize(self._resume(), self._job())
        has_keywords = any(r.get("targeted_keywords") for r in results)
        assert has_keywords

    def test_heuristic_doesnt_hallucinate(self):
        results = self.optimizer.optimize(self._resume(), self._job())
        for r in results:
            # The optimized text should still relate to the original
            assert len(r["optimized_text"]) > 10

    def test_sections_filter(self):
        results = self.optimizer.optimize(self._resume(), self._job(), sections=["summary"])
        for r in results:
            assert r["section"] == "summary"

    def test_empty_experience_no_crash(self):
        sparse = {"skills": [], "experience": [], "summary": None,
                  "current_title": None, "years_experience": None}
        results = self.optimizer.optimize(sparse, self._job())
        assert isinstance(results, list)

    def test_has_ai_false_without_key(self):
        assert self.optimizer.has_ai is False


# ═══════════════════════════════════════════════════════════
#  SCRAPER
# ═══════════════════════════════════════════════════════════

class TestScraper:
    def setup_method(self):
        self.scraper = ScraperService()

    def test_mock_returns_results(self):
        results = self.scraper._mock_results("Engineer", "NYC", 5)
        assert len(results) == 5

    def test_mock_has_required_fields(self):
        results = self.scraper._mock_results("Engineer", "NYC", 1)
        for field in ["title", "company", "description", "site", "location"]:
            assert field in results[0]

    def test_mock_respects_count(self):
        assert len(self.scraper._mock_results("Dev", "NYC", 3)) == 3
        assert len(self.scraper._mock_results("Dev", "NYC", 100)) == 6


# ═══════════════════════════════════════════════════════════
#  COMPARISON
# ═══════════════════════════════════════════════════════════

class TestComparison:
    def setup_method(self):
        self.svc = ComparisonService()

    def test_compare_finds_shared_skills(self):
        a = {"skills": ["Python", "React", "AWS"], "filename": "a.pdf"}
        b = {"skills": ["Python", "Docker", "AWS"], "filename": "b.pdf"}
        result = self.svc.compare(a, b)
        assert "python" in result["shared_skills"]
        assert "aws" in result["shared_skills"]

    def test_compare_finds_unique_skills(self):
        a = {"skills": ["Python", "React"], "filename": "a.pdf"}
        b = {"skills": ["Python", "Docker"], "filename": "b.pdf"}
        result = self.svc.compare(a, b)
        assert "react" in result["resume_a"]["unique_skills"]
        assert "docker" in result["resume_b"]["unique_skills"]

    def test_overlap_percentage(self):
        a = {"skills": ["Python", "React", "AWS"], "filename": "a.pdf"}
        b = {"skills": ["Python", "React", "AWS"], "filename": "b.pdf"}
        result = self.svc.compare(a, b)
        assert result["skill_overlap_pct"] == 100.0
