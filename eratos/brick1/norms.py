"""Brick 1 structured norm extraction candidates."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any

from .normalization import LegalTextNormalizer, NormalizedLegalText


_ARTICLE_REF_RE = re.compile(r"\bArt\.\s*(\d+[a-z]?)(?:\s+al\.\s*(\d+))?\b", re.IGNORECASE)
_LEADING_ARTICLE_PREFIX_RE = re.compile(
    r"^\s*(?:art\.?\s*\d+[a-z]?(?:\s+al\.?\s*\d+)?)\s*[:.\-–—]?\s*",
    re.IGNORECASE,
)
_EXCEPTION_RE = re.compile(
    r"\b(?:sauf|excepté|à l'exception de)\s+([^.;]+)",
    re.IGNORECASE,
)
_BONUS_RE = re.compile(
    r"\b(?:bonus|majoration|augment(?:é|ee|ée)?(?:\s+de)?)\s*(?:de\s*)?(\d+(?:[.,]\d+)?)\s*%",
    re.IGNORECASE,
)
_CONDITION_RE = re.compile(
    r"\b(?:si|lorsque|quand|dans le cas où)\s+([^.;]+)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class NormCandidate:
    text: str
    norm_type: str
    article_reference: str | None = None
    condition: str | None = None
    exception: str | None = None
    bonus: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "norm_type": self.norm_type,
            "article_reference": self.article_reference,
            "condition": self.condition,
            "exception": self.exception,
            "bonus": self.bonus,
            "metadata": dict(sorted(self.metadata.items())),
        }


@dataclass(frozen=True)
class DefinitionCandidate:
    text: str
    term: str
    definition: str
    norm_type: str = "definition"
    article_reference: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "term": self.term,
            "definition": self.definition,
            "norm_type": self.norm_type,
            "article_reference": self.article_reference,
        }


@dataclass(frozen=True)
class MetaNormCandidate:
    text: str
    meta_kind: str
    norm_type: str = "meta_norm"
    article_reference: str | None = None
    target_reference: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "meta_kind": self.meta_kind,
            "norm_type": self.norm_type,
            "article_reference": self.article_reference,
            "target_reference": self.target_reference,
        }


class NormExtractionEngine:
    """Deterministic extraction into defeasible-ready candidates."""

    def __init__(self, normalizer: LegalTextNormalizer | None = None) -> None:
        self.normalizer = normalizer or LegalTextNormalizer()

    def extract(self, raw_text: str) -> dict[str, Any]:
        normalized = self.normalizer.normalize(raw_text)
        definitions = self._extract_definitions(normalized)
        meta_norms = self._extract_meta_norms(normalized)
        norms = self._extract_norms(normalized)

        return {
            "normalized_legal_text": normalized.to_dict(),
            "definitions": [c.to_dict() for c in definitions],
            "meta_norms": [c.to_dict() for c in meta_norms],
            "norms": [c.to_dict() for c in norms],
        }

    def _extract_definitions(self, normalized: NormalizedLegalText) -> list[DefinitionCandidate]:
        results: list[DefinitionCandidate] = []
        patterns = [
            re.compile(
                r"^(?:art\.?\s*\d+[a-z]?(?:\s+al\.?\s*\d+)?)?\s*on entend par\s+(.+?)\s*:\s*(.+)$",
                re.IGNORECASE,
            ),
            re.compile(r"^(.+?)\s+désigne\s+(.+)$", re.IGNORECASE),
            re.compile(r"^(.+?)\s+est défini comme\s+(.+)$", re.IGNORECASE),
        ]
        for paragraph in normalized.paragraphs:
            cleaned = paragraph.replace("\n", " ").strip().rstrip(".; ")
            for pattern in patterns:
                match = pattern.match(cleaned)
                if not match:
                    continue
                term = match.group(1).strip(" \"'").capitalize()
                definition = match.group(2).strip(" \"'")
                results.append(
                    DefinitionCandidate(
                        text=paragraph,
                        term=term,
                        definition=definition,
                        article_reference=self._first_article_ref(paragraph),
                    )
                )
                break
        return results

    def _extract_meta_norms(self, normalized: NormalizedLegalText) -> list[MetaNormCandidate]:
        results: list[MetaNormCandidate] = []
        for paragraph in normalized.paragraphs:
            p = self._strip_leading_article_prefix(paragraph).lower()
            if "sauf disposition contraire" in p:
                results.append(
                    MetaNormCandidate(
                        text=paragraph,
                        meta_kind="exception_handling",
                        article_reference=self._first_article_ref(paragraph),
                        target_reference=self._first_cross_reference(paragraph),
                    )
                )
            elif "conformément à l'art." in p or "en vertu de l'art." in p:
                results.append(
                    MetaNormCandidate(
                        text=paragraph,
                        meta_kind="normative_scope_reference",
                        article_reference=self._first_article_ref(paragraph),
                        target_reference=self._first_cross_reference(paragraph),
                    )
                )
        return results

    def _extract_norms(self, normalized: NormalizedLegalText) -> list[NormCandidate]:
        results: list[NormCandidate] = []
        for paragraph in normalized.paragraphs:
            core_text = self._strip_leading_article_prefix(paragraph)
            norm_type = self._classify_operational_norm_type(core_text)
            if norm_type not in {"constitutive", "deontic"}:
                continue
            condition = self._match_group(_CONDITION_RE, core_text)
            exception = self._match_group(_EXCEPTION_RE, core_text)
            bonus = self._extract_bonus(core_text)
            results.append(
                NormCandidate(
                    text=paragraph,
                    norm_type=norm_type,
                    article_reference=self._first_article_ref(paragraph),
                    condition=condition,
                    exception=exception,
                    bonus=bonus,
                    metadata={"origin": "rule_based_v1"},
                )
            )
        return results

    def _classify_norm_type(self, paragraph: str) -> str:
        p = paragraph.lower()
        if self._looks_like_definition(p):
            return "definition"
        if "sauf disposition contraire" in p or "conformément à l'art." in p:
            return "meta_norm"
        if any(
            marker in p
            for marker in (
                "doit",
                "doivent",
                "est interdit",
                "sont interdits",
                "ne peut",
                "peut",
                "peut être augmenté",
                "peut être augmentée",
                "peut être porté",
                "peut être portée",
            )
        ):
            return "deontic"
        if any(marker in p for marker in ("constitue", "est composé de", "comprend")):
            return "constitutive"
        return "constitutive"

    def _classify_operational_norm_type(self, paragraph: str) -> str | None:
        p = paragraph.lower()
        if any(
            marker in p
            for marker in (
                "doit",
                "doivent",
                "est interdit",
                "sont interdits",
                "ne peut",
                "peut",
                "peut être augmenté",
                "peut être augmentée",
                "peut être porté",
                "peut être portée",
            )
        ):
            return "deontic"
        if any(marker in p for marker in ("constitue", "est composé de", "comprend")):
            return "constitutive"
        return None

    def _looks_like_definition(self, paragraph_lower: str) -> bool:
        return (
            "désigne" in paragraph_lower
            or paragraph_lower.startswith("on entend par")
            or "est défini comme" in paragraph_lower
        )

    def _first_cross_reference(self, text: str) -> str | None:
        refs: list[str] = []
        for match in _ARTICLE_REF_RE.finditer(text):
            article = match.group(1)
            alinea = match.group(2)
            refs.append(f"Art.{article}" if not alinea else f"Art.{article} al.{alinea}")
        if len(refs) >= 2:
            return refs[1]
        return refs[0] if refs else None

    def _first_article_ref(self, text: str) -> str | None:
        match = _ARTICLE_REF_RE.search(text)
        if not match:
            return None
        article = match.group(1)
        alinea = match.group(2)
        return f"Art.{article}" if not alinea else f"Art.{article} al.{alinea}"

    def _extract_bonus(self, text: str) -> str | None:
        match = _BONUS_RE.search(text)
        if not match:
            return None
        value = match.group(1).replace(",", ".")
        return f"{value}%"

    def _match_group(self, pattern: re.Pattern[str], text: str) -> str | None:
        match = pattern.search(text)
        if not match:
            return None
        return match.group(1).strip(" .;")

    def _strip_leading_article_prefix(self, text: str) -> str:
        return _LEADING_ARTICLE_PREFIX_RE.sub("", text).strip()
