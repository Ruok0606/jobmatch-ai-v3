"""Cover letter generation — Claude API with template fallback.

New in v3: Brand Voice profiles allow users to specify a writing style
(e.g., "Like Stripe's engineering blog" or "Warm and narrative-driven like Pixar").
"""

import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

TONES = {
    "professional": {
        "greeting": "Dear Hiring Manager,",
        "closing": "Best regards,",
        "desc": "professional, confident, and direct",
        "style": "Crisp sentences. No filler. Every sentence advances the case.",
    },
    "casual": {
        "greeting": "Hi there,",
        "closing": "Cheers,",
        "desc": "friendly, warm, and conversational",
        "style": "Like a sharp email to someone you respect. Contractions fine.",
    },
    "enthusiastic": {
        "greeting": "Dear Hiring Team,",
        "closing": "Excited to connect,",
        "desc": "energetic, passionate, and forward-leaning",
        "style": "Show genuine excitement. Active verbs. Specific about what excites you.",
    },
    "formal": {
        "greeting": "Dear Sir or Madam,",
        "closing": "Yours sincerely,",
        "desc": "highly formal, measured, and traditional",
        "style": "Complete sentences, no contractions. Suitable for law, finance, government.",
    },
}


class CoverLetterService:
    def __init__(self, api_key: str = ""):
        self._client = None
        if api_key:
            try:
                from anthropic import Anthropic
                self._client = Anthropic(api_key=api_key)
                logger.info("Claude API enabled for cover letters")
            except Exception as e:
                logger.warning("Claude API init failed: %s", e)

    @property
    def has_ai(self) -> bool:
        return self._client is not None

    def generate(
        self,
        resume: Dict[str, Any],
        job: Dict[str, Any],
        tone: str = "professional",
        brand_voice: Optional[str] = None,
        custom_instructions: Optional[str] = None,
    ) -> Dict[str, str]:
        if self._client:
            try:
                body = self._generate_with_claude(resume, job, tone, brand_voice, custom_instructions)
                return {"body": body, "method": "claude_api"}
            except Exception as e:
                logger.error("Claude API failed, falling back to template: %s", e)

        body = self._generate_from_template(resume, job, tone, custom_instructions)
        return {"body": body, "method": "template"}

    def _generate_with_claude(
        self, resume: Dict, job: Dict, tone: str,
        brand_voice: Optional[str], custom_instructions: Optional[str],
    ) -> str:
        name = resume.get("personal_info", {}).get("name", "the applicant")
        skills = resume.get("skills", [])
        title = resume.get("current_title", "professional")
        years = resume.get("years_experience")
        summary = resume.get("summary", "")

        job_title = job.get("title", "the open position")
        company = job.get("company", "your company")
        description = job.get("description", "")
        location = job.get("location", "")

        tc = TONES.get(tone, TONES["professional"])

        desc_lower = description.lower()
        matched_skills = [s for s in skills if s.lower() in desc_lower]
        other_skills = [s for s in skills if s.lower() not in desc_lower][:5]

        # Brand voice injection
        voice_instruction = ""
        if brand_voice:
            voice_instruction = f"\n<brand_voice>Write in this style: {brand_voice}</brand_voice>"

        system_prompt = f"""<role>
You are a hiring strategist who writes cover letters that get interviews.
Hiring managers spend 15-30 seconds scanning. Lead with the strongest match,
prove it with specifics, end with a reason to respond.
</role>

<goal>
Write a cover letter body that convinces the hiring manager to interview
this candidate for {job_title} at {company}.
</goal>

<tone>{tc['desc']}. {tc['style']}</tone>
{voice_instruction}

<constraints>
- NEVER fabricate skills or experience
- NEVER use: "I am writing to express my interest", "I believe I would be a great fit"
- If experience is sparse, focus on transferable skills
- If there are skill gaps, don't mention them — focus on what matches
- Do NOT include greeting, closing, signature, address, or date
</constraints>

<format>
Exactly 3 paragraphs, 200-300 words total:
PARAGRAPH 1 — THE HOOK: Strongest connection between candidate and role.
PARAGRAPH 2 — THE PROOF: Connect skills to requirements with concrete details.
PARAGRAPH 3 — THE CLOSE: What they'd bring + confident call to action.
</format>"""

        if custom_instructions:
            system_prompt += f"\n\n<user_instructions>{custom_instructions}</user_instructions>"

        skills_section = ""
        if matched_skills:
            skills_section += f"Skills matching this job: {', '.join(matched_skills[:8])}\n"
        if other_skills:
            skills_section += f"Additional skills: {', '.join(other_skills)}\n"

        user_prompt = f"""Write the cover letter body.

CANDIDATE:
Name: {name}
Current role: {title}
Experience: {f'{years} years' if years else 'not specified'}
{skills_section}{'Summary: ' + summary if summary else ''}

TARGET JOB:
Position: {job_title} at {company}
Location: {location or 'not specified'}

Job posting:
{description[:2500] if description else 'No description — write based on job title.'}"""

        response = self._client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1024,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        body = response.content[0].text.strip()
        return f"{tc['greeting']}\n\n{body}\n\n{tc['closing']}\n{name}"

    def _generate_from_template(
        self, resume: Dict, job: Dict, tone: str,
        custom_instructions: Optional[str],
    ) -> str:
        tc = TONES.get(tone, TONES["professional"])
        pi = resume.get("personal_info", {})
        name = pi.get("name", "[Your Name]")
        title = resume.get("current_title", "professional")
        skills = resume.get("skills", [])
        years = resume.get("years_experience")
        job_title = job.get("title", "the open position")
        company = job.get("company", "your company")
        description = job.get("description", "")

        desc_lower = description.lower()
        matched = [s for s in skills if s.lower() in desc_lower][:4]
        extras = [s for s in skills if s.lower() not in desc_lower][:3]

        if matched:
            hook = (f"Your {job_title} posting caught my attention — the focus on "
                    f"{matched[0]}{' and ' + matched[1] if len(matched) > 1 else ''} "
                    f"maps directly to what I've been building "
                    f"{'for the past ' + str(years) + ' years' if years else 'throughout my career'} "
                    f"as a {title}.")
        elif years:
            hook = (f"With {years} years as a {title}, I've been looking for a role "
                    f"that combines technical depth with real impact — "
                    f"the {job_title} position at {company} is exactly that.")
        else:
            hook = (f"The {job_title} role at {company} stands out because it "
                    f"aligns with the direction I've been building toward as a {title}.")

        all_skills = matched + extras
        if len(all_skills) >= 3:
            skill_str = ", ".join(all_skills[:-1]) + f", and {all_skills[-1]}"
            proof = (f"My core strengths include {skill_str}. "
                     f"I've applied these in production settings where quality and delivery "
                     f"both matter, and I'm ready to bring that rigor to {company}.")
        elif all_skills:
            proof = (f"I bring hands-on experience with {' and '.join(all_skills)}, "
                     f"along with a track record of delivering in fast-paced environments.")
        else:
            proof = (f"What I bring is a strong foundation in {title.lower()} work — "
                     f"the ability to learn quickly, ship reliably, and collaborate effectively.")

        close = (f"I'd welcome a conversation about how my background fits "
                 f"what {company} is building. I'm available at your convenience.")
        if custom_instructions:
            close += f" ({custom_instructions})"

        return f"{tc['greeting']}\n\n{hook}\n\n{proof}\n\n{close}\n\n{tc['closing']}\n{name}"
