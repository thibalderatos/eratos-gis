"""
ERATOS — Brique 1: NLP Legal Text Mining Engine
Extraction automatique de règles juridiques depuis textes légaux suisses

Problème fondamental:
  Les règles LCI sont encodées à la main dans RuleBase (Brique 3).
  À l'échelle de 26 cantons + jurisprudence + PLQ = impossible manuellement.

  Ce moteur lit un texte légal brut et produit un RuleSpec JSON
  directement injectable dans le RuleBase de Brique 3.

Architecture v1 (Sprint 1 — rule-based + regex):
  LegalTextParser   — segmentation du texte en articles
  ConditionExtractor— extrait les conditions IF/ALORS
  MetricExtractor   — extrait les valeurs numériques + unités
  ExceptionDetector — détecte les exceptions et dérogations
  RuleSpecBuilder   — assemble le RuleSpec Pydantic final
  RuleInjector      — injecte dans le RuleBase de Brique 3

Architecture v2 (production — ML):
  → Fine-tuning CamemBERT-legal sur golden dataset GE/VD
  → Active Learning avec juristes pour annotation
  → Même interface RuleSpec — Brique 3 ne voit pas la différence

Contrat de données (Data Contract):
  Tout output doit valider le schema RuleSpec (Pydantic).
  Si extraction incertaine → confidence < 0.8 → flag NEEDS_REVIEW.
  Jamais de texte libre vers Brique 3 — uniquement JSON typé.

Référence académique:
  Lam & Governatori (2009) — Mining defeasible rules from legal text
  Waltl et al. (2017) — Automated extraction of legal norms (JURIX)
  Bommarito & Katz (2010) — Measuring the complexity of the law

Fichier: eratos/brick1/nlp.py
Dépendances: re, json (stdlib uniquement pour v1)
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, Any
from enum import Enum
import re
import json

from .norms import NormExtractionEngine

# ════════════════════════════════════════════════════════════════
# TYPES — DATA CONTRACTS (Pydantic-compatible)
# ════════════════════════════════════════════════════════════════

class ExtractionStatus(Enum):
    VALIDATED    = "validated"     # confiance >= 0.90 → injection directe
    NEEDS_REVIEW = "needs_review"  # confiance 0.65–0.90 → validation humaine
    REJECTED     = "rejected"      # confiance < 0.65 → ignoré

class RuleModality(Enum):
    OBLIGATION   = "obligation"    # "doit", "ne peut excéder"
    PERMISSION   = "permission"    # "peut être augmenté"
    PROHIBITION  = "prohibition"   # "est interdit"
    EXCEPTION    = "exception"     # "sauf", "excepté", "par dérogation"
    PRESUMPTION  = "presumption"   # "en règle générale"

@dataclass
class ExtractedMetric:
    name: str              # "IUS", "hauteur", "recul", "surface"
    value: float
    unit: str              # "m", "ratio", "%", "m²"
    operator: str          # "<=", ">=", "==", ">", "<"
    confidence: float

@dataclass
class ExtractedCondition:
    condition_text: str    # texte brut de la condition
    variables: dict        # {"zone": "H5", "energy_std": "HPE"}
    confidence: float

@dataclass
class ExtractedBonus:
    condition: str
    modifier_type: str     # "absolute" | "relative"
    modifier_value: float
    target_metric: str
    confidence: float

@dataclass
class RuleSpec:
    """
    Contrat de données strict.
    Produit par Brique 1, consommé par Brique 3 (RuleBase).
    Jamais de champ libre non typé.
    """
    rule_id: str
    source_article: str         # "LCI GE Art.59 al.1"
    source_document: str        # "LCI_GE_version_2024.pdf"
    territory: str              # "GE", "VD", "*"
    modality: RuleModality
    target_metric: str
    base_limit: Optional[ExtractedMetric]
    conditions: list[ExtractedCondition]
    bonuses: list[ExtractedBonus]
    exceptions: list[str]
    raw_text: str               # texte source pour audit
    confidence: float
    status: ExtractionStatus
    extraction_model: str = "rule_based_v1"
    needs_human_review: bool = False

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "source_article": self.source_article,
            "source_document": self.source_document,
            "territory": self.territory,
            "modality": self.modality.value,
            "target_metric": self.target_metric,
            "base_limit": {
                "value": self.base_limit.value,
                "unit": self.base_limit.unit,
                "operator": self.base_limit.operator,
            } if self.base_limit else None,
            "conditions": [
                {"text": c.condition_text, "variables": c.variables}
                for c in self.conditions
            ],
            "bonuses": [
                {"condition": b.condition,
                 "modifier": b.modifier_value,
                 "type": b.modifier_type,
                 "target": b.target_metric}
                for b in self.bonuses
            ],
            "exceptions": self.exceptions,
            "confidence": round(self.confidence, 3),
            "status": self.status.value,
            "extraction_model": self.extraction_model,
            "needs_human_review": self.needs_human_review,
            "raw_text": self.raw_text[:200],  # tronqué pour lisibilité
        }


# ════════════════════════════════════════════════════════════════
# LEGAL TEXT PARSER — segmentation en articles
# ════════════════════════════════════════════════════════════════

class LegalTextParser:
    """
    Segmente un texte légal brut en articles individuels.
    Reconnaît les patterns typiques du droit suisse romand:
      Art. 59  /  Article 59  /  §59  /  al. 1
    """

    ARTICLE_PATTERNS = [
        r"Art(?:icle)?\.?\s*(\d+[a-z]?)\s*(?:al\.?\s*(\d+))?\s*[-–—]?\s*([^\n]+)",
        r"§\s*(\d+[a-z]?)\s*[-–—]?\s*([^\n]+)",
    ]

    ALINEA_PATTERN = r"(?:^|\n)\s*(\d+)\s*([A-Z][^.!?]*[.!?])"

    def segment(self, raw_text: str) -> list[dict]:
        """Retourne une liste de segments {article, alinea, text}."""
        segments = []
        lines = raw_text.strip().split('\n')
        current_article = None
        current_alinea = None
        buffer = []

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Détection article
            art_match = re.match(
                r"Art(?:icle)?\.?\s*(\d+[a-z]?)\s*(?:[-–—]\s*(.+))?",
                line, re.IGNORECASE
            )
            if art_match:
                if buffer and current_article:
                    segments.append({
                        "article": current_article,
                        "alinea": current_alinea,
                        "text": ' '.join(buffer),
                    })
                current_article = art_match.group(1)
                current_alinea = None
                buffer = [art_match.group(2) or ""]
                continue

            # Détection alinéa numéroté
            al_match = re.match(r"^(\d+)\s+(.+)", line)
            if al_match and current_article:
                if buffer:
                    segments.append({
                        "article": current_article,
                        "alinea": current_alinea,
                        "text": ' '.join(buffer),
                    })
                current_alinea = al_match.group(1)
                buffer = [al_match.group(2)]
                continue

            buffer.append(line)

        if buffer and current_article:
            segments.append({
                "article": current_article,
                "alinea": current_alinea,
                "text": ' '.join(buffer),
            })

        return segments


# ════════════════════════════════════════════════════════════════
# METRIC EXTRACTOR
# ════════════════════════════════════════════════════════════════

class MetricExtractor:
    """
    Extrait les valeurs numériques et métriques depuis un segment légal.
    Reconnaît: IUS, IOS, hauteur, recul, surface, pourcentage.
    """

    METRIC_PATTERNS = {
        "IUS": [
            r"(?:indice d['']utilisation|IUS)[^\d]*(\d+(?:[.,]\d+)?)\s*(%|m²|ratio)?",
            r"(\d+(?:[.,]\d+)?)\s*%\s*(?:de la surface|du terrain)",
            r"(?:surface|plancher)[^\.]*?(?:augmentée?|portée?)\s+à\s+(\d+(?:[.,]\d+)?)\s*%",
        ],
        "H_max_m": [
            r"hauteur[^\.]*?(?:ne peut|maximum|maximale)[^\.]*?(\d+(?:[.,]\d+)?)\s*m(?:ètres?)?",
            r"(\d+(?:[.,]\d+)?)\s*m(?:ètres?)?\s*(?:de hauteur|au faîte)",
        ],
        "setback_m": [
            r"recul[^\.]*(?:de|minimum|minimal)[^\.]*(\d+(?:[.,]\d+)?)\s*m",
            r"distance[^\.]*(?:limite|mitoyenne)[^\.]*(\d+(?:[.,]\d+)?)\s*m",
        ],
        "IOS": [
            r"(?:indice d['']occupation|IOS)[^\d]*(\d+(?:[.,]\d+)?)",
        ],
    }

    OPERATOR_WORDS = {
        "ne peut excéder": "<=", "ne doit pas dépasser": "<=",
        "maximum": "<=", "maximale": "<=", "au plus": "<=",
        "minimum": ">=", "minimale": ">=", "au moins": ">=",
        "égal à": "==", "est de": "==",
    }

    def extract(self, text: str) -> list[ExtractedMetric]:
        metrics = []
        text_lower = text.lower()

        for metric_name, patterns in self.METRIC_PATTERNS.items():
            for pattern in patterns:
                match = re.search(pattern, text_lower)
                if match:
                    raw_val = match.group(1).replace(',', '.')
                    try:
                        value = float(raw_val)
                    except ValueError:
                        continue

                    # Normalisation: % → ratio pour IUS
                    unit = "ratio"
                    if metric_name == "IUS" and value > 1:
                        value = value / 100
                        unit = "ratio"
                    elif metric_name in ("H_max_m", "setback_m"):
                        unit = "m"

                    # Détecter l'opérateur
                    operator = "<="  # défaut pour les limites
                    for word, op in self.OPERATOR_WORDS.items():
                        if word in text_lower:
                            operator = op
                            break

                    metrics.append(ExtractedMetric(
                        name=metric_name,
                        value=value,
                        unit=unit,
                        operator=operator,
                        confidence=0.85,
                    ))
                    break  # premier match suffit par métrique

        return metrics


# ════════════════════════════════════════════════════════════════
# CONDITION EXTRACTOR
# ════════════════════════════════════════════════════════════════

class ConditionExtractor:
    """
    Extrait les conditions d'application d'une règle.
    Reconnaît: zone, standard énergétique, type de bâtiment, surface.
    """

    ZONE_PATTERNS = [
        r"(?:en|dans la?|applicable en)\s+zone\s+([A-Z0-9][A-Za-z0-9]*)",
        r"zone\s+([A-Z][0-9][A-Za-z]?)\b",
    ]
    ENERGY_PATTERNS = [
        r"(THPE|HPE|Minergie(?:[-\s]P)?|standard énergétique élevé)",
    ]
    SURFACE_PATTERNS = [
        r"(?:surface|parcelle)[^\d]*(?:supérieure?|excède|dépasse)[^\d]*(\d+)\s*m²",
        r"(\d+)\s*m²\s*(?:et plus|minimum)",
    ]

    def extract(self, text: str) -> list[ExtractedCondition]:
        conditions = []
        text_check = text  # garder la casse pour THPE/HPE

        # Zone
        for pattern in self.ZONE_PATTERNS:
            m = re.search(pattern, text, re.IGNORECASE)
            if m:
                zone = m.group(1)
                if zone.isdigit():
                    zone = f"Zone{zone}"
                elif not zone.lower().startswith("zone") and re.fullmatch(r"[0-9]+[A-Za-z]?", zone):
                    zone = f"Zone{zone}"
                conditions.append(ExtractedCondition(
                    condition_text=f"zone == '{zone}'",
                    variables={"zone": zone},
                    confidence=0.90,
                ))

        # Standard énergétique
        for pattern in self.ENERGY_PATTERNS:
            m = re.search(pattern, text_check)
            if m:
                std = m.group(1).upper().replace(' ', '_').replace('-', '_')
                conditions.append(ExtractedCondition(
                    condition_text=f"energy_std == '{std}'",
                    variables={"energy_std": std},
                    confidence=0.88,
                ))

        # Surface parcelle
        for pattern in self.SURFACE_PATTERNS:
            m = re.search(pattern, text, re.IGNORECASE)
            if m:
                conditions.append(ExtractedCondition(
                    condition_text=f"area_m2 > {m.group(1)}",
                    variables={"area_m2_min": int(m.group(1))},
                    confidence=0.85,
                ))

        return conditions


# ════════════════════════════════════════════════════════════════
# EXCEPTION DETECTOR
# ════════════════════════════════════════════════════════════════

class ExceptionDetector:
    """
    Détecte les clauses d'exception et de dérogation.
    Ces clauses génèrent des DEFEATER dans Brique 3.
    """

    EXCEPTION_MARKERS = [
        r"(?:sauf|excepté|à l['']exception de|hormis)\s+([^,\.]+)",
        r"(?:par dérogation|à titre exceptionnel)[,\s]+([^\.]+)",
        r"(?:sous réserve de|sous condition de)\s+([^,\.]+)",
        r"(?:lorsque|si)\s+([^,\.]+),?\s+(?:cette règle ne s['']applique pas|la limite est levée)",
    ]

    def extract(self, text: str) -> list[str]:
        exceptions = []
        for pattern in self.EXCEPTION_MARKERS:
            for m in re.finditer(pattern, text, re.IGNORECASE):
                clause = m.group(1).strip()
                if len(clause) > 5:  # filtrer les faux positifs courts
                    exceptions.append(clause)
        return exceptions


# ════════════════════════════════════════════════════════════════
# BONUS EXTRACTOR
# ════════════════════════════════════════════════════════════════

class BonusExtractor:
    """
    Extrait les bonus conditionnels (cas Art.59 LCI GE).
    "peut être augmenté à 27.5% lorsque HPE"
    """

    BONUS_PATTERNS = [
        # "peut être augmenté à X% lorsque/quand/si CONDITION"
        (r"peut être (?:augmenté|augmentée|porté|portée)\s+(?:jusqu[''])?à\s+(\d+(?:[.,]\d+)?)\s*%\s+"
         r"(?:lorsque|quand|si|en cas de)\s+([^,\.]+)",
         "absolute"),
        # "une majoration de X% est accordée si CONDITION"
        (r"majoration de\s+(\d+(?:[.,]\d+)?)\s*%[^\s]*\s+"
         r"(?:si|lorsque|pour)\s+([^,\.]+)",
         "relative"),
        # "+10% IUS si Minergie"
        (r"\+\s*(\d+(?:[.,]\d+)?)\s*%\s+(?:IUS|indice)[^\s]*\s+"
         r"(?:si|pour|en cas de)\s+([^,\.]+)",
         "relative"),
    ]

    def extract(self, text: str,
                target_metric: str = "IUS") -> list[ExtractedBonus]:
        bonuses = []
        for pattern, modifier_type in self.BONUS_PATTERNS:
            for m in re.finditer(pattern, text, re.IGNORECASE):
                raw_val = m.group(1).replace(',', '.')
                try:
                    val = float(raw_val)
                except ValueError:
                    continue
                if modifier_type == "absolute" and val > 1:
                    val = val / 100
                elif modifier_type == "relative":
                    val = val / 100

                bonuses.append(ExtractedBonus(
                    condition=m.group(2).strip(),
                    modifier_type=modifier_type,
                    modifier_value=val,
                    target_metric=target_metric,
                    confidence=0.82,
                ))
        return bonuses


# ════════════════════════════════════════════════════════════════
# RULE SPEC BUILDER — assemblage final
# ════════════════════════════════════════════════════════════════

class RuleSpecBuilder:
    """
    Assemble les extractions en RuleSpec valide.
    Calcule la confiance globale et décide du statut.
    """

    def __init__(self):
        self.metric_ext    = MetricExtractor()
        self.cond_ext      = ConditionExtractor()
        self.exc_detector  = ExceptionDetector()
        self.bonus_ext     = BonusExtractor()

    def build(self, segment: dict,
              source_document: str,
              territory: str = "GE") -> Optional[RuleSpec]:

        text = segment.get("text", "")
        article = segment.get("article", "?")
        alinea  = segment.get("alinea", "")

        if len(text.strip()) < 20:
            return None

        # Extractions
        metrics    = self.metric_ext.extract(text)
        conditions = self.cond_ext.extract(text)
        exceptions = self.exc_detector.extract(text)
        bonuses    = self.bonus_ext.extract(text)

        if not metrics:
            return None  # pas de métrique → pas de règle exploitable

        # Métrique principale (première trouvée)
        main_metric = metrics[0]

        # Détection modalité
        text_lower = text.lower()
        if any(w in text_lower for w in ["interdit", "ne peut pas", "est exclu"]):
            modality = RuleModality.PROHIBITION
        elif any(w in text_lower for w in ["peut être", "peut dépasser", "est autorisé"]):
            modality = RuleModality.PERMISSION
        elif any(w in text_lower for w in ["sauf", "excepté", "par dérogation"]):
            modality = RuleModality.EXCEPTION
        else:
            modality = RuleModality.OBLIGATION

        # Confiance globale = moyenne pondérée
        confidences = [main_metric.confidence]
        if conditions:
            confidences.extend(c.confidence for c in conditions)
        if bonuses:
            confidences.extend(b.confidence for b in bonuses)
        global_conf = sum(confidences) / len(confidences)

        # Statut
        if global_conf >= 0.90:
            status = ExtractionStatus.VALIDATED
        elif global_conf >= 0.65:
            status = ExtractionStatus.NEEDS_REVIEW
        else:
            status = ExtractionStatus.REJECTED

        if status == ExtractionStatus.REJECTED:
            return None

        al_str = f" al.{alinea}" if alinea else ""
        return RuleSpec(
            rule_id=f"NLP_{territory}_Art{article}{al_str.replace(' ', '_')}_{main_metric.name}",
            source_article=f"LCI {territory} Art.{article}{al_str}",
            source_document=source_document,
            territory=territory,
            modality=modality,
            target_metric=main_metric.name,
            base_limit=main_metric,
            conditions=conditions,
            bonuses=bonuses,
            exceptions=exceptions,
            raw_text=text,
            confidence=round(global_conf, 3),
            status=status,
            needs_human_review=(status == ExtractionStatus.NEEDS_REVIEW),
        )


# ════════════════════════════════════════════════════════════════
# RULE INJECTOR — connexion vers Brique 3
# ════════════════════════════════════════════════════════════════

class RuleInjector:
    """
    Transforme un RuleSpec en Rule (Brique 3) et l'injecte dans RuleBase.
    C'est le pont entre Brique 1 (NLP) et Brique 3 (Reasoning).
    Seules les règles VALIDATED ou NEEDS_REVIEW+humain_approuvé sont injectées.
    """

    def inject(
        self,
        spec: RuleSpec,
        rule_base,
        *,
        allow_needs_review: bool = False,
        priority_override: int | None = None,
    ) -> bool:
        """
        Injecte spec dans rule_base.
        Retourne True si injection réussie.
        """
        from eratos.brick3.engine import Rule, RuleType, Certainty, Conclusion

        if spec.status == ExtractionStatus.REJECTED:
            return False
        if spec.needs_human_review and not allow_needs_review:
            return False  # attendre validation humaine

        # Construire la condition dynamique depuis les variables extraites
        conditions_vars = {}
        for cond in spec.conditions:
            conditions_vars.update(cond.variables)
        territory = spec.territory

        def make_condition(vars_snapshot, terr):
            def condition(facts):
                if facts.get("canton") != terr and terr != "*":
                    return False
                for key, val in vars_snapshot.items():
                    if key == "zone" and facts.get("zone") != val:
                        return False
                    if key == "energy_std" and facts.get("energy_std") != val:
                        return False
                    if key == "area_m2_min" and facts.get("area_m2", 0) <= val:
                        return False
                return True
            return condition

        def make_conclusion(metric, value, unit):
            def conclusion(facts):
                return Conclusion(metric, value, unit)
            return conclusion

        if not spec.base_limit:
            return False

        rule = Rule(
            id=spec.rule_id,
            label=spec.source_article,
            source=spec.source_article,
            rule_type=RuleType.DEFEASIBLE,
            certainty=Certainty.DETERMINISTIC
                      if spec.confidence >= 0.90
                      else Certainty.HIGH,
            priority=priority_override if priority_override is not None else 10,
            condition=make_condition(conditions_vars, territory),
            conclusion=make_conclusion(
                spec.target_metric,
                spec.base_limit.value,
                spec.base_limit.unit,
            ),
            notes=f"Extrait par NLP Brique 1 — confiance {spec.confidence}",
        )

        rule_base.register(rule)
        return True


# ════════════════════════════════════════════════════════════════
# INTERFACE PUBLIQUE
# ════════════════════════════════════════════════════════════════

class EratosNLPEngine:
    """Pipeline complet: texte légal → RuleSpecs → RuleBase."""

    def __init__(self):
        self.parser  = LegalTextParser()
        self.builder = RuleSpecBuilder()
        self.injector = RuleInjector()
        self.norm_engine = NormExtractionEngine()

    def process(self, raw_text: str,
                source_document: str,
                territory: str = "GE") -> dict:
        """
        Retourne rapport d'extraction:
          - specs extraites
          - stats confiance
          - règles prêtes à injecter
        """
        segments = self.parser.segment(raw_text)
        specs = []
        for seg in segments:
            spec = self.builder.build(seg, source_document, territory)
            if spec:
                specs.append(spec)

        structured = self.norm_engine.extract(raw_text)
        reasoning_candidates = self._build_reasoning_candidates(
            structured["norms"],
            source_document,
            territory,
        )

        return {
            "source_document": source_document,
            "territory": territory,
            "segments_parsed": len(segments),
            "rules_extracted": len(specs),
            "validated": sum(1 for s in specs
                             if s.status == ExtractionStatus.VALIDATED),
            "needs_review": sum(1 for s in specs
                                if s.status == ExtractionStatus.NEEDS_REVIEW),
            "specs": [s.to_dict() for s in specs],
            "normalized_legal_text": structured["normalized_legal_text"],
            "definitions": structured["definitions"],
            "meta_norms": structured["meta_norms"],
            "norm_candidates": structured["norms"],
            "reasoning_candidates": reasoning_candidates,
        }

    def preview_reasoning(
        self,
        raw_text: str,
        source_document: str,
        facts: dict,
        metric: str,
        parcel_id: str = "preview",
        territory: str = "GE",
    ) -> dict:
        """Prévisualise l'effet des règles NLP sur un raisonneur temporaire."""
        from eratos.brick3.engine import EratosReasoningEngine

        report = self.process(raw_text, source_document, territory)
        engine = EratosReasoningEngine()
        injected_rule_ids: list[str] = []

        for seg in self.parser.segment(raw_text):
            spec = self.builder.build(seg, source_document, territory)
            if not spec:
                continue
            if self.injector.inject(
                spec,
                engine.rule_base,
                allow_needs_review=True,
                priority_override=100,
            ):
                injected_rule_ids.append(spec.rule_id)

        preview = engine.query(metric, facts, parcel_id=parcel_id)
        return {
            "metric": metric,
            "parcel_id": parcel_id,
            "injected_rule_ids": injected_rule_ids,
            "nlp_report": report,
            "proof": preview,
        }

    def _build_reasoning_candidates(
        self,
        norm_candidates: list[dict],
        source_document: str,
        territory: str,
    ) -> list[dict]:
        built: list[dict] = []
        for idx, candidate in enumerate(norm_candidates, start=1):
            metric = self._infer_target_metric(candidate)
            if not metric:
                continue
            value = self._infer_metric_value(candidate)
            if value is None:
                continue
            source_article = candidate.get("article_reference") or "Art.?"
            built.append(
                {
                    "candidate_id": f"KA_{territory}_{idx}_{metric}",
                    "source_document": source_document,
                    "source_article": source_article,
                    "territory": territory,
                    "target_metric": metric,
                    "suggested_value": value,
                    "unit": "ratio" if metric == "IUS" else "m",
                    "modality": candidate.get("norm_type", "deontic"),
                    "condition_text": candidate.get("condition"),
                    "exception_text": candidate.get("exception"),
                    "bonus_text": candidate.get("bonus"),
                    "raw_text": candidate.get("text", ""),
                    "origin": "brick1_structured_norms",
                }
            )
        return built

    def _infer_target_metric(self, candidate: dict) -> str | None:
        text = (candidate.get("text") or "").lower()
        if "indice d'utilisation" in text or "surface de plancher" in text:
            return "IUS"
        if "hauteur" in text:
            return "H_max_m"
        if "recul" in text or "distance à la limite" in text:
            return "setback_m"
        return None

    def _infer_metric_value(self, candidate: dict) -> float | None:
        text = candidate.get("text") or ""
        metric = self._infer_target_metric(candidate)
        if metric == "IUS":
            match = re.search(r"(\d+(?:[.,]\d+)?)\s*%", text)
            if match:
                return float(match.group(1).replace(",", ".")) / 100.0
            if candidate.get("bonus"):
                match = re.search(r"(\d+(?:[.,]\d+)?)", candidate["bonus"])
                if match:
                    return float(match.group(1).replace(",", ".")) / 100.0
        elif metric in {"H_max_m", "setback_m"}:
            match = re.search(r"(\d+(?:[.,]\d+)?)\s*m", text, re.IGNORECASE)
            if match:
                return float(match.group(1).replace(",", "."))
        return None


