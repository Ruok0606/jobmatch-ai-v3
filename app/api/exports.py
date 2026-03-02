import io
import csv
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.dependencies import get_db
from app.models.job import Job
from app.models.match import Match

router = APIRouter(prefix="/api/export", tags=["exports"])


@router.get("/jobs/{search_id}")
def export_jobs_csv(search_id: str, db: Session = Depends(get_db)):
    jobs = db.query(Job).filter(Job.search_id == search_id).all()
    if not jobs:
        raise HTTPException(404, "No jobs found")
    output = io.StringIO()
    w = csv.writer(output)
    w.writerow(["Title", "Company", "Location", "URL", "Remote",
                "Min Salary", "Max Salary", "Type", "Level", "Date Posted", "Site"])
    for j in jobs:
        w.writerow([j.title, j.company, j.location, j.job_url, j.is_remote,
                    j.min_amount, j.max_amount, j.job_type, j.job_level, j.date_posted, j.site])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=jobs_{search_id}.csv"},
    )


@router.get("/matches/{search_id}")
def export_matches_csv(
    search_id: str,
    resume_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    query = (db.query(Match, Job).join(Job, Match.job_id == Job.id)
             .filter(Job.search_id == search_id))
    if resume_id:
        query = query.filter(Match.resume_id == resume_id)
    results = query.order_by(Match.score.desc()).all()
    if not results:
        raise HTTPException(404, "No matches found")
    output = io.StringIO()
    w = csv.writer(output)
    w.writerow(["Score %", "Title", "Company", "Location",
                "Skills Matched", "Skills Missing", "Keyword Gaps",
                "Experience Alignment", "URL"])
    for m, j in results:
        bd = m.breakdown or {}
        w.writerow([
            f"{m.score*100:.0f}", j.title, j.company, j.location,
            "; ".join(m.skills_matched or []),
            "; ".join(m.skills_missing or []),
            "; ".join(bd.get("keyword_gaps", [])),
            bd.get("experience_alignment", ""),
            j.job_url,
        ])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=matches_{search_id}.csv"},
    )
