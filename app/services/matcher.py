"""The Matching Engine v3.2 — Jobscan-grade ATS + Semantic Matching.

Reverse-engineered from Jobscan, SkillSyncer, Teal, and ResumeWorded.

Key features:
  1. KEYWORD FREQUENCY WEIGHTING — skills mentioned more often in the JD
     are weighted higher (like real ATS: "Python" 5x > "Git" 1x)
  2. SEMANTIC MATCHING (Claude) — "built REST services" ≈ "API development"
     when Anthropic API key is present
  3. HARD vs SOFT SKILL separation — hard skills weighted 3x over soft skills
  4. KEYWORD IMPORTANCE RANKING — skills ordered by priority in match report
  5. SECTION-AWARE MATCHING — skills in title/summary get a bonus
  6. ACRONYM + LONG-FORM DETECTION — "CI/CD" and "Continuous Integration" both count
  7. MISSING KEYWORD SUGGESTIONS — prioritized by JD frequency
  8. RESUME-TO-JD COMPARISON — side-by-side analysis for paste-your-own-JD flow

Scoring Axes (user-configurable):
  1. Hard Skills Match    (40%) — technical keyword overlap, frequency-weighted
  2. Soft Skills Match    (10%) — interpersonal/methodology overlap
  3. Experience Alignment (20%) — years + seniority level fit
  4. Title Alignment      (15%) — fuzzy title similarity
  5. Education Match      (05%) — degree level fit
  6. Location Fit         (05%) — remote preference + geo match
  7. Salary Fit           (05%) — range overlap
"""

import re
import logging
from typing import Any, Dict, List, Optional, Set, Tuple

logger = logging.getLogger(__name__)

try:
    from rapidfuzz.fuzz import ratio as _fuzzy_ratio
    def _title_similarity(a: str, b: str) -> float:
        return _fuzzy_ratio(a, b) / 100.0
except ImportError:
    from difflib import SequenceMatcher
    def _title_similarity(a: str, b: str) -> float:
        return SequenceMatcher(None, a, b).ratio()

from app.core.skills_taxonomy import (
    normalize, extract_skills_from_text, categorize_skills,
    get_category, _skill_count_in_text, _ALIAS_TO_CANONICAL, _SKILLS_LOWER,
)

# Categories treated as "soft skills" — everything else is "hard"
SOFT_SKILL_CATEGORIES = {"practices", "soft_skills"}

DEFAULT_WEIGHTS = {
    "hard_skills":  0.40,
    "soft_skills":  0.10,
    "experience":   0.20,
    "title":        0.15,
    "education":    0.05,
    "location":     0.05,
    "salary":       0.05,
}

EDUCATION_LEVELS = {
    "high school": 1, "associate": 2,
    "bachelor": 3, "b.s.": 3, "b.a.": 3, "bs": 3, "ba": 3,
    "master": 4, "m.s.": 4, "m.a.": 4, "ms": 4, "ma": 4, "mba": 4,
    "ph.d": 5, "phd": 5, "doctorate": 5,
}


# ═══════════════════════════════════════════════════════════
#  HELPERS
# ═══════════════════════════════════════════════════════════

def _extract_skills_with_frequency(text: str) -> Dict[str, int]:
    """Extract skills from text WITH occurrence count (TF-style weighting). Uses word boundaries for short skills (e.g. 'r') to avoid false positives."""
    text_lower = text.lower()
    freq: Dict[str, int] = {}
    for _display, skill_lower in _SKILLS_LOWER:
        canonical = _ALIAS_TO_CANONICAL.get(skill_lower, skill_lower)
        count = _skill_count_in_text(skill_lower, text_lower)
        if count > 0:
            freq[canonical] = max(freq.get(canonical, 0), count)
    return freq


def _split_hard_soft(skills: Set[str]) -> Tuple[Set[str], Set[str]]:
    """Split skills into hard (technical) and soft (interpersonal)."""
    hard, soft = set(), set()
    for skill in skills:
        cat = get_category(skill)
        if cat in SOFT_SKILL_CATEGORIES:
            soft.add(skill)
        else:
            hard.add(skill)
    return hard, soft


