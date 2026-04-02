# BRIEFING — Eratos PhD Documentation Sprint
**Date : Avril 2026 — À coller directement dans Codex ou Cursor**

---

Tu es le **senior engineer** sur le projet Eratos. Ton architecte (Claude) t'a préparé un sprint complet de documentation académique et technique. Avant toute chose, lis :

1. `eratos/.codex/CODEX_BRIEF.md` — état complet du projet et conventions
2. `eratos/ARCHITECTURE.md` — les 7 couches épistémiques
3. `eratos/CLAUDE.md` — rôles et interfaces

---

## Contexte du sprint

Eratos est un **moteur ontologique computationnel** pour le droit de la construction suisse. Il combine :
- Logique défaisable non-monotonique (Prakken & Sartor, 1997)
- Ontologie RDF inter-cantonale auto-induite (brick2 + rdflib)
- 16 bricks Python spécialisées, API FastAPI, golden dataset de 7 cas juridiques

Le système fonctionne. La Phase 1 et Phase 2 de la roadmap sont terminées. La Phase 3 est en cours.

**Ta mission pour ce sprint** : produire 3 documents de niveau **doctorat / senior Palantir** qui permettent de présenter, valider et déployer ce système devant n'importe quel expert.

---

## Tes 3 tâches — dans cet ordre

### TÂCHE 1 — White Paper académique (DOCX + PDF)
**Spec complète** : `eratos/.codex/tasks/phd_whitepaper.md`
**Skill à utiliser** : lire `eratos/.codex/skills/docx/SKILL.md` AVANT d'écrire une ligne
**Output** : `docs/whitepaper/eratos_whitepaper.docx`

Standard : thèse PhD soumise à ISWC ou AAAI. Définitions formelles, théorèmes avec preuves, citations réelles, 30-40 pages. Chaque affirmation prouvée ou mesurée.

### TÂCHE 2 — Deck de présentation (PPTX)
**Spec complète** : `eratos/.codex/tasks/phd_deck_palantir.md`
**Skill à utiliser** : lire `eratos/.codex/skills/pptx/SKILL.md` + `pptxgenjs.md` AVANT de commencer
**Output** : `docs/deck/eratos_technical_deck.pptx`

Standard : principal engineer presenting at Palantir TechForum. Palette Midnight Executive (#1E2761). Pas de bullet points en cascade. Uniquement des données mesurées. 18-22 slides.

### TÂCHE 3 — Benchmark Excel (XLSX)
**Spec complète** : `eratos/.codex/tasks/phd_benchmark_xlsx.md`
**Skill à utiliser** : lire `eratos/.codex/skills/xlsx/SKILL.md` AVANT de commencer
**Output** : `docs/benchmark/eratos_benchmark.xlsx`

Standard : data scientist senior Palantir. Couleurs industry-standard (bleu=inputs, noir=formules). 5 onglets. Zéro erreur de formule.

---

## Ce que tu NE dois PAS faire

- Toucher `brick3/engine.py`, `brick2/ontology.py`, `brick5/temporal.py`, `brick6/solver.py`
- Inventer des chiffres de performance — utilise uniquement ce qui est mesurable depuis le code
- Écrire des assertions vagues ("le système est performant") — uniquement des chiffres
- Ignorer les specs détaillées dans `.codex/tasks/`

---

## Commandes pour explorer le code avant d'écrire

```bash
# Lire la structure des bricks
cat eratos/ARCHITECTURE.md

# Voir les cas du golden dataset
cat tests/golden_dataset.py

# Comprendre le moteur défaisable
head -80 eratos/brick3/engine.py

# Voir les règles GE
cat eratos/brick3/rule_base.py

# Voir l'ontologie
head -60 eratos/brick2/ontology.py
```

---

## Références académiques à utiliser

- Prakken, H. & Sartor, G. (1997). "Argument-based extended defeasible reasoning." *Journal of Logic and Computation*, 7(2).
- Governatori, G. et al. (2004). "Defeasible Logic for Legal Reasoning." *Artificial Intelligence and Law*.
- Lam, H.P. & Governatori, G. (2009). "The making of SPINdle." *Rule Interchange and Applications*.
- Maedche, A. & Staab, S. (2001). "Ontology Learning for the Semantic Web." *IEEE Intelligent Systems*, 16(2).
- Noy, N.F. & McGuinness, D.L. (2001). "Ontology Development 101." *Stanford KSL Technical Report*.
- Berman, D.H. & Hafner, C.D. (1987). "The Potential of Artificial Intelligence to Help Solve the Crisis in our Legal System." *Law and Contemporary Problems*.

---

## Quand tu termines chaque tâche

Dis exactement :
> "Codex terminé — [nom de la tâche] prêt. Diff disponible pour review Claude."

L'utilisateur fera la review avec Claude avant de valider.

---

## Priorité si tu dois choisir

1. White Paper (le plus structurant)
2. Deck Palantir (le plus visible)
3. Benchmark Excel (le plus précis)

Commence par la Tâche 1. Bonne chance.
