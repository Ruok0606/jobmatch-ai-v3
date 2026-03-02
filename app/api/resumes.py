from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from sqlalchemy.orm import Session

from app.core.dependencies import get_db
from app.models.resume import Resume
from app.models.match import Match
from app.models.cover_letter import CoverLetter
from app.models.application import Application
from app.models.optimization import OptimizedBullet
from app.schemas.resumes import ResumeOut, ResumePasteRequest, ResumeUpdateRequest
from app.services.parser import ParserService
from app.services.comparison import ComparisonService

router = APIRouter(prefix="/api", tags=["resumes"])
parser = ParserService()
comparison_svc = ComparisonService()


@router.post("/resume/upload", response_model=ResumeOut)
async def upload_resume(file: UploadFile = File(...), db: Session = Depends(get_db)):
    if not file.filename:
        raise HTTPException(400, "No file provided")
    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(400, "File too large (max 10MB)")

    parsed = parser.parse(data, file.filename)
    resume = Resume(
        filename=file.filename, raw_text=parsed.get("raw_text", ""),
        personal_info=parsed.get("personal_info", {}),
        skills=parsed.get("skills", []),
        skills_by_category=parsed.get("skills_by_category", {}),
        experience=parsed.get("experience", []),
        education=parsed.get("education", []),
        certifications=parsed.get("certifications", []),
        summary=parsed.get("summary"),
        current_title=parsed.get("current_title"),
        seniority_level=parsed.get("seniority_level"),
        years_experience=parsed.get("years_experience"),
        career_trajectory=parsed.get("career_trajectory", []),
        resume_score=parsed.get("resume_score", {}),
    )
    db.add(resume)
    db.commit()
    db.refresh(resume)
    return ResumeOut.model_validate(resume)


@router.post("/resume/paste", response_model=ResumeOut)
async def paste_resume(req: ResumePasteRequest, db: Session = Depends(get_db)):
    """Parse and save a resume from pasted raw text."""
    raw = (req.raw_text or "").strip()
    if len(raw) < 50:
        raise HTTPException(400, "Resume text must be at least 50 characters")
    if len(raw) > 500_000:
        raise HTTPException(400, "Resume text too long (max 500k characters)")

    data = raw.encode("utf-8")
    parsed = parser.parse(data, "resume.txt")
    resume = Resume(
        filename="resume.txt", raw_text=parsed.get("raw_text", ""),
        personal_info=parsed.get("personal_info", {}),
        skills=parsed.get("skills", []),
        skills_by_category=parsed.get("skills_by_category", {}),
        experience=parsed.get("experience", []),
        education=parsed.get("education", []),
        certifications=parsed.get("certifications", []),
        summary=parsed.get("summary"),
        current_title=parsed.get("current_title"),
        seniority_level=parsed.get("seniority_level"),
        years_experience=parsed.get("years_experience"),
        career_trajectory=parsed.get("career_trajectory", []),
        resume_score=parsed.get("resume_score", {}),
    )
    db.add(resume)
    db.commit()
    db.refresh(resume)
    return ResumeOut.model_validate(resume)


@router.get("/resumes/{resume_id}", response_model=ResumeOut)
def get_resume(resume_id: str, db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    if not resume:
        raise HTTPException(404, f"Resume {resume_id} not found")
    return ResumeOut.model_validate(resume)


@router.patch("/resumes/{resume_id}", response_model=ResumeOut)
def update_resume(resume_id: str, req: ResumeUpdateRequest, db: Session = Depends(get_db)):
    """Partially update a resume's editable fields and re-score."""
    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    if not resume:
        raise HTTPException(404, f"Resume {resume_id} not found")

    # Apply only the fields that were sent (non-None)
    editable_fields = [
        "personal_info", "skills", "experience", "education",
        "certifications", "summary", "current_title", "years_experience",
    ]
    for field in editable_fields:
        value = getattr(req, field)
        if value is not None:
            setattr(resume, field, value)

    # Re-categorize skills if skills changed
    if req.skills is not None:
        from app.core.skills_taxonomy import categorize_skills
        resume.skills_by_category = categorize_skills(req.skills)

    # Re-score after edits
    pi = resume.personal_info or {}
    contact = (15 if pi.get("email") else 0) + (5 if pi.get("phone") else 0)
    skills_pts = min(len(resume.skills or []) * 3, 25)
    exp_pts = min(len(resume.experience or []) * 5, 25)
    edu_pts = 15 if resume.education else 0
    summary_pts = 15 if resume.summary else 0
    total = min(contact + skills_pts + exp_pts + edu_pts + summary_pts, 100)
    resume.resume_score = {
        "total": total,
        "details": {
            "contact": contact, "skills": skills_pts,
            "experience": exp_pts, "education": edu_pts, "summary": summary_pts,
        },
    }

    db.commit()
    db.refresh(resume)
    return ResumeOut.model_validate(resume)


@router.get("/resumes")
def list_resumes(db: Session = Depends(get_db)):
    resumes = db.query(Resume).order_by(Resume.created_at.desc()).all()
    return {"total": len(resumes), "resumes": [
        {"id": r.id, "filename": r.filename, "current_title": r.current_title,
         "seniority_level": r.seniority_level,
         "skills_count": len(r.skills or []),
         "score": (r.resume_score or {}).get("total", 0),
         "created_at": r.created_at.isoformat() if r.created_at else None}
        for r in resumes
    ]}


@router.delete("/resumes/{resume_id}")
def delete_resume(resume_id: str, db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    if not resume:
        raise HTTPException(404, f"Resume {resume_id} not found")
    db.query(Application).filter(Application.resume_id == resume_id).update(
        {"resume_id": None}, synchronize_session=False)
    db.query(OptimizedBullet).filter(OptimizedBullet.resume_id == resume_id).delete(synchronize_session=False)
    db.query(CoverLetter).filter(CoverLetter.resume_id == resume_id).delete(synchronize_session=False)
    db.query(Match).filter(Match.resume_id == resume_id).delete(synchronize_session=False)
    db.delete(resume)
    db.commit()
    return {"deleted": True}


@router.post("/resumes/compare")
def compare_resumes(resume_ids: list[str], db: Session = Depends(get_db)):
    if len(resume_ids) != 2:
        raise HTTPException(400, "Exactly 2 resume IDs required")
    resumes = []
    for rid in resume_ids:
        r = db.query(Resume).filter(Resume.id == rid).first()
        if not r:
            raise HTTPException(404, f"Resume {rid} not found")
        resumes.append({
            "filename": r.filename, "skills": r.skills or [],
            "current_title": r.current_title, "years_experience": r.years_experience,
            "summary": r.summary, "resume_score": r.resume_score or {},
        })
    return comparison_svc.compare(resumes[0], resumes[1])


@router.post("/resumes/compare-for-job")
def compare_resumes_for_job(resume_ids: list[str], job_id: str, db: Session = Depends(get_db)):
    from app.models.job import Job
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(404, f"Job {job_id} not found")
    job_dict = {c.name: getattr(job, c.name) for c in job.__table__.columns}

    resumes = []
    for rid in resume_ids:
        r = db.query(Resume).filter(Resume.id == rid).first()
        if not r:
            raise HTTPException(404, f"Resume {rid} not found")
        resumes.append({
            "filename": r.filename, "skills": r.skills or [],
            "current_title": r.current_title, "years_experience": r.years_experience,
            "summary": r.summary, "resume_score": r.resume_score or {},
        })
    return comparison_svc.compare_against_job(resumes, job_dict)
