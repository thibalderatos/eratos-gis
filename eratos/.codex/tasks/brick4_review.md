# TASK — Review et complétion du Graph ML Engine (brick4)

## Contexte
`eratos/brick4/graph_ml.py` expose `EratosGraphMLEngine.predict(parcel_id)`.
L'interface est appelée depuis `api/main.py` : `GET /predict/{parcel_id}`.

## Ce que tu dois faire

1. **Lire** `brick4/graph_ml.py` en entier
2. **Vérifier** que `predict(parcel_id: str) -> list[dict]` est fonctionnel
3. **Compléter** si des stubs ou TODO existent
4. **Ajouter** des tests dans `tests/test_brick4.py`

## Interface à respecter (ne pas modifier la signature)
```python
class EratosGraphMLEngine:
    def predict(self, parcel_id: str) -> list[dict]:
        """Retourne une liste de contraintes prédites pour une parcelle."""
        ...
```

## Structure de retour attendue
```python
[
    {
        "metric": "H_max_m",
        "predicted_value": 12.5,
        "confidence": 0.78,
        "similar_parcels": ["CH111", "CH222"],
        "method": "knn_graph"
    },
    ...
]
```

## Règles
- Pas de dépendances externes lourdes (pas de torch, sklearn uniquement)
- Si le graph est vide → retourner liste vide, pas d'exception
- Toute prédiction inclut un champ `confidence` entre 0 et 1

## Quand terminé
Dis à l'utilisateur : "Codex terminé brick4 — diff prêt pour review Claude"
