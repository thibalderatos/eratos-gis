# E2E CASES (metier)

Cas e2e lisibles pour validation metier rapide.

## Cas 1 - Zone 5 GE standard

Objectif:
- verifier le pipeline nominal sur une parcelle GE en zone 5.

Entree:
- canton `GE`, zone `Zone5`, surface ~800 m2, energie `THPE`.

Attendus:
- `compile/from-source-run` retourne `reasoning_report`
- decision finale presente (`report.executive_summary.decision`)
- metriques telemetrie incrementent cote `compile`

## Cas 2 - Override PLQ

Objectif:
- verifier que la logique de priorite PLQ est prise en compte.

Entree:
- contexte GE avec contraintes PLQ explicites dans les facts/overrides.

Attendus:
- raisonnement montre la priorite de la regle speciale
- sortie compile coherent avec override PLQ
- trace observable via `/events/recent` (categorie `compile`)

## Cas 3 - Cas non monotone (GD-07)

Objectif:
- verifier un comportement de type exception/jurisprudence.

Entree:
- scenario reprenant le cas metier GD-07.

Attendus:
- evolution de conclusion conforme au cas de reference
- justification visible dans `reasoning_steps`
- telemetrie presente (`compile` + event timestamp recent)

## Trace minimale a conserver

Pour chaque cas:
- payload d'entree
- reponse compile
- snapshot `/events/health`
- extrait `/events/health/prometheus`

## Liens utiles

- Guide de test reel: `docs/TEST_REAL_PIPELINE.md`
- Operations/supervision: `docs/OPERATIONS.md`
- Runbook incident/recovery: `docs/RUNBOOK.md`
