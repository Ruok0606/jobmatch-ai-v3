from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.dependencies import get_db
from app.models.job import Job
from app.models.application import Application
from app.schemas.jobs import JobOut
from app.schemas.applications import (
    ApplicationCreate, ApplicationUpdate, ApplicationOut, ApplicationListResponse,
)

router = APIRouter(prefix="/api", tags=["applications"])


@router.post("/applications", response_model=ApplicationOut)
def create_application(req: ApplicationCreate, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == req.job_id).first()
    if not job:
        raise HTTPException(404, f"Job {req.job_id} not found")
    app_entry = Application(
        job_id=req.job_id, resume_id=req.resume_id,
        cover_letter_id=req.cover_letter_id,
        status=req.status.value, notes=req.notes,
    )
    db.add(app_entry)
    db.commit()
    db.refresh(app_entry)
    return ApplicationOut(
        id=app_entry.id, job=JobOut.model_validate(job),
        status=app_entry.status, notes=app_entry.notes or "",
        resume_id=app_entry.resume_id, cover_letter_id=app_entry.cover_letter_id,
        applied_date=app_entry.applied_date, updated_at=app_entry.updated_at,
        created_at=app_entry.created_at,
    )


@router.get("/applications", response_model=ApplicationListResponse)
def list_applications(status: Optional[str] = Query(default=None), db: Session = Depends(get_db)):
    query = db.query(Application).order_by(Application.updated_at.desc())
    if status:
        query = query.filter(Application.status == status)
    apps = query.all()
    out = []
    for a in apps:
        job = db.query(Job).filter(Job.id == a.job_id).first()
        if not job:
            continue
        out.append(ApplicationOut(
            id=a.id, job=JobOut.model_validate(job),
            status=a.status, notes=a.notes or "",
            resume_id=a.resume_id, cover_letter_id=a.cover_letter_id,
            applied_date=a.applied_date, updated_at=a.updated_at,
            created_at=a.created_at,
        ))
    return ApplicationListResponse(total=len(out), applications=out)


@router.patch("/applications/{app_id}", response_model=ApplicationOut)
def update_application(app_id: str, req: ApplicationUpdate, db: Session = Depends(get_db)):
    app_entry = db.query(Application).filter(Application.id == app_id).first()
    if not app_entry:
        raise HTTPException(404, f"Application {app_id} not found")
    if req.status is not None:
        app_entry.status = req.status.value
    if req.notes is not None:
        app_entry.notes = req.notes
    db.commit()
    db.refresh(app_entry)
    job = db.query(Job).filter(Job.id == app_entry.job_id).first()
    return ApplicationOut(
        id=app_entry.id, job=JobOut.model_validate(job) if job else None,
        status=app_entry.status, notes=app_entry.notes or "",
        resume_id=app_entry.resume_id, cover_letter_id=app_entry.cover_letter_id,
        applied_date=app_entry.applied_date, updated_at=app_entry.updated_at,
        created_at=app_entry.created_at,
    )


@router.delete("/applications/{app_id}")
def delete_application(app_id: str, db: Session = Depends(get_db)):
    entry = db.query(Application).filter(Application.id == app_id).first()
    if not entry:
        raise HTTPException(404, f"Application {app_id} not found")
    db.delete(entry)
    db.commit()
    return {"deleted": True}
