"""Resume Intelligence — Parse PDF/DOCX/TXT into structured JSON.

Extracts:
  - Personal info (name, email, phone, LinkedIn, GitHub)
  - Skills (canonical, categorized by taxonomy)
  - Experience blocks
  - Education
  - Certifications
  - Summary / objective
  - Current title
  - Seniority level (entry / mid / senior / lead / executive)
  - Years of experience
  - Career trajectory (inferred progression)
  - Resume completeness score
"""

import re
import logging
from typing import Any, Dict, List, Optional

from app.core.skills_taxonomy import extract_skills_from_text, categorize_skills, skills_display_names

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
_PHONE_RE = re.compile(r"(?:\+?1[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)?\d{3}[-.\s]?\d{4}")
_LINKEDIN_RE = re.compile(r"linkedin\.com/in/[\w\-]+", re.I)
_GITHUB_RE = re.compile(r"github\.com/[\w\-]+", re.I)
_YEARS_RE = re.compile(r"(\d{1,2})\+?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:experience|exp)?", re.I)
_DEGREE_RE = re.compile(r"\b(bachelor|master|ph\.?d|mba|associate|b\.?s\.?|m\.?s\.?|b\.?a\.?|m\.?a\.?)\b", re.I)
_CERT_RE = re.compile(r"(?:certified|certification|certificate)\s*(?:in\s+)?([A-Za-z\s\-]+?)(?:\n|,|\.|\()", re.I)
_DATE_RANGE_RE = re.compile(
    r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}|20\d{2}|19\d{2})"
    r"\s*[-–—to]+\s*"
    r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}|20\d{2}|19\d{2}|present|current)",
    re.I,
)

# Seniority signals
_SENIORITY_KEYWORDS = {
    "executive": ["cto", "ceo", "cfo", "vp ", "vice president", "chief", "c-level", "principal"],
    "lead": ["lead", "staff", "head of", "team lead", "tech lead", "engineering manager"],
    "senior": ["senior", "sr.", "sr "],
    "mid": ["mid-level", "mid level", "intermediate", "software engineer ii"],
    "entry": ["junior", "jr.", "jr ", "intern", "entry-level", "entry level", "associate", "new grad"],
}


