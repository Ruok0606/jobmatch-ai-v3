"""Optimization & Generation API — cover letters, bullet rewrites, HITL approval."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.core.dependencies import get_db
from app.models.job import Job
from app.models.resume import Resume
from app.models.cover_letter import CoverLetter
from app.models.optimization import OptimizedBullet
from app.schemas.jobs import JobOut
from app.schemas.optimization import (
    CoverLetterRequest, CoverLetterOut,
    OptimizeRequest, OptimizeResponse, OptimizedBulletOut,
    BulletReviewRequest,
)
from app.services.cover_letter import CoverLetterService
from app.services.optimizer import OptimizerService

router = APIRouter(prefix="/api", tags=["optimization"])

cover_letter_svc = CoverLetterService(api_key=settings.anthropic_api_key)
optimizer_svc = OptimizerService(api_key=settings.anthropic_api_key)


# ═══ COVER LETTER GENERATION ═══════════════════════════════

@router.post("/cover-letter", response_model=CoverLetterOut)
def generate_cover_letter(req: CoverLetterRequest, db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.id == req.resume_id).first()
    if not resume:
        raise HTTPException(404, f"Resume {req.resume_id} not found")
    job = db.query(Job).filter(Job.id == req.job_id).first()
    if not job:
        raise HTTPException(404, f"Job {req.job_id} not found")

    resume_dict = {
        "personal_info": resume.personal_info or {},
        "skills": resume.skills or [],
        "current_title": resume.current_title,
        "years_experience": resume.years_experience,
        "summary": resume.summary,
    }
    job_dict = {c.name: getattr(job, c.name) for c in job.__table__.columns}

    result = cover_letter_svc.generate(
        resume_dict, job_dict,
        tone=req.tone.value,
        brand_voice=req.brand_voice,
        custom_instructions=req.custom_instructions,
    )

    cl = CoverLetter(
        resume_id=resume.id, job_id=job.id,
        body=result["body"], tone=req.tone.value,
        brand_voice=req.brand_voice,
        generation_method=result["method"],
    )
    db.add(cl)
    db.commit()
    db.refresh(cl)

    return CoverLetterOut(
        id=cl.id, body=cl.body, tone=cl.tone,
        brand_voice=cl.brand_voice,
        generation_method=cl.generation_method,
        job_title=job.title, company=job.company,
        created_at=cl.created_at,
    )


# ═══ RESUME OPTIMIZATION (BULLET REWRITING) ═══════════════

@router.post("/optimize", response_model=OptimizeResponse)
def optimize_resume(req: OptimizeRequest, db: Session = Depends(get_db)):
    """Generate AI-optimized bullet points aligned to a target JD.

    Results enter the HITL approval queue (status=pending).
    Users must approve/reject/edit each bullet before finalizing.
    """
    resume = db.query(Resume).filter(Resume.id == req.resume_id).first()
    if not resume:
        raise HTTPException(404, f"Resume {req.resume_id} not found")
    job = db.query(Job).filter(Job.id == req.job_id).first()
    if not job:
        raise HTTPException(404, f"Job {req.job_id} not found")

    resume_dict = {
        "skills": resume.skills or [],
        "experience": resume.experience or [],
        "summary": resume.summary,
        "current_title": resume.current_title,
        "years_experience": resume.years_experience,
    }
    job_dict = {c.name: getattr(job, c.name) for c in job.__table__.columns}

    # Clear previous optimizations for this resume+job combo
    db.query(OptimizedBullet).filter(
        OptimizedBullet.resume_id == req.resume_id,
        OptimizedBullet.job_id == req.job_id,
    ).delete(synchronize_session=False)

    optimized = optimizer_svc.optimize(resume_dict, job_dict, sections=req.sections)

    bullets_out = []
    for item in optimized:
        bullet = OptimizedBullet(
            resume_id=req.resume_id,
            job_id=req.job_id,
            original_text=item["original_text"],
            optimized_text=item["optimized_text"],
            targeted_keywords=item.get("targeted_keywords", ""),
            section=item.get("section", "experience"),
            status="pending",
        )
        db.add(bullet)
        db.flush()
        bullets_out.append(OptimizedBulletOut.model_validate(bullet))

    db.commit()

    return OptimizeResponse(
        total_bullets=len(bullets_out),
        bullets=bullets_out,
        job_title=job.title,
        company=job.company,
    )


# ═══ HITL APPROVAL QUEUE ══════════════════════════════════

@router.get("/optimize/{resume_id}/{job_id}", response_model=OptimizeResponse)
def get_optimized_bullets(resume_id: str, job_id: str, db: Session = Depends(get_db)):
    """Retrieve all optimized bullets for a resume+job pair (the approval queue)."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(404, f"Job {job_id} not found")

    bullets = (
        db.query(OptimizedBullet)
        .filter(OptimizedBullet.resume_id == resume_id, OptimizedBullet.job_id == job_id)
        .order_by(OptimizedBullet.created_at)
        .all()
    )
    return OptimizeResponse(
        total_bullets=len(bullets),
        bullets=[OptimizedBulletOut.model_validate(b) for b in bullets],
        job_title=job.title,
        company=job.company,
    )


@router.patch("/optimize/bullet/{bullet_id}", response_model=OptimizedBulletOut)
def review_bullet(bullet_id: str, req: BulletReviewRequest, db: Session = Depends(get_db)):
    """Approve, reject, or edit an optimized bullet (Human-in-the-Loop)."""
    bullet = db.query(OptimizedBullet).filter(OptimizedBullet.id == bullet_id).first()
    if not bullet:
        raise HTTPException(404, f"Bullet {bullet_id} not found")

    bullet.status = req.status.value
    bullet.reviewed_at = datetime.now(timezone.utc)

    if req.status.value == "edited" and req.edited_text:
        bullet.user_edited_text = req.edited_text

    db.commit()
    db.refresh(bullet)
    return OptimizedBulletOut.model_validate(bullet)


@router.post("/optimize/bulk-review")
def bulk_review_bullets(
    bullet_ids: list[str],
    status: str,
    db: Session = Depends(get_db),
):
    """Approve or reject multiple bullets at once."""
    if status not in ("approved", "rejected"):
        raise HTTPException(400, "Bulk review only supports 'approved' or 'rejected'")

    now = datetime.now(timezone.utc)
    updated = 0
    for bid in bullet_ids:
        bullet = db.query(OptimizedBullet).filter(OptimizedBullet.id == bid).first()
        if bullet:
            bullet.status = status
            bullet.reviewed_at = now
            updated += 1

    db.commit()
    return {"updated": updated, "status": status}
