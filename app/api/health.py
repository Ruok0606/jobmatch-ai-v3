from pathlib import Path
from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter()


@router.get("/")
def root():
    index = Path(__file__).parent.parent.parent / "static" / "index.html"
    if index.exists():
        return FileResponse(index)
    return {"app": "JobMatch AI", "status": "running"}


@router.get("/api/health")
def health():
    return {"status": "ok", "version": "3.0.0"}
