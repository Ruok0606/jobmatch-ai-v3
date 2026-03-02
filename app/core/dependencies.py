"""Reusable FastAPI dependencies: auth, database session, rate limiting."""

from fastapi import Request, HTTPException, Depends
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db as _get_db
from app.core.rate_limiter import RateLimiter

_limiter = RateLimiter()


def get_db():
    """Yield a database session."""
    yield from _get_db()


def check_rate_limit(request: Request):
    """Enforce per-IP rate limit."""
    ip = request.client.host if request.client else "unknown"
    if not _limiter.check(ip):
        raise HTTPException(429, "Rate limit exceeded. Max 10 requests per minute.")


def verify_auth(request: Request):
    """Optional API key auth. Skipped if API_AUTH_KEY is empty."""
    if not settings.api_auth_key:
        return
    auth = request.headers.get("authorization", "")
    if not auth.startswith("Bearer ") or auth[7:] != settings.api_auth_key:
        raise HTTPException(401, "Invalid or missing API key")