# ════════════════════════════════════════════════════════════════
# DEMO — Article 59 LCI Genève (texte réel simplifié)
# ════════════════════════════════════════════════════════════════

LCI_GE_ART59_SAMPLE = """
Art. 59 - Indice d'utilisation du sol

1 La surface de plancher de la construction ne peut excéder 25% de la surface de la parcelle.

2 Cette surface peut être augmentée à 27.5% lorsque la construction répond au standard HPE (haute performance énergétique).

3 Elle peut être portée à 30% lorsque la construction répond au standard THPE (très haute performance énergétique).

4 Lorsque la parcelle est située dans un périmètre de densification défini par le PDCom, la surface peut être augmentée à 44%, ou à 48% lorsque la construction répond au standard THPE.

5 Pour les parcelles dont la surface est supérieure à 5000 m², la surface de plancher peut être portée à 55%, ou à 60% en standard THPE, avec l'accord du département.

6 Les combles dont la hauteur est inférieure à 1.8 m ne sont pas comptabilisés dans la surface de plancher.
"""

LCI_GE_ART26_SAMPLE = """
Art. 26 - Gabarit et hauteur

1 Dans la zone 5, la hauteur maximale des constructions est de 10 mètres au faîte.

2 Dans la zone 4B, la hauteur maximale des constructions ne peut excéder 11 mètres.

3 Le recul minimal par rapport à la limite de propriété est de 5 mètres, ou de la moitié de la hauteur si celle-ci est supérieure à 10 mètres.
"""

