# Eratos-GIS Roadmap 90 jours

Objectif: faire evoluer Eratos-GIS d'un MVP technique vers un moteur ontologique computationnel plus standard, testable et exploitable.

## Vision cible (J+90)

- Ontologie exportable en RDF/Turtle et interrogeable via SPARQL.
- Pipeline data->raisonnement plus robuste (qualite, observabilite, persistance).
- Contrat API consolide et pret pour integration produit.

## Phase 1 (J1-J30) - Standardisation ontologique minimale

### Livrables

- Export RDF/Turtle de l'ontologie seed.
- Endpoint API de requetage SPARQL en lecture.
- Tests unitaires et API pour garantir export/requetes.

### Criteres de succes

- Le projet expose un endpoint `GET /ontology/export/turtle`.
- Le projet expose un endpoint `POST /ontology/query/sparql`.
- Les tests associes passent en CI locale.

### Statut

- [x] Dependance `rdflib` ajoutee.
- [x] Export RDF/Turtle implemente.
- [x] Endpoint SPARQL implemente.
- [x] Tests Phase 1 ajoutes.

## Phase 2 (J31-J60) - Fiabilisation data et gouvernance

### Livrables

- Validation des donnees d'entree (schemas minimaux + controles d'integrite).
- Journalisation des runs critiques (ingestion, ontology, compile).
- Durcissement persistance (strategie de stockage configurable dev/prod).

### Criteres de succes

- Rapport de qualite de donnees par run.
- Tracabilite des operations clefs (ingestion, materialization, reasoning).
- Diminution des erreurs runtime silencieuses.

### Backlog initial

- [x] Ajouter un rapport de validation de connecteurs sources.
- [x] Standardiser les codes d'erreur API sur les endpoints critiques.
- [x] Introduire une couche de configuration de stockage.
- [x] Ajouter une journalisation structuree des runs critiques.

## Phase 3 (J61-J90) - Productisation et adoption

### Livrables

- Contrat API versionne pour parcours clef (reasoning, ontology, reporting).
- Jeu de tests e2e focalise sur 3 cas metier.
- Documentation d'exploitation (runbook dev/prod minimal).

### Criteres de succes

- Reproducibilite d'un scenario complet source->decision.
- API lisible pour un client externe sans connaissance interne du code.
- Reduction du temps d'integration pour un nouveau cas d'usage.

### Backlog initial

- [ ] Definir une version API `v1` cible.
- [ ] Ajouter tests e2e sur le flux compile + report.
- [ ] Ecrire runbook d'exploitation locale.

## Execution en cours

Cette roadmap est vivante: les items coches representent les travaux deja livres dans ce depot.
