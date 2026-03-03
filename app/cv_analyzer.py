from collections import Counter
from dataclasses import dataclass
import re
from pathlib import Path
from typing import List, Set


_DATA_DIR = Path(__file__).resolve().parent / "data"


def _load_wordlist(filename: str) -> Set[str]:
    """
    Loads one word/phrase per line from app/data/<filename>.
    Lines starting with # and empty lines are ignored.
    """
    path = _DATA_DIR / filename
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return set()

    items: Set[str] = set()
    for line in text.splitlines():
        s = line.strip().lower()
        if not s or s.startswith("#"):
            continue
        items.add(s)
    return items


STOPWORDS: Set[str] = _load_wordlist("stopwords.txt")
NOISE_WORDS: Set[str] = _load_wordlist("noise_words.txt")
SKILLS: Set[str] = _load_wordlist("skills.txt")
SKILL_PHRASES: Set[str] = _load_wordlist("skill_phrases.txt")

# Normalize common tech spellings to canonical tokens.
REPLACEMENTS = {
    "c++": "cpp",
    "c#": "csharp",
    ".net": "dotnet",
    "asp.net": "aspnet",
    "node.js": "nodejs",
    "next.js": "nextjs",
    "react.js": "react",
    "vue.js": "vue",
    "ci/cd": "cicd",
    "scikit-learn": "sklearn",
    "scikit learn": "sklearn",
}

_NON_ALPHA_RE = re.compile(r"[^a-z\s]+")
_WS_RE = re.compile(r"\s+")
_FILTER_WORDS = STOPWORDS | NOISE_WORDS
_ALLOWED_SHORT = {"c", "go", "r", "ai", "ui", "ux", "ml"}


@dataclass
class AnalysisResult:
    relevance_score: float
    missing_keywords: List[str]
    weak_keywords: List[str]
    summary: str
    suggestions: str


def _normalize(text: str) -> str:
    lowered = text.lower()
    for src, dst in REPLACEMENTS.items():
        lowered = lowered.replace(src, dst)
    return lowered


def _tokenize(text: str) -> List[str]:
    normalized = _normalize(text)
    raw_tokens = _NON_ALPHA_RE.sub(" ", normalized).split()

    tokens: List[str] = []
    for t in raw_tokens:
        if t in _FILTER_WORDS:
            continue
        if len(t) < 3 and t not in _ALLOWED_SHORT:
            continue
        tokens.append(t)

    return tokens


def _extract_skill_phrases(text: str) -> List[str]:
    normalized = _normalize(text)
    found = []
    for phrase in SKILL_PHRASES:
        if phrase in normalized:
            found.append(phrase)
    return found


def _extract_job_keywords(job_text: str) -> Set[str]:
    """
    Extract keywords from the job text with a bias towards real skills.

    We primarily keep words that match a hard-coded SKILLS list, plus detected
    SKILL_PHRASES. If the job text is sparse, we add a small number of strong
    fallback keywords (filtered heavily) to avoid "random words" output.
    """
    tokens = _tokenize(job_text)
    counts = Counter(tokens)

    keywords: Set[str] = (set(counts.keys()) & SKILLS) | set(_extract_skill_phrases(job_text))

    # If too few skills were detected (some job pages are noisy), add a small
    # number of frequent, long, non-noise tokens as fallback.
    if len(keywords) < 6:
        fallback: List[str] = []
        for w, c in counts.most_common(60):
            if w in keywords:
                continue
            if w in _FILTER_WORDS:
                continue
            if len(w) < 5:
                continue
            if c < 2:
                continue
            fallback.append(w)
            if len(fallback) >= 10:
                break
        keywords |= set(fallback)

    return keywords


def analyze_cv_against_job(cv_text: str, job_text: str) -> AnalysisResult:
    cv_tokens = _tokenize(cv_text)

    cv_counts = Counter(cv_tokens)

    job_keywords = _extract_job_keywords(job_text)
    job_counts = Counter(_tokenize(job_text))

    if not job_counts:
        return AnalysisResult(
            relevance_score=0.0,
            missing_keywords=[],
            weak_keywords=[],
            summary="No meaningful content detected in the job posting page.",
            suggestions=(
                "Make sure the link points to a public job description page with visible text, "
                "then try analyzing again."
            ),
        )

    # Treat phrases as present if every word is present at least once in the CV,
    # or if the full phrase appears in the normalized CV text.
    normalized_cv = _WS_RE.sub(" ", _normalize(cv_text))

    present_keywords: Set[str] = set()
    for kw in job_keywords:
        if " " in kw:
            if kw in normalized_cv:
                present_keywords.add(kw)
            else:
                if all(word in cv_counts for word in kw.split()):
                    present_keywords.add(kw)
        else:
            if kw in cv_counts:
                present_keywords.add(kw)

    missing_keywords = sorted(job_keywords - present_keywords)

    weak_keywords = sorted(
        [
            w
            for w in present_keywords
            if " " not in w and cv_counts[w] == 1 and job_counts[w] > 1
        ]
    )

    coverage = len(present_keywords) / max(len(job_keywords), 1)
    relevance_score = round(coverage * 100, 1)

    summary = (
        f"This job posting contains {len(job_keywords)} important keywords. "
        f"Your CV clearly covers {len(present_keywords)} of them. "
        f"{len(missing_keywords)} look missing and {len(weak_keywords)} look under-emphasised."
    )

    suggestions_lines: List[str] = []

    suggestions_lines.append("OVERVIEW")
    suggestions_lines.append(f"- Estimated relevance: {relevance_score}%")
    suggestions_lines.append(
        f"- Job keywords: {len(job_keywords)} | Covered in CV: {len(present_keywords)}"
    )
    suggestions_lines.append("")

    suggestions_lines.append("MISSING OR WEAKLY COVERED SKILLS")
    if missing_keywords:
        suggestions_lines.append(
            "- These job keywords are not clearly visible in your CV:"
        )
        for kw in missing_keywords[:25]:
            suggestions_lines.append(f"  • {kw}")
        if len(missing_keywords) > 25:
            suggestions_lines.append(
                f"  • ... and {len(missing_keywords) - 25} more keywords."
            )
    else:
        suggestions_lines.append(
            "- Good coverage: no obviously missing keywords from the job posting were detected."
        )

    if weak_keywords:
        suggestions_lines.append("")
        suggestions_lines.append(
            "- These skills appear only once in your CV but are emphasised in the job posting:"
        )
        for kw in weak_keywords[:25]:
            suggestions_lines.append(f"  • {kw}")
        if len(weak_keywords) > 25:
            suggestions_lines.append(
                f"  • ... and {len(weak_keywords) - 25} more keywords."
            )

    suggestions_lines.append("")
    suggestions_lines.append("ACTIONABLE NEXT STEPS")
    suggestions_lines.append(
        "- Add missing skills you genuinely have to your summary or relevant experience bullets."
    )
    suggestions_lines.append(
        "- Rephrase a few existing bullets to include the exact wording used in the job posting."
    )
    suggestions_lines.append(
        "- If your CV is long, remove or shorten less relevant content to make space for the key skills above."
    )

    suggestions = "\n".join(suggestions_lines)

    return AnalysisResult(
        relevance_score=relevance_score,
        missing_keywords=missing_keywords,
        weak_keywords=weak_keywords,
        summary=summary,
        suggestions=suggestions,
    )