if __name__ == "__main__":
    engine = EratosNLPEngine()

    print("\n" + "═"*65)
    print("  ERATOS — Brique 1: NLP Legal Text Mining")
    print("═"*65)

    for label, text, art in [
        ("Art.59 — IUS", LCI_GE_ART59_SAMPLE, "59"),
        ("Art.26 — Hauteur", LCI_GE_ART26_SAMPLE, "26"),
    ]:
        print(f"\n── {label} ──")
        report = engine.process(text, f"LCI_GE_Art{art}_sample.txt", "GE")
        print(f"  Segments analysés  : {report['segments_parsed']}")
        print(f"  Règles extraites   : {report['rules_extracted']}")
        print(f"  Validées           : {report['validated']}")
        print(f"  À réviser          : {report['needs_review']}")
        for spec in report["specs"]:
            icon = "✓" if spec["status"] == "validated" else "?"
            print(f"\n  [{icon}] {spec['rule_id']}")
            print(f"      Métrique  : {spec['target_metric']}")
            if spec["base_limit"]:
                bl = spec["base_limit"]
                print(f"      Limite    : {bl['operator']} {bl['value']} {bl['unit']}")
            if spec["conditions"]:
                for c in spec["conditions"]:
                    print(f"      Condition : {c['text']}")
            if spec["bonuses"]:
                for b in spec["bonuses"]:
                    print(f"      Bonus     : {b['modifier']} ({b['condition']})")
            print(f"      Confiance : {spec['confidence']}")

    with open("eratos_brick1_specs.json", "w") as f:
        report_all = engine.process(
            LCI_GE_ART59_SAMPLE + LCI_GE_ART26_SAMPLE,
            "LCI_GE_sample.txt", "GE"
        )
        json.dump(report_all, f, indent=2, ensure_ascii=False)
    print("\n  → eratos_brick1_specs.json exporté")
