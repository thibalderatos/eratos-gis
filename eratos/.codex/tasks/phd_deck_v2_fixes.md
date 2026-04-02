# TASK — Deck v2 — Corrections ciblées (ajustements mineurs)

## Statut après review Claude : ✅ structure OK — corrections mineures seulement

## Ce qui est bien (ne pas toucher)
- 18 slides ✓ (dans la fourchette 18-22)
- Palette Midnight Executive correcte (1E2761, 0A0F2E, CADCFC) ✓
- Séquence des slides conforme à la spec ✓
- GD-07 présent et bien structuré ✓
- Données mesurées (0.02ms, 100%) ✓
- Citation Prakken & Sartor ✓

## 4 corrections à faire

### Fix 1 — Slide 5 (Formal Foundation) : remplacer bullets par contenu visuel
Actuellement : 3 bullet points texte
À faire : ajouter en bas de slide un encadré avec la définition formelle :
```
Définition 1 : r = ⟨id, type, priority, cond, concl, defeats⟩
Théorème 1 : terminaison en O(n² · m)
Contrainte : ∀r₃ₐ ∈ 3A, ∀r₃ᵦ ∈ 3B : priority(r₃ₐ) > priority(r₃ᵦ)
```
Police monospace, fond légèrement plus clair que background.

### Fix 2 — Slide 6 (Defeasible Solver) : ajouter pseudocode minimaliste
Actuellement : "RuleBase + FactBase + Defeater + Solver + ProofTree"
À faire : ajouter un snippet de 5-6 lignes en monospace sur la slide :
```
active ← {r ∈ Rules | cond(r, facts)}
args   ← build_arguments(active)
∀(A,B) ∈ args² : if A.defeats(B) → mark B DEFEATED
return {A ∈ args | A.status = ACTIVE}
```

### Fix 3 — Slide 9 (Golden Dataset) : ajouter le tableau avec les 7 cas
Actuellement : 2 bullet points seulement
À faire : ajouter le tableau (peut être petit, 8pt) :
```
ID    | Zone  | Metric   | Expected | Actual | ✓/✗
GD-01 | Zone5 | IUS      | 0.25     | 0.25   | ✓
...
GD-07 | Zone5 | H_max_m  | 10.0     | 10.0   | ✓ ← non-monotonic
```
GD-07 en surbrillance (fond légèrement différent).

### Fix 4 — Slide 13 (Technical Differentiation) : remplacer le texte par le tableau
Actuellement : 2 bullet points résumant la différenciation
À faire : le vrai tableau comparatif (spec demandait un tableau, pas des bullets) :
| Critère | OWL DL | LLM | Eratos |
|---------|--------|-----|--------|
| Non-monotonique | ✗ | ~ | ✓ |
| Trace légale | ✗ | ✗ | ✓ |
| Temporel | ✗ | ✗ | ✓ |
| Reproductible | ✓ | ✗ | ✓ |

Police petite pour tenir dans la slide, fond blanc sur les cellules Eratos.

---

## Quand terminé
> "Codex terminé — deck v2 fixes appliqués. Diff disponible pour review Claude."
