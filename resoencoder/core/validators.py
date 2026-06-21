import logging
import re
from typing import Dict, Any, List, Union

logger = logging.getLogger("validators")

class ContentValidationError(Exception):
    """Exception raised for errors in content validation."""
    pass


# Bloom/cognitive-band verb cues used for a lightweight alignment heuristic.
# These are the action verbs typically expected at each band; presence of the
# band's verbs (and absence of much-higher-band verbs) signals alignment.
_BAND_VERBS = {
    "conceptual": {"define", "describe", "identify", "list", "recall", "recognize", "state", "name", "explain", "summarize"},
    "procedural": {"apply", "compute", "calculate", "execute", "implement", "solve", "perform", "use", "demonstrate", "follow"},
    "analytical": {"analyze", "compare", "contrast", "differentiate", "examine", "distinguish", "evaluate", "justify", "infer", "deduce"},
    "applicative": {"apply", "construct", "design", "develop", "model", "integrate", "adapt", "transfer", "implement", "build"},
    "creative": {"create", "design", "compose", "formulate", "synthesize", "invent", "propose", "generate", "devise", "produce"},
}


def _extract_text(content: Union[Dict[str, Any], Any]) -> str:
    """Flatten any content structure into a single searchable text blob."""
    if isinstance(content, str):
        return content
    parts: List[str] = []

    def _walk(obj: Any):
        if isinstance(obj, str):
            parts.append(obj)
        elif isinstance(obj, dict):
            for v in obj.values():
                _walk(v)
        elif isinstance(obj, (list, tuple)):
            for v in obj:
                _walk(v)

    _walk(content)
    return " ".join(parts)


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-zA-Z]+", text.lower())


def _count_syllables(word: str) -> int:
    word = word.lower()
    groups = re.findall(r"[aeiouy]+", word)
    count = len(groups)
    if word.endswith("e") and count > 1:
        count -= 1
    return max(1, count)


def validate_cognitive_alignment(content: Dict[str, Any], target_band: str) -> Dict[str, Any]:
    """
    Heuristic check that generated content uses action verbs appropriate to the
    target cognitive band. Returns a real, content-derived score in [0, 1].
    """
    text = _extract_text(content)
    tokens = set(_tokenize(text))
    if not tokens:
        return {"score": 0.0, "feedback": "Empty content — no text to evaluate."}

    band_key = (target_band or "").strip().lower()
    expected = _BAND_VERBS.get(band_key)
    if not expected:
        # Unknown band — we cannot assert alignment, report neutral/unknown.
        return {"score": 0.5, "feedback": f"Unknown target band '{target_band}'; alignment not assessed."}

    hits = expected & tokens
    # Score: presence of at least one band verb is a strong signal; scale by coverage.
    coverage = min(1.0, len(hits) / 3.0)  # 3+ distinct band verbs => full
    score = 0.55 + 0.45 * coverage if hits else 0.4
    feedback = (
        f"Found band-appropriate verbs {sorted(hits)} for '{target_band}'."
        if hits else
        f"No '{target_band}' action verbs detected; content may target a different band."
    )
    return {"score": round(score, 3), "feedback": feedback}


def validate_readability_score(content: Dict[str, Any], target_level: str) -> Dict[str, Any]:
    """
    Estimate readability via Flesch Reading Ease (computed from the content text)
    and judge it against the target level. Real, content-derived metric.
    """
    text = _extract_text(content)
    words = _tokenize(text)
    sentences = max(1, len(re.findall(r"[.!?]+", text)))
    if len(words) < 5:
        return {"score": 0.0, "appropriate": False,
                "feedback": "Too little text to assess readability."}

    syllables = sum(_count_syllables(w) for w in words)
    words_per_sentence = len(words) / sentences
    syllables_per_word = syllables / len(words)
    flesch = 206.835 - 1.015 * words_per_sentence - 84.6 * syllables_per_word
    flesch = max(0.0, min(100.0, flesch))

    # Map target reading level to an acceptable Flesch floor.
    lvl = (target_level or "").lower()
    if any(k in lvl for k in ("grade_6", "grade_7", "grade_8", "middle", "easy")):
        floor = 60.0
    elif any(k in lvl for k in ("grade_9", "grade_10", "high", "default")):
        floor = 45.0
    else:  # college / advanced
        floor = 30.0

    appropriate = flesch >= floor
    return {
        "score": round(flesch / 100.0, 3),
        "appropriate": appropriate,
        "feedback": (
            f"Flesch reading ease {flesch:.0f} (floor {floor:.0f} for '{target_level}'): "
            + ("appropriate." if appropriate else "harder to read than target.")
        ),
    }


def validate_factuality_consistency(content: Dict[str, Any], source_text: str) -> float:
    """
    Estimate factual grounding as the fraction of content content-words that also
    appear in the source material (containment overlap). Real, content-derived
    score in [0, 1]; higher means the content stays closer to the source.
    """
    content_tokens = set(_tokenize(_extract_text(content)))
    source_tokens = set(_tokenize(source_text or ""))
    if not content_tokens or not source_tokens:
        # Cannot verify against an empty source — return neutral rather than a
        # fabricated high score, so the caller does not over-trust it.
        return 0.5

    # Ignore very common stopwords so the overlap reflects substantive grounding.
    stop = {"the", "a", "an", "and", "or", "of", "to", "in", "is", "are", "for",
            "on", "with", "as", "by", "that", "this", "it", "be", "at", "from"}
    content_terms = content_tokens - stop
    if not content_terms:
        return 0.5
    overlap = len(content_terms & source_tokens) / len(content_terms)
    return round(overlap, 3)
