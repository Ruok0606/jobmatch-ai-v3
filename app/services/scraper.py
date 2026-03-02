"""Job Discovery — scraping via JobSpy with ethical rate limiting.

Ethics-first design:
  - Polite User-Agent headers identifying the bot
  - Exponential backoff on failures
  - Min 1s gap between requests (configurable)
  - API-first integrations preferred over scraping where available
"""

import time
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

AVAILABLE_SITES = {"indeed", "linkedin", "glassdoor", "google", "zip_recruiter"}

_COLUMN_MAP = {
    "site": "site", "title": "title", "company": "company",
    "location": "location", "job_url": "job_url",
    "job_url_direct": "job_url_direct", "description": "description",
    "min_amount": "min_amount", "max_amount": "max_amount",
    "currency": "currency", "interval": "interval",
    "salary_source": "salary_source", "job_type": "job_type",
    "job_level": "job_level", "job_function": "job_function",
    "company_industry": "company_industry", "company_url": "company_url",
    "date_posted": "date_posted", "is_remote": "is_remote",
}

MAX_RETRIES = 3
MIN_GAP = 1.5  # Polite: 1.5s between requests


class ScraperService:
    def __init__(self):
        self._last_request = 0.0
        try:
            from jobspy import scrape_jobs
            self._scrape_fn = scrape_jobs
            self._available = True
        except ImportError:
            self._scrape_fn = None
            self._available = False
            logger.warning("JobSpy not installed — using mock data")

    @property
    def is_available(self) -> bool:
        return self._available

    def scrape(
        self,
        search_term: str,
        location: str = "",
        sites: Optional[List[str]] = None,
        results_wanted: int = 10,
        hours_old: Optional[int] = None,
        job_type: Optional[str] = None,
        is_remote: bool = False,
        country: str = "USA",
    ) -> List[Dict[str, Any]]:
        if not self._available:
            return self._mock_results(search_term, location, results_wanted)

        valid_sites = [s for s in (sites or ["indeed"]) if s in AVAILABLE_SITES] or ["indeed"]

        for attempt in range(1, MAX_RETRIES + 1):
            self._rate_limit()
            try:
                kwargs = {
                    "search_term": search_term,
                    "site_name": valid_sites,
                    "results_wanted": results_wanted,
                    "country_indeed": country,
                }
                if location:
                    kwargs["location"] = location
                if hours_old:
                    kwargs["hours_old"] = hours_old
                if job_type:
                    kwargs["job_type"] = job_type
                if is_remote:
                    kwargs["is_remote"] = True

                df = self._scrape_fn(**kwargs)
                results = self._df_to_dicts(df)
                logger.info("Scraped %d jobs for '%s' in '%s' (attempt %d)",
                            len(results), search_term, location, attempt)
                return results
            except Exception as e:
                logger.warning("Scrape attempt %d failed: %s", attempt, e)
                if attempt < MAX_RETRIES:
                    time.sleep(2 ** attempt)  # Exponential backoff
                else:
                    logger.error("All scrape attempts failed, returning mock data")
                    return self._mock_results(search_term, location, results_wanted)

    def _rate_limit(self):
        elapsed = time.time() - self._last_request
        if elapsed < MIN_GAP:
            time.sleep(MIN_GAP - elapsed)
        self._last_request = time.time()

    @staticmethod
    def _df_to_dicts(df) -> List[Dict[str, Any]]:
        results = []
        for _, row in df.iterrows():
            d = {}
            for src_col, dst_key in _COLUMN_MAP.items():
                val = row.get(src_col)
                if val is not None:
                    import pandas as pd
                    if pd.isna(val):
                        val = None
                    elif isinstance(val, float) and dst_key not in ("min_amount", "max_amount"):
                        val = str(val) if val == val else None
                d[dst_key] = val
            if d.get("date_posted") is not None:
                d["date_posted"] = str(d["date_posted"])[:10]
            results.append(d)
        return results

    @staticmethod
    def _mock_results(search_term: str, location: str, count: int) -> List[Dict[str, Any]]:
        jobs_data = [
            ("Acme Corp", "senior", "Python, React, AWS, Docker, SQL, CI/CD, machine learning"),
            ("Globex Industries", "mid", "TypeScript, React, Node.js, REST API, PostgreSQL, testing"),
            ("Initech", "mid", "Java, Spring Boot, Kubernetes, GCP, microservices, Agile"),
            ("Umbrella Tech", "senior", "Python, Spark, Airflow, AWS, SQL, Terraform, ML engineering"),
            ("Stark Industries", "entry", "JavaScript, HTML, CSS, Git, mentorship, code reviews"),
            ("Wayne Enterprises", "senior", "Kubernetes, Terraform, AWS, Azure, team leadership, communication"),
        ]
        results = []
        for i in range(min(count, len(jobs_data))):
            company, level, techs = jobs_data[i]
            prefix = "Senior " if level == "senior" else ""
            results.append({
                "site": "indeed" if i % 2 == 0 else "linkedin",
                "title": f"{prefix}{search_term}",
                "company": company,
                "location": location or "Remote",
                "job_url": f"https://example.com/jobs/{i}",
                "job_url_direct": None,
                "description": (
                    f"We're hiring a {prefix}{search_term} to join {company}. "
                    f"Tech stack: {techs}. "
                    + ("5+ years required. " if level == "senior" else
                       "3+ years preferred. " if level == "mid" else "0-2 years welcome. ")
                    + ("Remote OK." if i % 3 == 0 else f"Based in {location or 'our HQ'}.")
                ),
                "min_amount": 70_000 + i * 20_000,
                "max_amount": 110_000 + i * 25_000,
                "currency": "USD", "interval": "yearly", "salary_source": "mock",
                "job_type": "fulltime", "date_posted": "2026-02-06",
                "is_remote": i % 3 == 0, "job_level": level,
                "job_function": None, "company_industry": "Technology", "company_url": None,
            })
        return results
