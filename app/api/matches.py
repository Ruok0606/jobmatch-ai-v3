"""Matching Engine API — ATS simulation with transparent scoring.

Endpoints:
  POST /api/matches              — Match resume against a search's job listings
  POST /api/compare/resume-to-jd — Paste-your-own-JD comparison (Jobscan flow)
  POST /api/compare/resume-to-job — Compare resume against a specific saved job
"""

from typing import Dict, List, Optional, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.core.dependencies import get_db
from app.models.job import Job
from app.models.resume import Resume
from app.models.match import Match
from app.schemas.jobs import JobOut
from app.schemas.matches import MatchRequest, MatchResponse, MatchOut
from app.services.matcher import MatcherService

router = APIRouter(prefix="/api", tags=["matching"])
matcher = MatcherService(api_key=settings.anthropic_api_key)


# ── Request schemas for comparison endpoints ───────────

class ResumeToJDRequest(BaseModel):
    """Paste-your-own-JD: Jobscan-style direct comparison."""
    resume_id: str
    jd_text: str = Field(..., min_length=20, description="Full job description text")
    jd_title: str = Field(default="", description="Job title (optional)")
    custom_weights: Optional[Dict[str, float]] = None


class ResumeToJobRequest(BaseModel):
    """Compare resume against a specific saved job."""
    resume_id: str
    job_id: str
    custom_weights: Optional[Dict[str, float]] = None


@router.post("/matches", response_model=MatchResponse)
def generate_matches(req: MatchRequest, db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.id == req.resume_id).first()
    if not resume:
        raise HTTPException(404, f"Resume {req.resume_id} not found")
    jobs = db.query(Job).filter(Job.search_id == req.search_id).all()
    if not jobs:
        raise HTTPException(404, f"No jobs for search {req.search_id}")

    resume_dict = {
        "skills": resume.skills or [],
        "current_title": resume.current_title,
        "seniority_level": resume.seniority_level,
        "years_experience": resume.years_experience,
        "summary": resume.summary,
        "education": resume.education or [],
        "raw_text": resume.raw_text or "",
    }
    job_dicts = [{c.name: getattr(j, c.name) for c in j.__table__.columns} for j in jobs]

    results, weights_used = matcher.match(
        resume_dict, job_dicts,
        min_score=req.min_score,
        custom_weights=req.custom_weights,
    )

    # Delete old matches for this combo
    old_job_ids = [j.id for j in jobs]
    db.query(Match).filter(
        Match.resume_id == req.resume_id,
        Match.job_id.in_(old_job_ids),
    ).delete(synchronize_session=False)

    matches_out = []
    for r in results:
        m = Match(
            resume_id=req.resume_id, job_id=r["job"]["id"],
            score=r["score"],
            skills_matched=r["skills_matched"],
            skills_missing=r["skills_missing"],
            reasons=r["reasons"],
            breakdown=r["breakdown"],
        )
        db.add(m)
        db.flush()

        job_obj = db.query(Job).filter(Job.id == r["job"]["id"]).first()
        matches_out.append(MatchOut(
            id=m.id, score=m.score,
            job=JobOut.model_validate(job_obj),
            skills_matched=m.skills_matched,
            skills_missing=m.skills_missing,
            keyword_gaps=r.get("keyword_gaps", []),
            experience_alignment=r.get("experience_alignment", "unknown"),
            reasons=m.reasons,
            breakdown=m.breakdown,
            created_at=m.created_at,
        ))

    db.commit()
    return MatchResponse(
        total_matches=len(matches_out),
        matches=matches_out,
        weights_used=weights_used,
    )


# ═══ RESUME-TO-JD COMPARISON (Jobscan flow) ══════════════

@router.post("/compare/resume-to-jd")
def compare_resume_to_jd(req: ResumeToJDRequest, db: Session = Depends(get_db)):
    """Paste a job description and compare it against your uploaded resume.

    This is the core Jobscan-style flow: returns match score, keyword-by-keyword
    analysis, prioritized gaps, and actionable tips.
    """
    resume = db.query(Resume).filter(Resume.id == req.resume_id).first()
    if not resume:
        raise HTTPException(404, f"Resume {req.resume_id} not found")

    resume_dict = {
        "skills": resume.skills or [],
        "current_title": resume.current_title,
        "seniority_level": resume.seniority_level,
        "years_experience": resume.years_experience,
        "summary": resume.summary,
        "education": resume.education or [],
        "raw_text": resume.raw_text or "",
    }

    report = matcher.compare_resume_to_jd(
        resume_dict, req.jd_text,
        jd_title=req.jd_title,
        custom_weights=req.custom_weights,
    )
    return report


@router.post("/compare/resume-to-job")
def compare_resume_to_job(req: ResumeToJobRequest, db: Session = Depends(get_db)):
    """Compare a resume against a specific saved job from a search.

    Same Jobscan-style report but using a job already in the database.
    """
    resume = db.query(Resume).filter(Resume.id == req.resume_id).first()
    if not resume:
        raise HTTPException(404, f"Resume {req.resume_id} not found")
    job = db.query(Job).filter(Job.id == req.job_id).first()
    if not job:
        raise HTTPException(404, f"Job {req.job_id} not found")

    resume_dict = {
        "skills": resume.skills or [],
        "current_title": resume.current_title,
        "seniority_level": resume.seniority_level,
        "years_experience": resume.years_experience,
        "summary": resume.summary,
        "education": resume.education or [],
        "raw_text": resume.raw_text or "",
    }

    jd_text = f"{job.title or ''}\n{job.description or ''}"

    report = matcher.compare_resume_to_jd(
        resume_dict, jd_text,
        jd_title=job.title or "",
        custom_weights=req.custom_weights,
    )
    report["job"] = JobOut.model_validate(job).model_dump()
    return report
