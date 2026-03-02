"""Semantic skill matching via Claude — "built REST services" ≈ "API development".

Augments keyword-based matching by detecting when resume demonstrates JD requirements
via different phrasing. Falls back to keyword-only when API key is unavailable.
"""

import json
import logging
import re
from typing import List, Set

logger = logging.getLogger(__name__)


class SemanticMatcher:
    """Uses Claude to identify semantic overlap between resume and JD requirements."""

    def __init__(self, api_key: str = ""):
        self._client = None
        if api_key:
            try:
                from anthropic import Anthropic
                self._client = Anthropic(api_key=api_key)
                logger.info("Claude API enabled for semantic matching")
            except Exception as e:
                logger.warning("Claude API init failed for semantic matcher: %s", e)

    @property
    def has_ai(self) -> bool:
        return self._client is not None

    def find_semantic_matches(
        self,
        resume_excerpt: str,
        missing_skills: List[str],
        max_resume_chars: int = 2500,
    ) -> Set[str]:
        """Identify which 'missing' JD skills are actually demonstrated in the resume.

        E.g. JD asks for "API development", resume says "built REST services" → match.

        Returns: Set of skill strings from missing_skills that ARE semantically covered.
        """
        if not self._client or not missing_skills or not (resume_excerpt or "").strip():
            return set()

        excerpt = (resume_excerpt or "")[:max_resume_chars].strip()
        skills_str = json.dumps(sorted(missing_skills))

        system = """You are a resume screening expert. Given a resume excerpt and a list of job requirement "skills"
that did NOT match literally, determine which requirements ARE demonstrated in the resume via different wording.

Examples of semantic equivalence:
- "built REST services" / "designed APIs" ≈ "API development"
- "led sprint planning" / "ran standups" ≈ "agile"
- "Python scripts" / "automation with Python" ≈ "python"
- "worked with stakeholders" ≈ "communication"
- "managed 3 engineers" ≈ "leadership"

Be conservative: only mark as matched when the resume CLEARLY demonstrates equivalent experience.
Do NOT match based on vague relevance—the candidate must have done something concrete."""

        user = f"""Resume excerpt:
---
{excerpt}
---

JD requirements that did NOT match literally: {skills_str}

Return ONLY a JSON array of the exact requirement strings from the list above that ARE semantically
demonstrated in the resume. Use the exact strings from the list. If none, return [].
Example: ["api development", "agile"]"""

        try:
            response = self._client.messages.create(
                model="claude-3-5-haiku-20241022",
                max_tokens=512,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            text = response.content[0].text.strip()
            # Extract JSON array (handle markdown code blocks)
            match = re.search(r"\[[\s\S]*?\]", text)
            if match:
                arr = json.loads(match.group())
                if isinstance(arr, list):
                    result = {s for s in arr if isinstance(s, str) and s in missing_skills}
                    if result:
                        logger.debug("Semantic matches found: %s", result)
                    return result
        except Exception as e:
            logger.warning("Semantic matching failed: %s", e)
        return set()