class ParserService:
    """Extract structured profile data from resume files."""

    def parse(self, file_bytes: bytes, filename: str) -> Dict[str, Any]:
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        try:
            if ext == "pdf":
                text = self._extract_pdf(file_bytes)
            elif ext == "docx":
                text = self._extract_docx(file_bytes)
            else:
                text = file_bytes.decode("utf-8", errors="replace")
        except Exception as e:
            logger.error("Failed to extract text from %s: %s", filename, e)
            return {"raw_text": "", "skills": [], "skills_by_category": {},
                    "resume_score": {"total": 0, "details": {}}}

        # Normalize broken PDF extraction: some PDFs put each word on its own
        # line with space-only lines (" ") between them. These space-only
        # separator lines differ from true blank lines ("") between paragraphs.
        # Only collapse runs of short fragments separated by space-only lines.
        lines = text.split("\n")
        out = []
        i = 0
        while i < len(lines):
            # Detect: short-fragment / space-only-line / short-fragment
            # Space-only means the raw line is whitespace but NOT empty
            if (i + 2 < len(lines)
                    and lines[i + 1] != "" and lines[i + 1].strip() == ""
                    and 0 < len(lines[i].strip()) <= 20
                    and 0 < len(lines[i + 2].strip()) <= 20):
                buf = lines[i].rstrip()
                i += 1
                while (i + 1 < len(lines)
                       and lines[i] != "" and lines[i].strip() == ""
                       and 0 < len(lines[i + 1].strip()) <= 20):
                    buf += " " + lines[i + 1].strip()
                    i += 2
                out.append(buf)
            else:
                out.append(lines[i])
                i += 1
        text = "\n".join(out)

        skills = extract_skills_from_text(text)
        experience_blocks = self._extract_experience(text)

        result = {
            "raw_text": text,
            "filename": filename,
            "personal_info": self._extract_contact(text),
            "skills": sorted(skills),
            "skills_by_category": categorize_skills(skills),
            "experience": experience_blocks,
            "education": self._extract_education(text),
            "certifications": self._extract_certifications(text),
            "summary": self._extract_summary(text),
            "current_title": self._extract_title(text),
            "seniority_level": self._infer_seniority(text),
            "years_experience": self._extract_years(text),
            "career_trajectory": self._infer_trajectory(experience_blocks),
        }
        result["resume_score"] = self._score(result)
        return result

    # ── Text extractors ────────────────────────────────────

    @staticmethod
    def _extract_pdf(data: bytes) -> str:
        import io
        from PyPDF2 import PdfReader
        reader = PdfReader(io.BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages)

    @staticmethod
    def _extract_docx(data: bytes) -> str:
        import io
        from docx import Document
        doc = Document(io.BytesIO(data))
        return "\n".join(p.text for p in doc.paragraphs)

    # ── Field extractors ───────────────────────────────────

    @staticmethod
    def _extract_contact(text: str) -> Dict[str, Optional[str]]:
        lines = text[:1500]
        email = _EMAIL_RE.search(lines)
        phone = _PHONE_RE.search(lines)
        linkedin = _LINKEDIN_RE.search(text)
        github = _GITHUB_RE.search(text)
        name = None
        for line in lines.split("\n")[:5]:
            line = line.strip()
            if line and not email or (email and email.group() not in line):
                if 2 <= len(line.split()) <= 4 and line[0].isupper():
                    name = line
                    break
        return {
            "name": name,
            "email": email.group() if email else None,
            "phone": phone.group() if phone else None,
            "linkedin": linkedin.group() if linkedin else None,
            "github": github.group() if github else None,
        }

    @staticmethod
    def _extract_experience(text: str) -> List[Dict[str, str]]:
        entries = []
        # Match section headers like "Experience", "Professional Experience",
        # "Work History", "Employment History", etc.
        exp_section = re.split(
            r"(?im)^\s*(?:professional\s+|relevant\s+)?(?:experience|work\s*history|employment(?:\s*history)?)\s*$",
            text,
        )
        if len(exp_section) < 2:
            return entries
        section = exp_section[1][:4000]

        # Strategy 1: Split on lines that contain a date range (role header lines).
        # These look like "Title, Company, Location — Month Year - Month Year"
        role_header_re = re.compile(
            r"^(.+?)"                           # title + company
            r"\s*[-–—]\s*"                       # separator dash
            r"((?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}|20\d{2}|19\d{2})"
            r"\s*[-–—to]+\s*"
            r"(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}|20\d{2}|19\d{2}|present|current))"
            r"\s*$",
            re.I | re.M,
        )

        role_matches = list(role_header_re.finditer(section))

        if role_matches:
            # Build entries from role headers + content between them
            for idx, m in enumerate(role_matches[:10]):
                title_line = m.group(1).strip().rstrip(",").rstrip(" —–-").strip()
                # Clean up titles that merged with end of previous bullet
                # e.g. "...improving metrics. Product Manager, Company"
                if ". " in title_line:
                    title_line = title_line.rsplit(". ", 1)[-1].strip()
                # Strip leading comma/whitespace from partial captures
                title_line = title_line.lstrip(", ").strip()
                date_str = m.group(2).strip()
                date_match = _DATE_RANGE_RE.search(date_str)
                date_range = f"{date_match.group(1)} – {date_match.group(2)}" if date_match else date_str

                # Content between this header and the next (or end of section)
                content_start = m.end()
                content_end = role_matches[idx + 1].start() if idx + 1 < len(role_matches) else len(section)
                content = section[content_start:content_end].strip()

                # Collect bullet points as detail
                bullets = []
                for line in content.split("\n"):
                    line = line.strip()
                    if not line:
                        continue
                    # Stop if we hit a known next-section header
                    if re.match(r"(?i)^(?:skills|education|certifications?|projects?|awards?|publications?)\s*$", line):
                        break
                    # Strip bullet markers
                    line = re.sub(r"^[•·▪▸\-\*]\s*", "", line)
                    if line:
                        bullets.append(line)

                detail = " ".join(bullets[:6])  # up to 6 bullet points
                entries.append({
                    "title": title_line,
                    "detail": detail,
                    "date_range": date_range,
                })
        else:
            # Fallback: original double-newline block splitting
            blocks = re.split(r"\n\s*\n", section)
            for block in blocks[:10]:
                lines = [ln.strip() for ln in block.strip().split("\n") if ln.strip()]
                if not lines:
                    continue
                title_line = lines[0]
                detail = " ".join(lines[1:3])
                date_match = _DATE_RANGE_RE.search(block)
                date_range = f"{date_match.group(1)} – {date_match.group(2)}" if date_match else None
                entries.append({
                    "title": title_line,
                    "detail": detail,
                    "date_range": date_range,
                })

        return entries[:8]

    @staticmethod
    def _extract_education(text: str) -> List[Dict[str, str]]:
        entries = []
        for m in _DEGREE_RE.finditer(text):
            start = max(0, m.start() - 100)
            context = text[start:m.end() + 200]
            entries.append({"degree": m.group(), "context": context.strip()[:200]})
        return entries[:4]

    @staticmethod
    def _extract_certifications(text: str) -> List[str]:
        return [m.group(1).strip() for m in _CERT_RE.finditer(text)][:10]

    @staticmethod
    def _extract_summary(text: str) -> Optional[str]:
        for pattern in [
            r"(?i)summary\s*[:\n](.+?)(?:\n\n|\n[A-Z])",
            r"(?i)(?:objective|profile)\s*[:\n](.+?)(?:\n\n|\n[A-Z])",
        ]:
            m = re.search(pattern, text, re.S)
            if m:
                return m.group(1).strip()[:500]
        return None

    @staticmethod
    def _extract_title(text: str) -> Optional[str]:
        common = ["engineer", "developer", "manager", "analyst", "designer", "director",
                   "architect", "lead", "consultant", "specialist", "coordinator", "scientist"]
        for line in text.split("\n")[:15]:
            line_lower = line.strip().lower()
            if any(t in line_lower for t in common) and len(line.strip()) < 80:
                return line.strip()
        return None

    @staticmethod
    def _extract_years(text: str) -> Optional[int]:
        m = _YEARS_RE.search(text)
        return int(m.group(1)) if m else None

    # ── NEW: Seniority inference ────────────────────────────

    @staticmethod
    def _infer_seniority(text: str) -> str:
        """Infer seniority level from title lines and keywords."""
        text_lower = text[:2000].lower()
        # Check in order of seniority (highest first)
        for level, keywords in _SENIORITY_KEYWORDS.items():
            for kw in keywords:
                if kw in text_lower:
                    return level
        return "mid"  # default

    # ── NEW: Career trajectory inference ────────────────────

    @staticmethod
    def _infer_trajectory(experience: List[Dict[str, str]]) -> List[Dict[str, Any]]:
        """Infer career progression from experience blocks."""
        trajectory = []
        for i, exp in enumerate(experience):
            title = exp.get("title", "")
            trajectory.append({
                "position": i + 1,
                "title": title,
                "date_range": exp.get("date_range"),
                "is_promotion": i > 0,  # simplified — could be same company
            })
        return trajectory

    # ── Resume scoring ──────────────────────────────────────

    @staticmethod
    def _score(parsed: Dict[str, Any]) -> Dict[str, Any]:
        pi = parsed.get("personal_info", {})
        contact = (15 if pi.get("email") else 0) + (5 if pi.get("phone") else 0)
        skills = min(len(parsed.get("skills", [])) * 3, 25)
        experience = min(len(parsed.get("experience", [])) * 5, 25)
        education = 15 if parsed.get("education") else 0
        summary = 15 if parsed.get("summary") else 0
        total = contact + skills + experience + education + summary
        return {
            "total": min(total, 100),
            "details": {
                "contact": contact,
                "skills": skills,
                "experience": experience,
                "education": education,
                "summary": summary,
            },
        }
