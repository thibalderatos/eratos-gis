"""Brick 1 legal text normalization primitives."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any


_SPACE_RE = re.compile(r"[ \t]+")
_NEWLINES_RE = re.compile(r"\n{3,}")
_SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+([,;:.!?])")
_MISSING_SPACE_AFTER_PUNCT_RE = re.compile(r"([,;:.!?])([^\s\n])")
_ARTICLE_REF_RE = re.compile(
    r"\b(?:art\.?|article)\s*(\d+[a-z]?)"
    r"(?:\s*(?:al\.?|alin[eé]a)\s*(\d+))?",
    re.IGNORECASE,
)
_LINE_ARTICLE_RE = re.compile(
    r"^\s*(?:art\.?|article)\s*(\d+[a-z]?)"
    r"(?:\s*(?:al\.?|alin[eé]a)\s*(\d+))?\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class NormalizedLegalText:
    """Deterministic normalized representation of legal text."""

    raw_text: str
    normalized_text: str
    paragraphs: tuple[str, ...] = field(default_factory=tuple)
    article_references: tuple[str, ...] = field(default_factory=tuple)
    article_line_index: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_text": self.raw_text,
            "normalized_text": self.normalized_text,
            "paragraphs": list(self.paragraphs),
            "article_references": list(self.article_references),
            "article_line_index": [dict(item) for item in self.article_line_index],
        }


class LegalTextNormalizer:
    """Rule-based legal text normalizer (stdlib only)."""

    def normalize(self, raw_text: str) -> NormalizedLegalText:
        text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
        text = self._normalize_lines(text)
        text = self._normalize_spacing_and_punctuation(text)
        text = _NEWLINES_RE.sub("\n\n", text).strip()
        paragraphs = tuple(part.strip() for part in text.split("\n\n") if part.strip())
        article_refs = self._extract_article_references(text)
        line_index = self._extract_article_line_index(text)
        return NormalizedLegalText(
            raw_text=raw_text,
            normalized_text=text,
            paragraphs=paragraphs,
            article_references=article_refs,
            article_line_index=line_index,
        )

    def _normalize_lines(self, text: str) -> str:
        normalized_lines: list[str] = []
        for line in text.split("\n"):
            clean = _SPACE_RE.sub(" ", line).strip()
            if clean:
                normalized_lines.append(clean)
            else:
                if normalized_lines and normalized_lines[-1] != "":
                    normalized_lines.append("")
        return "\n".join(normalized_lines).strip()

    def _normalize_spacing_and_punctuation(self, text: str) -> str:
        text = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", text)
        text = _MISSING_SPACE_AFTER_PUNCT_RE.sub(r"\1 \2", text)
        text = text.replace(" ;", ";").replace(" ,", ",")
        return text

    def _extract_article_references(self, text: str) -> tuple[str, ...]:
        refs = set[str]()
        for match in _ARTICLE_REF_RE.finditer(text):
            article = match.group(1)
            alinea = match.group(2)
            if alinea:
                refs.add(f"Art.{article} al.{alinea}")
            else:
                refs.add(f"Art.{article}")
        return tuple(sorted(refs))

    def _extract_article_line_index(self, text: str) -> tuple[dict[str, Any], ...]:
        entries: list[dict[str, Any]] = []
        for idx, line in enumerate(text.split("\n"), start=1):
            match = _LINE_ARTICLE_RE.match(line)
            if not match:
                continue
            article = match.group(1)
            alinea = match.group(2)
            reference = f"Art.{article}" if not alinea else f"Art.{article} al.{alinea}"
            entries.append(
                {
                    "line": idx,
                    "article": article,
                    "alinea": alinea,
                    "reference": reference,
                }
            )
        return tuple(entries)
