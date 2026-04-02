# PDCom Pipeline

Pipeline Python modulaire pour reconstruire une carte PDCom de synthèse comme jeu de données GIS multicouche, en prenant la légende comme source de vérité.

## Objectif

Ce projet traite la carte `PDCom_Pregny-Chambesy_2e_synthese.pdf` comme une carte de synthèse avec couches superposées :

- zones surfaciques ;
- réseaux linéaires ;
- symboles ponctuels ;
- trames/hachures ;
- symboles mixtes.

Le pipeline ne cherche pas à aplatir la carte en quelques zonages exclusifs. Il conserve les recouvrements et exporte plusieurs couches distinctes.

## Structure

```text
pdcom_pipeline/
  input/
    PDCom_Pregny-Chambesy_2e_synthese.pdf
  output/
    debug/
    gis/
    reports/
  src/
    main.py
    config.py
    pdf_to_image.py
    detect_layout.py
    legend_parser.py
    map_segmenter.py
    feature_classifier.py
    vectorize.py
    exporters.py
    utils.py
  requirements.txt
```

## Installation

Créer un environnement Python puis installer les dépendances :

```bash
cd /Users/thibald/Documents/eratos-gis/pdcom_pipeline
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Dépendances système souvent nécessaires :

- `poppler` pour `pdf2image`
- `tesseract` pour l'OCR

Sur macOS, si besoin :

```bash
brew install poppler tesseract
```

## Première exécution exacte sur ce PDF

Le PDF est déjà attendu ici :

`/Users/thibald/Documents/eratos-gis/pdcom_pipeline/input/PDCom_Pregny-Chambesy_2e_synthese.pdf`

Procédure recommandée :

1. Aller dans le projet.
2. Créer et activer l'environnement virtuel.
3. Installer les dépendances Python.
4. Vérifier que `tesseract` et `poppler` sont installés.
5. Lancer d'abord un smoke test.
6. Lancer ensuite le pipeline complet.

Commandes exactes :

```bash
cd /Users/thibald/Documents/eratos-gis/pdcom_pipeline
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
python3 main.py --smoke-test
python3 main.py --debug-first
```

Si `pdf2image` ou `pytesseract` échouent :

```bash
brew install poppler tesseract
```

## Exécution

Exécution standard depuis la racine du projet :

```bash
cd /Users/thibald/Documents/eratos-gis/pdcom_pipeline
python3 main.py --debug-first
```

Smoke test ciblé pour ce PDF :

```bash
cd /Users/thibald/Documents/eratos-gis/pdcom_pipeline
python3 main.py --smoke-test
```

## Sorties produites

- `output/debug/full_map.png`
- `output/debug/legend_crop.png`
- `output/debug/map_crop.png`
- `output/debug/class_previews/`
- `output/debug/masks/`
- `output/debug/overlays/`
- `output/gis/legend_model.json`
- `output/gis/detected_classes.json`
- `output/gis/polygons.geojson`
- `output/gis/lines.geojson`
- `output/gis/points.geojson`
- `output/gis/strategies.gpkg`
- `output/reports/extraction_report.md`
- `output/reports/pipeline.log`
- `output/reports/smoke_test_summary.json` en mode smoke test
- `output/reports/*_error.txt` si un stage échoue mais que le mode debug-first continue

## Vérifications attendues après le premier run

Après `python3 main.py --smoke-test`, on doit au minimum retrouver :

- `output/debug/full_map.png`
- `output/debug/legend_crop.png`
- `output/debug/map_crop.png`
- plusieurs fichiers dans `output/debug/masks/`
- plusieurs fichiers dans `output/debug/class_previews/`
- plusieurs fichiers dans `output/debug/overlays/`
- `output/gis/legend_model.json`
- `output/gis/detected_classes.json`
- `output/reports/pipeline.log`
- `output/reports/smoke_test_summary.json`

Après `python3 main.py --debug-first`, on doit en plus retrouver :

- `output/gis/polygons.geojson`
- `output/gis/lines.geojson`
- `output/gis/points.geojson`
- `output/gis/strategies.gpkg` si l'export Fiona/GDAL fonctionne sur la machine
- `output/reports/extraction_report.md`

## Qualité réaliste sur cette carte

Le pipeline fournit une base sérieuse et réutilisable, mais sur ce PDF précis il faut s'attendre à :

- une bonne récupération des grandes zones colorées et de plusieurs classes linéaires contrastées ;
- une qualité moyenne sur les classes très proches en couleur ;
- une qualité plus fragile sur les hachures fines, les symboles mixtes et certaines associations symbole/libellé si l'OCR est imparfait ;
- un besoin probable de raffinements ciblés dans `legend_parser.py` et `map_segmenter.py`.

## Points de raffinement probables

- détection plus robuste des blocs de légende ;
- signature de texture plus riche pour les trames ;
- meilleure extraction des lignes fines et fléchées ;
- modèles spécifiques par classe pour les symboles ponctuels ;
- géoréférencement si une référence spatiale devient disponible.

## Points de panne probables sur ce PDF

- `tesseract` absent : l'OCR des libellés échoue et des labels de fallback sont utilisés.
- `poppler` absent : la rasterisation du PDF échoue dès le début.
- légende mal isolée : le fallback prend la bande droite du document, ce qui reste exploitable pour un premier passage mais peut polluer le modèle de légende.
- classes très proches en couleur : certains masques restent vides ou trop larges.
- hachures fines et symboles mixtes : ce sont les classes les plus susceptibles d'apparaître comme ambiguës.
- export GeoPackage : selon l'installation locale de Fiona/GDAL, `strategies.gpkg` peut échouer même si les GeoJSON sont bien produits.

## Architecture

- `pdf_to_image.py` : rasterisation du PDF
- `detect_layout.py` : détection carte/légende
- `legend_parser.py` : extraction structurée de la légende
- `map_segmenter.py` : segmentation guidée par le modèle de légende
- `feature_classifier.py` : séparation polygones/lignes/points
- `vectorize.py` : conversion en géométries
- `exporters.py` : exports GIS et rapport
- `config.py` : paramètres centralisés

## Notes importantes

- Les géométries sont exportées en coordonnées image si aucun géoréférencement n'est disponible.
- Les classes ambiguës sont conservées dans `legend_model.json` et `detected_classes.json` avec score de confiance, au lieu d'être supprimées.
- Le GeoPackage est pensé comme un jeu de données de synthèse multicouche, pas comme un zonage exclusif simplifié.
