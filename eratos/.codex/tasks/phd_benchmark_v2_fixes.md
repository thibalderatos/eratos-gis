# TASK — Benchmark Excel v2 — Corrections ciblées

## Statut après review Claude : ✅ quasi-conforme — 2 corrections importantes

## Ce qui est bien (ne pas toucher)
- 5 onglets présents dans le bon ordre ✓
- Headers navy #1E2761 gras blanc ✓
- Inputs en bleu (font color 0000FF) ✓
- Formules =IF() dans colonne Match ✓
- GD-07 en jaune #FFF59D ✓
- Onglet Comparatif : ✓ vert / ✗ rouge ✓
- Chart sur onglet Performance ✓
- Couleur colonne Eratos fond bleu léger ✓

---

## Correction 1 — IMPORTANTE : Performance data non mesurée

**Problème** : Les valeurs Time_ms_avg (4.2, 9.4, 18.9, 46, 93.5) semblent inventées.
La spec demandait "mesurer avec pytest benchmark" — pas estimer.

**À faire** :

1. Ajouter un script `docs/benchmark/run_benchmark.py` qui mesure réellement :
```python
from __future__ import annotations
import time
from eratos.brick3.engine import EratosReasoningEngine
from tests.golden_dataset import GOLDEN_DATASET

engine = EratosReasoningEngine()
for n in [10, 50, 100, 250, 500]:
    times = []
    for _ in range(n):
        case = GOLDEN_DATASET[_ % len(GOLDEN_DATASET)]
        t0 = time.perf_counter()
        engine.query(case["metric"], case["facts"], parcel_id="CH-BENCH")
        times.append((time.perf_counter() - t0) * 1000)
    avg = sum(times) / len(times)
    p95 = sorted(times)[int(0.95 * len(times))]
    print(f"N={n}: avg={avg:.3f}ms, p95={p95:.3f}ms")
```

2. Remplacer les valeurs de l'onglet Performance par les valeurs réellement mesurées depuis ce script.

3. Mettre à jour la note source : "Source: docs/benchmark/run_benchmark.py, Avril 2026, mesures réelles"

4. Ajouter une cellule de commentaire sur Time_ms_avg[1] : "Mesuré sur machine de dev, résultats indicatifs"

---

## Correction 2 — MINEURE : Certitude GD-07

**Observation** : GD-07 a `Certainty = 0.92` alors que le cas est censé retourner H_max_m = 10.0 avec certitude DETERMINISTIC (la jurisprudence en 3A).

**À vérifier** : lancer `python3 -c "from eratos.brick3.engine import EratosReasoningEngine; e = EratosReasoningEngine(); r = e.query('H_max_m', {'canton':'GE','zone':'Zone5','area_m2':820,'plq_height_m':14.0,'roof_type':'terrasse'}, 'CH-GD07'); print(r)"` et reporter la vraie valeur de certitude dans la cellule N8.

Si la valeur réelle est 0.92, annoter la cellule : "Certitude du mécanisme de défaisance (règle DEFEASIBLE)"
Si la valeur réelle est 1.0, corriger la cellule.

---

## Aucune autre modification

Le reste du classeur est conforme. Ne pas toucher aux autres onglets.

## Quand terminé
> "Codex terminé — benchmark v2 mesures réelles. Diff disponible pour review Claude."
