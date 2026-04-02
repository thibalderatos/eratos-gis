# Operations - supervision locale

Ce runbook couvre la supervision locale de la telemetrie Eratos.

## Prerequis

- API lancee localement:

```bash
uvicorn eratos.api.main:app --reload
```

- URL locale:

```bash
export ERATOS_API_BASE="http://127.0.0.1:8000"
```

## Endpoints telemetrie

### `POST /events/recent`

Recupere les derniers evenements, avec filtre optionnel par categorie.

Exemple:

```bash
curl -sS -X POST "$ERATOS_API_BASE/events/recent" \
  -H "Content-Type: application/json" \
  -d '{"limit": 20, "category": "compile"}'
```

Cas d'usage:

- debug rapide d'un flux (`compile`, `ingestion`, `ontology`, `dataset`)
- verification apres un run manuel

### `GET /events/health`

Donne une vue agregatee du journal telemetrie:

- total d'evenements
- repartition par categories
- timestamp du dernier evenement

Exemple:

```bash
curl -sS "$ERATOS_API_BASE/events/health"
```

### `GET /events/health/prometheus`

Expose des metriques texte pour scrape Prometheus.

Exemple:

```bash
curl -sS "$ERATOS_API_BASE/events/health/prometheus"
```

Si cet endpoint retourne `404`, la version locale ne l'expose pas encore.
Dans ce cas, vous pouvez:

- scraper `GET /events/health` via un petit bridge HTTP->Prometheus
- ou pousser les valeurs vers un Pushgateway depuis un script externe

## Branchement supervision externe simple

### Option A - scrape direct Prometheus

Configurer un target Eratos dans `prometheus.yml`:

```yaml
scrape_configs:
  - job_name: "eratos"
    metrics_path: /events/health/prometheus
    static_configs:
      - targets: ["127.0.0.1:8000"]
```

Puis verifier:

```bash
curl -sS "http://127.0.0.1:9090/api/v1/targets"
```

### Option B - fallback sans endpoint Prometheus

Polling JSON minimal sur `/events/health`:

```bash
watch -n 10 "curl -sS $ERATOS_API_BASE/events/health"
```

Ou export periodique vers votre stack externe (Grafana Agent, Telegraf, script cron).

## Routine operateur (5 min)

- verifier API: `GET /health`
- verifier activite telemetrie: `GET /events/health`
- verifier dernieres operations: `POST /events/recent`
- en cas de silence anormal: relancer un endpoint metier puis recontroler les evenements

## Seuils d'alerte proposes (local/pre-prod)

- `events_total` n'augmente pas pendant > 15 min alors que des appels metier sont emis.
- aucune categorie `compile` sur les 30 derniers evenements en periode de tests.
- plus de 20% d'events d'une categorie attendue absents sur une session de validation.

## Check manuel de latence (simple)

Mesurer rapidement la latence d'un endpoint critique:

```bash
time curl -sS -X POST "$ERATOS_API_BASE/events/recent" \
  -H "Content-Type: application/json" \
  -d '{"limit": 10}'
```

Recommandation locale:
- p95 ressenti < 1s pour les endpoints telemetrie.

## Liens utiles

- Runbook incident/recovery: `docs/RUNBOOK.md`
- Checklist de release: `docs/RELEASE_CHECKLIST.md`
- Test reel GE de bout en bout: `docs/TEST_REAL_PIPELINE.md`
