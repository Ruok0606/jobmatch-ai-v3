"""Resume Optimizer — Agentic bullet-point rewriter.

Takes original resume bullets and rewrites them to align with a specific JD,
WITHOUT fabricating skills, metrics, or experience the candidate doesn't have.

Design principles:
  1. Never hallucinate — only rephrase what already exists
  2. Inject JD keywords naturally where the candidate has genuine overlap
  3. Quantify impact where the original bullet implies it
  4. Produce bullets ready for HITL approval queue
"""

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class OptimizerService:
    """Rewrite resume bullets to align with a target job description."""

    def __init__(self, api_key: str = ""):
        self._client = None
        if api_key:
            try:
                from anthropic import Anthropic
                self._client = Anthropic(api_key=api_key)
                logger.info("Claude API enabled for resume optimization")
            except Exception as e:
                logger.warning("Claude API init failed for optimizer: %s", e)

    @property
    def has_ai(self) -> bool:
        return self._client is not None

    def optimize(
        self,
        resume: Dict[str, Any],
        job: Dict[str, Any],
        sections: List[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Rewrite resume bullets for a target JD.

        Args:
            resume: Parsed resume dict (from ParserService)
            job: Job dict (from DB)
            sections: Which sections to optimize (default: experience + summary)

        Returns:
            List of {original_text, optimized_text, targeted_keywords, section}
        """
        sections = sections or ["experience", "summary"]
        bullets = self._extract_bullets(resume, sections)

        if not bullets:
            logger.warning("No bullets found in sections: %s", sections)
            return []

        if self._client:
            try:
                return self._optimize_with_ai(bullets, resume, job)
            except Exception as e:
                logger.error("AI optimization failed, falling back to heuristic: %s", e)

        return self._optimize_heuristic(bullets, resume, job)

    def _extract_bullets(self, resume: Dict, sections: List[str]) -> List[Dict[str, str]]:
        """Pull individual bullet points from the specified resume sections."""
        bullets = []

        if "experience" in sections:
            for exp in resume.get("experience", []):
                title = exp.get("title", "")
                detail = exp.get("detail", "")
                # Split detail into individual bullets
                for line in detail.split(". "):
                    line = line.strip().rstrip(".")
                    if len(line) > 15:
                        bullets.append({"text": f"{line}.", "section": "experience", "context": title})

        if "summary" in sections:
            summary = resume.get("summary")
            if summary and len(summary) > 20:
                bullets.append({"text": summary, "section": "summary", "context": "Summary"})

        return bullets

    def _optimize_with_ai(
        self,
        bullets: List[Dict[str, str]],
        resume: Dict[str, Any],
        job: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Use Claude to rewrite bullets aligned to the JD."""
        job_title = job.get("title", "the position")
        company = job.get("company", "the company")
        description = (job.get("description") or "")[:2500]
        skills = resume.get("skills", [])

        bullet_text = "\n".join(
            f"[{i+1}] ({b['section']}) {b['text']}"
            for i, b in enumerate(bullets)
        )

        system_prompt = """<role>
You are a resume optimization expert. You rewrite bullet points to better match
a target job description while strictly preserving factual accuracy.
</role>

<rules>
CRITICAL CONSTRAINTS — VIOLATION = FAILURE:
1. NEVER add skills, tools, metrics, or experience the candidate doesn't have
2. NEVER fabricate numbers, percentages, or dollar amounts
3. ONLY rephrase and reframe existing content using JD-relevant language
4. If the original bullet mentions a vague achievement, you may suggest quantifying
   it with a placeholder like "[X%]" for the user to fill in
5. Inject JD keywords ONLY where the candidate has genuine overlap
6. Keep each bullet to 1-2 lines max
7. Use strong action verbs (Led, Architected, Shipped, Reduced, etc.)
</rules>

<output_format>
For each bullet, respond with EXACTLY this format:
BULLET [number]
ORIGINAL: [original text]
OPTIMIZED: [rewritten text]
KEYWORDS: [comma-separated JD keywords this bullet now targets]
---
</output_format>"""

        user_prompt = f"""Optimize these resume bullets for the following job:

TARGET: {job_title} at {company}
JD EXCERPT:
{description}

CANDIDATE SKILLS: {', '.join(skills[:15])}

BULLETS TO OPTIMIZE:
{bullet_text}"""

        response = self._client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=2048,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )

        return self._parse_ai_response(response.content[0].text, bullets)

    def _parse_ai_response(
        self,
        response_text: str,
        original_bullets: List[Dict[str, str]],
    ) -> List[Dict[str, Any]]:
        """Parse Claude's structured response into optimization results."""
        results = []
        blocks = response_text.split("---")

        for block in blocks:
            block = block.strip()
            if not block:
                continue

            optimized = ""
            keywords = ""

            for line in block.split("\n"):
                line = line.strip()
                if line.startswith("OPTIMIZED:"):
                    optimized = line[len("OPTIMIZED:"):].strip()
                elif line.startswith("KEYWORDS:"):
                    keywords = line[len("KEYWORDS:"):].strip()

            if optimized:
                # Find which original bullet this corresponds to
                bullet_idx = len(results)
                if bullet_idx < len(original_bullets):
                    orig = original_bullets[bullet_idx]
                    results.append({
                        "original_text": orig["text"],
                        "optimized_text": optimized,
                        "targeted_keywords": keywords,
                        "section": orig["section"],
                    })

        return results

    def _optimize_heuristic(
        self,
        bullets: List[Dict[str, str]],
        resume: Dict[str, Any],
        job: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Fallback: simple keyword injection when AI is unavailable."""
        from app.core.skills_taxonomy import extract_skills_from_text, normalize

        job_text = f"{job.get('title', '')} {job.get('description', '')}"
        job_skills = extract_skills_from_text(job_text)
        resume_skills = {normalize(s) for s in resume.get("skills", [])}
        overlap = job_skills & resume_skills

        results = []
        for bullet in bullets:
            text = bullet["text"]
            # Simple: prepend matching skill context if not already mentioned
            relevant = [s for s in overlap if s.lower() not in text.lower()][:2]
            if relevant:
                optimized = f"Leveraging {' and '.join(relevant)}, {text[0].lower()}{text[1:]}"
            else:
                optimized = text  # No change possible without AI

            results.append({
                "original_text": text,
                "optimized_text": optimized,
                "targeted_keywords": ", ".join(sorted(overlap)[:5]),
                "section": bullet["section"],
            })

        return results
