# TASK — Runbook d'exploitation locale

## Contexte Phase 3
Un runbook permet à n'importe quel développeur (ou agent) de lancer, tester et déboguer Eratos sans connaissance interne du code.

## Ce que tu dois faire

### Créer `docs/RUNBOOK.md`

Le runbook doit couvrir les sections suivantes :

---

#### 1. Prérequis

```markdown
## Prérequis
- Python 3.11+
- pip
- (optionnel) Docker pour isolation
```

#### 2. Installation

```bash
pip install -r requirements.txt
```

#### 3. Lancer l'API en local

```bash
uvicorn eratos.api.main:app --reload --port 8000
```

Vérification :
```bash
curl http://localhost:8000/health
# → {"status": "ok"}
```

#### 4. Lancer les tests

```bash
pytest tests/ -v                    # tous les tests
pytest tests/test_brick3.py -v      # une brick spécifique
pytest tests/ -k "e2e" -v          # tests e2e uniquement
pytest tests/ --tb=short -q        # résumé rapide
```

#### 5. Scénario complet — parcelle GE

Expliquer le flux complet avec la commande curl pour les 3 cas métier :
- Zone 5 standard
- Override PLQ
- Cas GD-07 jurisprudence

#### 6. Endpoints de supervision

```bash
GET  /health                  → état général
GET  /events/health           → état du journal d'événements
POST /events/recent           → N derniers événements
GET  /ontology/export/turtle  → ontologie en RDF/Turtle
POST /ontology/query/sparql   → requête SPARQL
```

#### 7. Diagnostic — problèmes courants

| Symptôme | Cause probable | Solution |
|----------|---------------|---------|
| `ModuleNotFoundError: eratos` | Pas dans le bon répertoire | Lancer depuis la racine du projet |
| `422 Unprocessable Entity` | Facts malformés | Vérifier les champs obligatoires |
| Réponse vide `reasoning_steps: []` | Faits insuffisants pour déclencher une règle | Ajouter `canton` et `zone` |
| `500 Internal Server Error` | Voir les logs uvicorn | `uvicorn eratos.api.main:app --reload --log-level debug` |

#### 8. Variables de configuration

Documenter les variables d'environnement disponibles dans `eratos/config.py`.

---

## Conventions
- Le runbook est en Markdown
- Exemples concrets avec vraies commandes curl
- Chaque commande testée et fonctionnelle

## Fichiers à créer
- `docs/RUNBOOK.md`

## Quand terminé
Dis à l'utilisateur :
> "Codex terminé Phase 3 runbook — diff prêt pour review Claude"
