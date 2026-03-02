"""Skills Taxonomy — canonical skill list with categories, synonyms, and fuzzy matching.

This is the single source of truth for skill recognition across parser, matcher,
and optimizer. Every skill resolves to a canonical form, grouped by category.

To add a new skill: add it to TAXONOMY under the right category, plus any aliases.
"""

from __future__ import annotations
import re
from typing import Dict, FrozenSet, List, Optional, Set, Tuple


# ═══════════════════════════════════════════════════════════════════════════════
#  TAXONOMY: category → list of (canonical_name, [aliases...])
# ═══════════════════════════════════════════════════════════════════════════════

TAXONOMY: Dict[str, List[Tuple[str, List[str]]]] = {
    "languages": [
        ("python", ["py", "python3", "cpython"]),
        ("javascript", ["js", "es6", "es2015", "ecmascript", "es2020"]),
        ("typescript", ["ts"]),
        ("java", []),
        ("c++", ["cpp", "c plus plus"]),
        ("c#", ["csharp", "c sharp", "dotnet c#"]),
        ("go", ["golang"]),
        ("rust", []),
        ("ruby", []),
        ("swift", []),
        ("kotlin", []),
        ("php", []),
        ("scala", []),
        ("r", ["r language", "r programming"]),
        ("matlab", []),
        ("sql", ["structured query language"]),
        ("html", ["html5"]),
        ("css", ["css3", "sass", "scss", "less", "stylesheets"]),
    ],
    "frontend": [
        ("react", ["reactjs", "react.js", "react 18"]),
        ("angular", ["angularjs", "angular.js"]),
        ("vue", ["vuejs", "vue.js", "vue3"]),
        ("next.js", ["nextjs", "next"]),
        ("svelte", ["sveltekit"]),
        ("tailwind", ["tailwindcss", "tailwind css"]),
        ("redux", ["redux toolkit", "rtk"]),
        ("webpack", []),
        ("vite", []),
    ],
    "backend": [
        ("node.js", ["nodejs", "node"]),
        ("express", ["expressjs", "express.js"]),
        ("django", []),
        ("flask", []),
        ("fastapi", ["fast api"]),
        ("spring boot", ["spring", "spring framework"]),
        ("rails", ["ruby on rails", "ror"]),
        (".net", ["dotnet", "asp.net", "asp.net core"]),
        ("laravel", []),
        ("nestjs", ["nest.js"]),
    ],
    "cloud_infra": [
        ("aws", ["amazon web services", "ec2", "s3", "lambda", "aws cloud"]),
        ("azure", ["microsoft azure", "azure cloud"]),
        ("gcp", ["google cloud", "google cloud platform"]),
        ("docker", ["containerization", "containers", "dockerfile"]),
        ("kubernetes", ["k8s", "container orchestration", "helm", "kubectl"]),
        ("terraform", ["iac", "infrastructure as code", "hcl"]),
        ("ansible", []),
        ("linux", ["ubuntu", "centos", "rhel", "debian"]),
        ("nginx", []),
        ("serverless", ["aws lambda", "cloud functions"]),
    ],
    "data_ml": [
        ("machine learning", ["ml", "deep learning", "ai", "artificial intelligence"]),
        ("nlp", ["natural language processing", "text mining"]),
        ("computer vision", ["cv", "image recognition"]),
        ("pytorch", ["torch"]),
        ("tensorflow", ["tf", "keras"]),
        ("pandas", []),
        ("numpy", []),
        ("scikit-learn", ["sklearn"]),
        ("spark", ["apache spark", "pyspark"]),
        ("airflow", ["apache airflow"]),
        ("dbt", ["data build tool"]),
        ("tableau", []),
        ("power bi", ["powerbi"]),
        ("llm", ["large language models", "gpt", "foundation models"]),
    ],
    "databases": [
        ("postgresql", ["postgres", "psql"]),
        ("mysql", ["mariadb"]),
        ("mongodb", ["mongo"]),
        ("redis", []),
        ("elasticsearch", ["elastic", "opensearch"]),
        ("dynamodb", ["dynamo"]),
        ("cassandra", []),
        ("sqlite", []),
        ("neo4j", ["graph database"]),
    ],
    "devops_tools": [
        ("git", ["github", "gitlab", "bitbucket", "version control"]),
        ("ci/cd", ["continuous integration", "continuous deployment", "github actions", "jenkins", "circleci"]),
        ("grafana", []),
        ("prometheus", []),
        ("datadog", []),
        ("jira", ["atlassian jira"]),
    ],
    "apis_protocols": [
        ("rest", ["rest api", "restful", "rest apis"]),
        ("graphql", ["gql"]),
        ("grpc", ["g rpc"]),
        ("websockets", ["ws", "socket.io"]),
        ("kafka", ["apache kafka", "event streaming"]),
        ("rabbitmq", ["rabbit mq", "amqp"]),
    ],
    "practices": [
        ("agile", ["scrum", "kanban", "sprint", "agile methodology"]),
        ("tdd", ["test driven development", "unit testing"]),
        ("microservices", ["micro services", "service oriented"]),
        ("system design", ["architecture", "distributed systems"]),
        ("devops", ["sre", "site reliability"]),
    ],
    "soft_skills": [
        ("product management", ["product owner", "product strategy"]),
        ("project management", ["program management", "pmp"]),
        ("leadership", ["team lead", "people management", "engineering manager"]),
        ("communication", ["stakeholder management", "cross-functional"]),
        ("figma", ["ui design", "ux design"]),
        ("salesforce", ["sfdc"]),
        ("sap", []),
    ],
}


