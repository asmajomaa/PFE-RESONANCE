"""
Pedagogical text sanitizer — pre-cascade cleaning for ingested content.

Runs once on extracted/OCR'd text BEFORE it is split into sections and fed to
the cognitive cascade, so every downstream step (embedding, band classification,
graph stitching) sees clean input.

Design note: an earlier version repaired mojibake with a raw
``encode('latin1').decode('utf-8')`` round-trip. That is destructive on *clean*
text — it silently deletes Greek letters, maths symbols, CJK and accented
characters (α, β, x², ö …). We now use **ftfy**, which repairs genuine mojibake
("SchrÃ¶dinger" → "Schrödinger") while leaving correct Unicode untouched.
"""
import re
import unicodedata
from typing import Optional

try:
    import ftfy
    _HAS_FTFY = True
except Exception:  # pragma: no cover - ftfy is a declared dependency
    _HAS_FTFY = False


class PedagogicalSanitizer:
    """Hardened, non-destructive sanitizer for pedagogical text."""

    # Standalone page-number / boilerplate lines commonly left by PDF extraction.
    _PAGE_LINE = re.compile(
        r"^\s*(?:page\s+)?\d+\s*(?:of\s+\d+)?\s*$",
        re.IGNORECASE | re.MULTILINE,
    )
    # Residual mojibake artifacts (used only as a quality signal, not for repair).
    _ARTIFACTS = re.compile(r"[ÃÂâ€œâ€™Â©®™]")
    # Whitespace normalisation.
    _TRAILING_WS = re.compile(r"[ \t]+(\n)")
    _MANY_BLANKLINES = re.compile(r"\n{3,}")
    _MANY_SPACES = re.compile(r"[ \t]{2,}")

    def __init__(self, min_length: int = 40):
        # Section-level minimum. Deliberately low so legitimate short sections
        # (a definition, a title, a formula caption) are NOT dropped.
        self.min_length = min_length

    def clean(self, text: str) -> str:
        """Repair and normalise text without destroying valid Unicode."""
        if not text:
            return ""

        # 1. Repair mojibake / fix encoding issues safely.
        if _HAS_FTFY:
            text = ftfy.fix_text(text)
        else:
            # Conservative fallback: only attempt the lossy round-trip when
            # mojibake artifacts are actually present AND it reduces them.
            if self._ARTIFACTS.search(text):
                try:
                    repaired = text.encode("latin1", "ignore").decode("utf-8", "ignore")
                    if (
                        len(self._ARTIFACTS.findall(repaired)) < len(self._ARTIFACTS.findall(text))
                        and len(repaired) >= 0.6 * len(text)
                    ):
                        text = repaired
                except Exception:
                    pass

        # 2. Drop control characters except tab / newline / carriage-return
        #    (form-feeds, NULs, zero-width junk, etc.).
        text = "".join(
            ch for ch in text
            if ch in "\t\n\r" or unicodedata.category(ch)[0] != "C"
        )

        # 3. Remove standalone page-number boilerplate lines.
        text = self._PAGE_LINE.sub("", text)

        # 4. Normalise whitespace without collapsing paragraph structure.
        text = self._TRAILING_WS.sub(r"\1", text)      # strip trailing spaces per line
        text = self._MANY_SPACES.sub(" ", text)         # collapse runs of spaces/tabs
        text = self._MANY_BLANKLINES.sub("\n\n", text)  # cap blank-line runs at 2

        return text.strip()

    def is_valid(self, text: str, min_length: Optional[int] = None) -> bool:
        """True if a (already-cleaned) chunk is worth ingesting as a node.

        Rejects empty/too-short fragments and near-pure-noise (mostly symbols or
        unrepaired mojibake). Conservative by design — when in doubt, keep it.
        """
        t = (text or "").strip()
        floor = self.min_length if min_length is None else min_length
        if len(t) < floor:
            return False

        # Reject if there's almost no real word content (e.g. a row of dashes).
        alnum = sum(ch.isalnum() for ch in t)
        if alnum < max(8, int(0.25 * len(t))):
            return False

        # Reject if mojibake artifacts still dominate (repair clearly failed).
        if len(self._ARTIFACTS.findall(t)) > 10:
            return False

        return True


# Singleton instance
sanitizer = PedagogicalSanitizer()
