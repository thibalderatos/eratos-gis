"""Brick 1: NLP legal text mining — extract rules from Swiss law texts."""
from .nlp import EratosNLPEngine
from .normalization import LegalTextNormalizer, NormalizedLegalText
from .norms import (
    DefinitionCandidate,
    MetaNormCandidate,
    NormCandidate,
    NormExtractionEngine,
)

__all__ = [
    "DefinitionCandidate",
    "EratosNLPEngine",
    "LegalTextNormalizer",
    "MetaNormCandidate",
    "NormCandidate",
    "NormalizedLegalText",
    "NormExtractionEngine",
]