# ═══════════════════════════════════════════════════════════════════════════════
#  BUILD LOOKUP INDICES
# ═══════════════════════════════════════════════════════════════════════════════

# canonical_name → category
_SKILL_TO_CATEGORY: Dict[str, str] = {}

# alias_lower → canonical_name
_ALIAS_TO_CANONICAL: Dict[str, str] = {}

# All canonical skill display names
ALL_SKILLS: List[str] = []

# For substring matching in text: (display_name, lowercase_form)
_SKILLS_LOWER: List[Tuple[str, str]] = []


def _build_indices():
    """Build all lookup structures from TAXONOMY. Called once at import time."""
    for category, skills in TAXONOMY.items():
        for canonical, aliases in skills:
            _SKILL_TO_CATEGORY[canonical] = category
            _ALIAS_TO_CANONICAL[canonical] = canonical
            ALL_SKILLS.append(canonical)
            _SKILLS_LOWER.append((canonical, canonical.lower()))

            for alias in aliases:
                alias_lower = alias.lower()
                _ALIAS_TO_CANONICAL[alias_lower] = canonical
                # Also add aliases as search terms for text extraction
                _SKILLS_LOWER.append((canonical, alias_lower))


_build_indices()


# ═══════════════════════════════════════════════════════════════════════════════
#  PUBLIC API
# ═══════════════════════════════════════════════════════════════════════════════

def normalize(skill: str) -> str:
    """Resolve a skill string to its canonical form. Unknown skills pass through lowercased."""
    s = skill.lower().strip()
    return _ALIAS_TO_CANONICAL.get(s, s)


def get_category(skill: str) -> Optional[str]:
    """Return the category for a canonical skill name, or None if unknown."""
    return _SKILL_TO_CATEGORY.get(normalize(skill))


def _skill_matches_text(skill_lower: str, text_lower: str) -> bool:
    """Check if skill appears in text. Uses word boundaries for short skills (≤2 chars) to avoid false positives (e.g. 'r' in 'years')."""
    if len(skill_lower) <= 2:
        return bool(re.search(r"\b" + re.escape(skill_lower) + r"\b", text_lower))
    return skill_lower in text_lower


def _skill_count_in_text(skill_lower: str, text_lower: str) -> int:
    """Count occurrences of skill in text. Uses word boundaries for short skills."""
    if len(skill_lower) <= 2:
        return len(re.findall(r"\b" + re.escape(skill_lower) + r"\b", text_lower))
    return text_lower.count(skill_lower)


def extract_skills_from_text(text: str) -> Set[str]:
    """Find all known skills mentioned in a block of text. Returns canonical names."""
    text_lower = text.lower()
    found: Set[str] = set()
    for _display, skill_lower in _SKILLS_LOWER:
        if _skill_matches_text(skill_lower, text_lower):
            found.add(_ALIAS_TO_CANONICAL.get(skill_lower, skill_lower))
    return found


def categorize_skills(skills: Set[str]) -> Dict[str, List[str]]:
    """Group a set of canonical skills by category."""
    result: Dict[str, List[str]] = {}
    for skill in sorted(skills):
        cat = _SKILL_TO_CATEGORY.get(skill, "other")
        result.setdefault(cat, []).append(skill)
    return result


def skills_display_names() -> List[Tuple[str, str]]:
    """Return (canonical, lowercase) pairs for all known skills. Used by parser."""
    return list(_SKILLS_LOWER)
