# TASK — White Paper v2 — Expansion complète (retravail)
## Priorité : CRITIQUE — livrable bloquant après review Claude

## Problème constaté
La version v1 (`docs/whitepaper/eratos_whitepaper.docx`) est un **squelette de 918 mots** (~3 pages).
La spec demande **30-40 pages de contenu substantiel**.
Toutes les sections existent mais doivent être développées.

---

## Ce qu'il faut ajouter section par section

### Abstract (existant : OK — ne pas toucher)

### Section 1 — Introduction (+2 pages)
Développer :
- Contexte suisse en détail : 26 cantons, LCI GE Art. 59 et ss., LDTR, LAT Art. 14, OEREB/RDPPF
- Exemple concret introductif : un investisseur face à 3 règles conflictuelles sur une même parcelle
- Problème de recherche précis : "How can a system automatically resolve conflicting Swiss cantonal building regulations with reproducible legal traces?"
- Liste numérotée des 4 contributions de ce papier
- Plan de lecture : "Section 2 reviews… Section 3 formalizes… etc."

### Section 2 — Background (RÉÉCRIRE — +4 pages)
Pour chaque auteur, rédiger UN vrai paragraphe de 150-200 mots :

**Prakken & Sartor (1997)** : expliquer ce qu'est l'argument-based defeasible reasoning, la notion d'attaque et de defeat, pourquoi c'est le framework choisi pour Eratos.

**Governatori et al. (2004)** : détailler Defeasible Logic et l'application au raisonnement juridique, distinguer de la logique classique.

**Lam & Governatori (2009)** : expliquer SPINdle et son apport au compliance checking, et pourquoi Eratos va plus loin (multi-cantonal, temporel).

**Maedche & Staab (2001)** : détailler l'ontology learning par similarité fonctionnelle, lien direct avec brick2.

**Noy & McGuinness (2001)** : bonnes pratiques ontologiques (is-a, part-of, defines), mapping avec RelationType d'Eratos.

**Berman & Hafner (1987)** : fondations historiques de l'IA juridique, situer Eratos dans la continuité.

Terminer par un tableau comparatif 3 colonnes : "Approche | Contribution | Limitation pour notre cas".

### Section 3 — Formal Model (RÉÉCRIRE — +6 pages)

**3.1 — Defeasible Logic Framework** (+2 pages)
- Développer la preuve formelle de la terminaison O(n²·m) : induction sur la longueur des chaînes d'arguments
- Ajouter Définition 4 : ProofTree (nœuds = règles, arêtes = defeats)
- Ajouter Définition 5 : Argument Game (tour par tour entre arguments attaquants)
- Exemple formel complet du cas GD-07 avec les 3 règles et leur résolution pas à pas

**3.2 — Epistemic Hierarchy** (+1.5 pages)
- Formaliser avec Proposition 1 : "∀r₃ₐ ∈ Rules₃ₐ, ∀r₃ᵦ ∈ Rules₃ᵦ : priority(r₃ₐ) > max(priority(r₃ᵦ))"
- Justification : les règles légales positives (3A) ont certitude = 1.0 par construction (elles codent la loi) — une règle jurisprudentielle (3B, certitude 0.4-0.9) ne peut pas invalider une loi positive
- Contre-exemple : montrer ce qui se passerait si on mélangeait les niveaux

**3.3 — Ontology Model** (+2 pages)
- Définition formelle de ConceptNode avec ses propriétés fonctionnelles
- Algorithme d'induction d'équivalences (pseudo-code en 15-20 lignes)
- Mesure de similarité fonctionnelle : cos(v_PLQ, v_PPA) > threshold → équivalence
- Exemple PLQ (GE) ≡ PPA (VD) avec justification des propriétés partagées

### Section 4 — Architecture (+3 pages)
Développer chaque couche (1→7) en 1 paragraphe substantiel + sous-titre :
- Couche 1 : quelles APIs suisses, quels formats (GeoJSON, OEREB XML), schéma de validation
- Couche 2 : structure du graphe NetworkX, types de nœuds et relations, persistance
- Couches 3A/3B/3C : interfaces, types de retour, exemples
- Couche 4 : Scenario Generator → Constraint Solver → Evaluation → Ranking → Selector
- Couches 5-6 : format des sorties, portfolio metrics
- Couche 7 : feedback loop, recalibration des scores de confiance

Inclure le diagramme ASCII du flux complet.

### Section 5 — Implementation (+4 pages)

**5.1 — brick3 DefeasibleSolver** (+2 pages)
Pseudocode complet de l'argument game (25-30 lignes) :
```
function resolve(metric, facts, rules):
    active_rules = [r for r in rules if r.condition(facts)]
    arguments = build_arguments(active_rules)
    for each pair (A, B) in arguments × arguments:
        if A.defeats(B) and A.priority >= B.priority:
            mark B as DEFEATED
    winner = [A for A in arguments if A.status == ACTIVE]
    return ProofTree(winner, defeated_rules)
```
Description des structures de données clés (RuleBase, FactBase, Defeater, ProofTree).

**5.2 — brick2 OntologyEngine** (+1.5 pages)
Pseudocode de l'induction d'équivalences.
Exemple RDF/Turtle généré pour PLQ et PPA.
Requête SPARQL exemple : "quels plans s'appliquent à la Zone5 en GE ?"

**5.3 — API v1 Contract** (+0.5 pages)
Tableau des endpoints v1 avec payload examples.

### Section 6 — Evaluation (existante — étendre +2 pages)
- Détailler chaque cas GD-01 à GD-07 avec la chaîne de raisonnement (pas juste le tableau)
- Analyser GD-07 en profondeur : quelle règle active, quelle règle vaincue, quelle trace
- Discuter les métriques de temps (0.01-0.04 ms)
- Comparer avec complexité théorique O(n²·m) : avec n=16 règles, m=8 facts → 2048, ≈ cohérent avec 0.02ms

### Section 7 — Limitations (étendre +0.5 page)
Ajouter : couverture jurisprudentielle (estimation % des décisions GE couvertes).

### Références (reformater en ACM complet)
Chaque référence doit inclure : auteurs, année, titre complet entre guillemets, *journal/conference en italique*, volume(numéro), pages, DOI si disponible.

---

## Standards de forme

- Times New Roman 11pt body, Arial pour les headings
- Numérotation continue des pages (pied de page centré)
- En-tête : "Eratos Technical White Paper — Confidentiel — Avril 2026"
- Paragraphes avec espacement 1.15, pas d'espace entre paragraphes sauf sections
- Définitions dans un encadré (fond gris très léger) pour les distinguer visuellement

---

## Commandes utiles pour extraire les vrais pseudocodes

```bash
head -150 eratos/brick3/engine.py      # Algorithme de résolution
head -100 eratos/brick2/ontology.py    # Ontologie et similarité
cat eratos/brick3/rule_base.py         # Règles GE/VD
cat eratos/brick3/types.py             # Types fondamentaux
```

## Quand terminé
> "Codex terminé — white paper v2 PhD complet. Diff disponible pour review Claude."