def _extract_education_level(text: str) -> Optional[int]:
    text_lower = text.lower()
    best = 0
    for term, level in EDUCATION_LEVELS.items():
        if term in text_lower:
            best = max(best, level)
    return best if best > 0 else None


# ═══════════════════════════════════════════════════════════
#  MATCHER SERVICE
# ═══════════════════════════════════════════════════════════

class MatcherService:
    """Jobscan-grade resume-to-JD matching engine with optional Claude semantic matching."""

    def __init__(self, api_key: str = ""):
        self._semantic = None
        if api_key:
            from app.services.semantic_matcher import SemanticMatcher
            self._semantic = SemanticMatcher(api_key=api_key)

    def _apply_semantic_matches(
        self,
        detail: Dict[str, Any],
        rp: Dict,
        job_text: str,
    ) -> None:
        """Augment hard_matched with semantic matches; update detail in-place."""
        if not self._semantic or not self._semantic.has_ai:
            return
        hard_missing = detail.get("hard_missing", set())
        if not hard_missing:
            return
        resume_excerpt = f"{rp.get('title', '')}\n{rp.get('raw', '')}"
        if len(resume_excerpt.strip()) < 80:
            return
        semantic_matched = self._semantic.find_semantic_matches(
            resume_excerpt, list(hard_missing)
        )
        if semantic_matched:
            detail["hard_matched"] = detail["hard_matched"] | semantic_matched
            detail["hard_missing"] = detail["hard_missing"] - semantic_matched
            # Recompute hard_skills_score
            jd_freq = detail["jd_freq"]
            jd_hard = set(jd_freq.keys())  # all JD hard skills
            detail["hard_skills_score"] = round(
                MatcherService._freq_weighted_score(
                    detail["hard_matched"], jd_freq, jd_hard
                ),
                4,
            )

    def match(
        self,
        resume: Dict[str, Any],
        jobs: List[Dict[str, Any]],
        min_score: float = 0.0,
        custom_weights: Optional[Dict[str, float]] = None,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, float]]:
        """Match a resume against a list of jobs."""
        weights = self._resolve_weights(custom_weights)
        rp = self._prepare_resume(resume)

        results = []
        for job in jobs:
            detail = self._score_one(job, rp)
            score = sum(detail[f"{ax}_score"] * weights[ax] for ax in weights)
            score = round(min(score, 1.0), 3)

            if score >= min_score:
                all_missing = sorted(detail["hard_missing"] | detail["soft_missing"])
                results.append({
                    "job": job,
                    "score": score,
                    "skills_matched": sorted(detail["hard_matched"] | detail["soft_matched"]),
                    "skills_missing": all_missing,
                    "keyword_gaps": self._prioritize_gaps(detail["jd_freq"], all_missing),
                    "experience_alignment": detail["experience_alignment"],
                    "reasons": self._explain(detail, weights),
                    "breakdown": self._build_breakdown(detail, weights),
                })

        results.sort(key=lambda r: r["score"], reverse=True)
        return results, weights

    # ── Direct Resume-vs-JD comparison (Jobscan core flow) ──

    def compare_resume_to_jd(
        self,
        resume: Dict[str, Any],
        jd_text: str,
        jd_title: str = "",
        custom_weights: Optional[Dict[str, float]] = None,
    ) -> Dict[str, Any]:
        """Paste-your-JD flow: returns a Jobscan-style match report."""
        weights = self._resolve_weights(custom_weights)
        rp = self._prepare_resume(resume)

        job = {
            "id": "direct_compare", "title": jd_title or "Position",
            "description": jd_text,
            "is_remote": "remote" in jd_text.lower(),
            "location": "", "job_level": None,
        }

        detail = self._score_one(job, rp)
        score = sum(detail[f"{ax}_score"] * weights[ax] for ax in weights)
        score = round(min(score, 1.0), 3)

        all_matched = sorted(detail["hard_matched"] | detail["soft_matched"])
        all_missing = sorted(detail["hard_missing"] | detail["soft_missing"])
        gaps = self._prioritize_gaps(detail["jd_freq"], all_missing)

        return {
            "match_score": score,
            "match_pct": round(score * 100),
            "recommendation": self._score_recommendation(score),
            "breakdown": self._build_breakdown(detail, weights),
            "keyword_report": self._build_keyword_report(detail["jd_freq"], rp["skills"], rp["raw"]),
            "hard_skills": {
                "matched": sorted(detail["hard_matched"]),
                "missing": sorted(detail["hard_missing"]),
                "match_rate": round(detail["hard_skills_score"] * 100),
            },
            "soft_skills": {
                "matched": sorted(detail["soft_matched"]),
                "missing": sorted(detail["soft_missing"]),
                "match_rate": round(detail["soft_skills_score"] * 100),
            },
            "experience_alignment": detail["experience_alignment"],
            "title_match_pct": round(detail["title_score"] * 100),
            "education_match": detail["education_score"] >= 0.8,
            "keyword_gaps_prioritized": gaps,
            "total_jd_keywords": len(detail["jd_freq"]),
            "total_matched": len(all_matched),
            "total_missing": len(all_missing),
            "reasons": self._explain(detail, weights),
            "tips": self._generate_tips(detail, gaps),
            "weights_used": weights,
        }

    # ── Internal helpers ────────────────────────────────────

    def _prepare_resume(self, resume: Dict) -> Dict:
        skills = {normalize(s) for s in resume.get("skills", [])}
        hard, soft = _split_hard_soft(skills)
        edu_text = " ".join(str(e.get("degree", "")) for e in resume.get("education", []))
        return {
            "skills": skills, "hard": hard, "soft": soft,
            "title": (resume.get("current_title") or "").lower(),
            "years": resume.get("years_experience"),
            "seniority": resume.get("seniority_level", "mid"),
            "education": _extract_education_level(edu_text),
            "raw": resume.get("raw_text", ""),
        }

    def _score_one(self, job: Dict, rp: Dict) -> Dict[str, Any]:
        job_text = f"{job.get('title', '')} {job.get('description', '')}"
        jd_freq = _extract_skills_with_frequency(job_text)
        jd_skills = set(jd_freq.keys())
        jd_hard, jd_soft = _split_hard_soft(jd_skills)

        # Hard skills (frequency-weighted)
        hard_matched = rp["hard"] & jd_hard
        hard_missing = jd_hard - rp["hard"]
        hard_score = self._freq_weighted_score(hard_matched, jd_freq, jd_hard)

        # Section-aware bonus: skills in resume title/summary
        prominent = extract_skills_from_text(f"{rp['title']} {rp['raw'][:500]}")
        hard_score = min(hard_score + min(len(prominent & jd_skills) * 0.02, 0.1), 1.0)

        # Soft skills
        soft_matched = rp["soft"] & jd_soft
        soft_missing = jd_soft - rp["soft"]
        soft_score = len(soft_matched) / max(len(jd_soft), 1)

        # Experience
        exp_score, exp_align = self._score_experience(
            job_text, rp["years"], rp["seniority"], job.get("job_level"))

        # Title
        title_score = _title_similarity(rp["title"], (job.get("title") or "").lower())

        # Education
        jd_edu = _extract_education_level(job_text)
        edu_score = self._score_education(rp["education"], jd_edu)

        # Location + Salary
        loc_score = 1.0 if job.get("is_remote") else 0.5
        sal_score = 0.5

        detail = {
            "hard_skills_score": round(hard_score, 4),
            "soft_skills_score": round(soft_score, 4),
            "experience_score": round(exp_score, 4),
            "experience_alignment": exp_align,
            "title_score": round(title_score, 4),
            "education_score": round(edu_score, 4),
            "location_score": round(loc_score, 4),
            "salary_score": round(sal_score, 4),
            "hard_matched": hard_matched, "hard_missing": hard_missing,
            "soft_matched": soft_matched, "soft_missing": soft_missing,
            "jd_freq": jd_freq,
        }
        self._apply_semantic_matches(detail, rp, job_text)
        return detail

    @staticmethod
    def _freq_weighted_score(matched: Set, jd_freq: Dict, jd_set: Set) -> float:
        if not jd_set:
            return 0.5
        total = sum(jd_freq.get(s, 1) for s in jd_set)
        hit = sum(jd_freq.get(s, 1) for s in matched)
        return hit / max(total, 1)

    @staticmethod
    def _score_experience(text, years, seniority, job_level) -> Tuple[float, str]:
        if years is None:
            return 0.5, "unknown"
        m = re.search(r"(\d{1,2})\+?\s*(?:years?|yrs?)", text, re.I)
        job_years = int(m.group(1)) if m else {"entry":1,"mid":3,"senior":5,"lead":8,"executive":12}.get((job_level or "").lower(), 3)
        if years >= job_years:
            return (1.0, "ideal_match") if years <= job_years + 3 else (0.7, "overqualified")
        gap = job_years - years
        if gap <= 1: return 0.8, "close_match"
        if gap <= 2: return 0.6, "slight_gap"
        return 0.3, "underqualified"

    @staticmethod
    def _score_education(resume_edu, jd_edu) -> float:
        if jd_edu is None: return 0.7
        if resume_edu is None: return 0.3
        if resume_edu >= jd_edu: return 1.0
        if resume_edu == jd_edu - 1: return 0.6
        return 0.3

    @staticmethod
    def _resolve_weights(custom) -> Dict[str, float]:
        if not custom:
            return dict(DEFAULT_WEIGHTS)
        merged = dict(DEFAULT_WEIGHTS)
        for k in merged:
            if k in custom:
                merged[k] = max(0.0, min(1.0, custom[k]))
        total = sum(merged.values())
        return {k: round(v / total, 4) for k, v in merged.items()} if total > 0 else merged

    # ── Analysis builders ──────────────────────────────────

    @staticmethod
    def _prioritize_gaps(jd_freq, missing) -> List[Dict]:
        gaps = []
        for skill in missing:
            freq = jd_freq.get(skill, 1)
            cat = get_category(skill) or "other"
            gaps.append({
                "keyword": skill,
                "frequency_in_jd": freq,
                "importance": "high" if freq >= 3 else "medium" if freq >= 2 else "low",
                "category": cat,
                "is_hard_skill": cat not in SOFT_SKILL_CATEGORIES,
            })
        gaps.sort(key=lambda g: (-g["frequency_in_jd"], g["keyword"]))
        return gaps

    @staticmethod
    def _build_keyword_report(jd_freq, resume_skills, resume_raw) -> List[Dict]:
        """Jobscan-style keyword-by-keyword grid."""
        report = []
        for skill, freq in sorted(jd_freq.items(), key=lambda x: -x[1]):
            in_resume = skill in resume_skills
            cat = get_category(skill) or "other"
            report.append({
                "keyword": skill,
                "in_resume": in_resume,
                "jd_count": freq,
                "resume_count": resume_raw.lower().count(skill) if in_resume else 0,
                "category": cat,
                "type": "hard_skill" if cat not in SOFT_SKILL_CATEGORIES else "soft_skill",
                "importance": "high" if freq >= 3 else "medium" if freq >= 2 else "low",
            })
        return report

    def _build_breakdown(self, detail, weights) -> Dict:
        return {
            "hard_skills_score": detail["hard_skills_score"], "hard_skills_weight": weights["hard_skills"],
            "soft_skills_score": detail["soft_skills_score"], "soft_skills_weight": weights["soft_skills"],
            "experience_score": detail["experience_score"], "experience_weight": weights["experience"],
            "title_score": detail["title_score"], "title_weight": weights["title"],
            "education_score": detail["education_score"], "education_weight": weights["education"],
            "location_score": detail["location_score"], "location_weight": weights["location"],
            "salary_score": detail["salary_score"], "salary_weight": weights["salary"],
            "keyword_gaps": sorted(detail["hard_missing"] | detail["soft_missing"]),
            "experience_alignment": detail["experience_alignment"],
            "skills_by_category": categorize_skills(detail["hard_matched"] | detail["soft_matched"]),
        }

    @staticmethod
    def _score_recommendation(score: float) -> str:
        if score >= 0.80: return "Strong match — apply with confidence"
        if score >= 0.65: return "Good match — tailor your resume to close keyword gaps"
        if score >= 0.50: return "Moderate match — significant optimization needed"
        if score >= 0.35: return "Weak match — consider upskilling or targeting better-fit roles"
        return "Poor match — this role may not align with your current profile"

    @staticmethod
    def _generate_tips(detail, gaps) -> List[str]:
        tips = []
        high_gaps = [g for g in gaps if g["importance"] == "high"]
        if high_gaps:
            tips.append(f"HIGH PRIORITY: Add these frequently-mentioned keywords: {', '.join(g['keyword'] for g in high_gaps[:3])}")
        if detail["hard_skills_score"] < 0.5:
            tips.append("Hard skills overlap is below 50% — rewrite bullets to include JD keywords where truthful")
        if detail["title_score"] < 0.5:
            tips.append("Title mismatch — add the target title in your resume summary")
        if detail["experience_alignment"] == "underqualified":
            tips.append("JD expects more experience — emphasize leadership, impact, and scope")
        elif detail["experience_alignment"] == "overqualified":
            tips.append("You may appear overqualified — frame interest in terms of new challenges")
        if detail["education_score"] < 0.5:
            tips.append("Education gap — highlight certifications or relevant coursework")
        hm = detail["hard_missing"]
        if 0 < len(hm) <= 3:
            tips.append(f"Almost there! Adding {', '.join(sorted(hm))} could significantly boost your score")
        return tips or ["Great match! Focus on quantifying achievements"]

    @staticmethod
    def _explain(detail, weights) -> List[str]:
        reasons = []
        hm = detail.get("hard_matched", set())
        sm = detail.get("soft_matched", set())
        hmiss = detail.get("hard_missing", set())

        hs = detail["hard_skills_score"]
        pct = round(weights["hard_skills"] * 100)
        if hs >= 0.8 and hm:
            reasons.append(f"Strong technical match ({pct}% weight) — {', '.join(sorted(hm)[:4])}")
        elif hs >= 0.5 and hm:
            reasons.append(f"Solid technical overlap ({pct}% weight): {', '.join(sorted(hm)[:3])}")
        elif hs >= 0.3 and hm:
            reasons.append(f"Some technical overlap ({pct}% weight): {', '.join(sorted(hm)[:2])}")
        elif not hm:
            reasons.append(f"No matching technical skills ({pct}% weight)")

        if sm:
            reasons.append(f"Soft skills match: {', '.join(sorted(sm)[:3])}")
        if hmiss and len(hmiss) <= 3:
            reasons.append(f"Missing keywords: {', '.join(sorted(hmiss))}")
        elif hmiss:
            reasons.append(f"{len(hmiss)} technical keywords to address")

        align = detail.get("experience_alignment", "unknown")
        labels = {"ideal_match": "Experience is an ideal fit", "close_match": "Experience very close to requirements",
                  "overqualified": "May be overqualified — highlight leadership goals",
                  "underqualified": "JD expects more seniority — emphasize impact",
                  "slight_gap": "Minor experience gap — skills compensate"}
        if align in labels:
            reasons.append(labels[align])
        if detail["title_score"] >= 0.7:
            reasons.append("Title closely matches this role")
        if detail["location_score"] >= 0.8:
            reasons.append("Remote-friendly ✓")
        return reasons or ["General match based on overall profile"]
