import uuid
import logging

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.core.dependencies import get_db, check_rate_limit
from app.models.job import Job
from app.models.match import Match
from app.models.cover_letter import CoverLetter
from app.schemas.jobs import JobSearchRequest, JobSearchResponse, JobOut
from app.services.scraper import ScraperService, AVAILABLE_SITES

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["jobs"])
scraper = ScraperService()


@router.get("/jobs/sites")
def list_sites():
    return {"sites": sorted(AVAILABLE_SITES)}


@router.post("/jobs/search", response_model=JobSearchResponse)
def search_jobs(req: JobSearchRequest, db: Session = Depends(get_db), _=Depends(check_rate_limit)):
    search_id = uuid.uuid4().hex[:12]

    job_dicts = scraper.scrape(
        search_term=req.search_term, location=req.location, sites=req.sites,
        results_wanted=req.results_wanted, hours_old=req.hours_old,
        job_type=req.job_type.value if req.job_type else None,
        is_remote=req.is_remote, country=req.country,
    )

    # Deduplicate
    seen, unique = set(), []
    for d in job_dicts:
        key = ((d.get("title") or "").lower(), (d.get("company") or "").lower(),
               (d.get("location") or "").lower())
        if key not in seen:
            seen.add(key)
            unique.append(d)

    db_jobs = []
    for d in unique:
        job = Job(search_id=search_id, search_term=req.search_term, search_location=req.location, **d)
        db.add(job)
        db_jobs.append(job)
    db.commit()
    for j in db_jobs:
        db.refresh(j)

    return JobSearchResponse(
        search_id=search_id, total_jobs=len(db_jobs),
        jobs=[JobOut.model_validate(j) for j in db_jobs],
    )


@router.get("/searches/{search_id}/jobs", response_model=JobSearchResponse)
def get_search_jobs(search_id: str, db: Session = Depends(get_db)):
    jobs = db.query(Job).filter(Job.search_id == search_id).all()
    if not jobs:
        raise HTTPException(404, f"No jobs for search {search_id}")
    return JobSearchResponse(
        search_id=search_id, total_jobs=len(jobs),
        jobs=[JobOut.model_validate(j) for j in jobs],
    )


@router.get("/searches")
def list_searches(limit: int = Query(default=20, ge=1, le=100), db: Session = Depends(get_db)):
    results = (
        db.query(Job.search_id, Job.search_term, Job.search_location,
                 func.count(Job.id).label("job_count"),
                 func.min(Job.created_at).label("searched_at"))
        .group_by(Job.search_id)
        .order_by(func.min(Job.created_at).desc())
        .limit(limit).all()
    )
    return {"total": len(results), "searches": [
        {"search_id": r.search_id, "search_term": r.search_term,
         "location": r.search_location, "job_count": r.job_count,
         "searched_at": r.searched_at.isoformat() if r.searched_at else None}
        for r in results
    ]}


@router.delete("/searches/{search_id}")
def delete_search(search_id: str, db: Session = Depends(get_db)):
    jobs = db.query(Job).filter(Job.search_id == search_id).all()
    if not jobs:
        raise HTTPException(404, f"Search {search_id} not found")
    job_ids = [j.id for j in jobs]
    db.query(CoverLetter).filter(CoverLetter.job_id.in_(job_ids)).delete(synchronize_session=False)
    db.query(Match).filter(Match.job_id.in_(job_ids)).delete(synchronize_session=False)
    db.query(Job).filter(Job.search_id == search_id).delete(synchronize_session=False)
    db.commit()
    return {"deleted": True, "jobs_removed": len(job_ids)}
