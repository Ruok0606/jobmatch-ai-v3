"""Resume comparison — analyze strengths and gaps between two resumes."""

from typing import Any, Dict, List, Set
from app.core.skills_taxonomy import normalize


class ComparisonService:
    def compare(self, resume_a: Dict[str, Any], resume_b: Dict[str, Any]) -> Dict[str, Any]:
        skills_a = {normalize(s) for s in (resume_a.get("skills") or [])}
        skills_b = {normalize(s) for s in (resume_b.get("skills") or [])}

        shared = sorted(skills_a & skills_b)
        only_a = sorted(skills_a - skills_b)
        only_b = sorted(skills_b - skills_a)

        return {
            "resume_a": {
                "filename": resume_a.get("filename", "Resume A"),
                "title": resume_a.get("current_title"),
                "years": resume_a.get("years_experience"),
                "skill_count": len(skills_a),
                "unique_skills": only_a,
                "score": (resume_a.get("resume_score") or {}).get("total", 0),
            },
            "resume_b": {
                "filename": resume_b.get("filename", "Resume B"),
                "title": resume_b.get("current_title"),
                "years": resume_b.get("years_experience"),
                "skill_count": len(skills_b),
                "unique_skills": only_b,
                "score": (resume_b.get("resume_score") or {}).get("total", 0),
            },
            "shared_skills": shared,
            "skill_overlap_pct": round(len(shared) / max(len(skills_a | skills_b), 1) * 100, 1),
            "insights": self._generate_insights(resume_a, resume_b, skills_a, skills_b, shared, only_a, only_b),
        }

    def compare_against_job(self, resumes: List[Dict[str, Any]], job: Dict[str, Any]) -> Dict[str, Any]:
        from app.config import settings
        from app.services.matcher import MatcherService
        matcher = MatcherService(api_key=settings.anthropic_api_key)

        results = []
        for r in resumes:
            matches, _ = matcher.match(r, [job])
            m = matches[0] if matches else {"score": 0, "skills_matched": [], "skills_missing": [], "reasons": []}
            results.append({
                "filename": r.get("filename", "Unknown"),
                "title": r.get("current_title"),
                "score": m["score"],
                "skills_matched": m.get("skills_matched", []),
                "skills_missing": m.get("skills_missing", []),
                "reasons": m.get("reasons", []),
            })

        results.sort(key=lambda x: x["score"], reverse=True)
        return {
            "job_title": job.get("title"),
            "company": job.get("company"),
            "candidates": results,
            "best_fit": results[0]["filename"] if results else None,
        }

    @staticmethod
    def _generate_insights(a, b, skills_a, skills_b, shared, only_a, only_b) -> List[str]:
        insights = []
        if len(shared) > len(only_a) + len(only_b):
            insights.append("These resumes have significant skill overlap — similar career profiles.")
        elif not shared:
            insights.append("No overlapping skills — very different career tracks.")

        ya, yb = a.get("years_experience"), b.get("years_experience")
        if ya and yb:
            if abs(ya - yb) <= 2:
                insights.append(f"Similar experience level ({ya} vs {yb} years).")
            elif ya > yb:
                insights.append(f"{a.get('filename', 'A')} has {ya - yb} more years of experience.")
            else:
                insights.append(f"{b.get('filename', 'B')} has {yb - ya} more years of experience.")

        if len(only_a) > 3:
            insights.append(f"{a.get('filename', 'A')} brings unique depth in: {', '.join(only_a[:4])}.")
        if len(only_b) > 3:
            insights.append(f"{b.get('filename', 'B')} brings unique depth in: {', '.join(only_b[:4])}.")

        sa = (a.get("resume_score") or {}).get("total", 0)
        sb = (b.get("resume_score") or {}).get("total", 0)
        if sa > sb + 15:
            insights.append(f"{a.get('filename', 'A')} has a stronger completeness score ({sa} vs {sb}).")
        elif sb > sa + 15:
            insights.append(f"{b.get('filename', 'B')} has a stronger completeness score ({sb} vs {sa}).")

        return insights
