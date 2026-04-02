# Inventaire des métadonnées territoriales extractibles — Eratos

**Version document:** 2026-04-02  
**Sources auditées (hors repo):**

- `/Users/thibald/Downloads/sources_geodata_suisse-2.xlsx` — 56 feuilles, ~102k chaînes partagées (catalogue services, corpus structuré GE, statistiques dérivées).
- `/Users/thibald/Downloads/ERATOS_Knowledge_Base_Complete.xlsx` — 8 feuilles (bibliographie, normes, données CH, techno, pratiques, ontologies, index).

**Sources internes auditées:**

- `tests/golden_dataset.py` — 7 cas (GD-01 … GD-07).
- `tests/data/benchmark_corpus_ge_vd_v1.json` — 4 cas seed GE/VD (`benchmark_ge_vd_v1`).
- `tests/test_phase3_e2e.py` — faits injectés pour scénarios H_max / PLQ / terrasse.
- `eratos/brick0/catalog.py`, `eratos/brick0/metadata.py`, `eratos/brick17/capabilities.py`, `eratos/brick0/fetch.py` — pour statut *déjà câblé* dans le moteur.

**Export machine-readable canonique:** `eratos/research/metadata_inventory.py` → `METADATA_INVENTORY` (139 entrées validées; champs obligatoires listés dans `REQUIRED_FIELDS`).

---

## 1. Résumé exécutif

Les classeurs Excel ne sont pas seulement un annuaire d’URL : ils portent (1) des **métadonnées de services** (type de protocole, niveau institutionnel, endpoints), (2) des **tables attributaires déjà structurées** (zones GE, permis SAD, jurisprudence, loyers, parc immobilier), (3) des **corpus légaux fragmentés** (articles avec citations), (4) des **inventaires 3D** (tuiles SwissALTI3D avec bbox et URL). Le dépôt ajoute des **faits de test** et un **benchmark réglementaire** qui fixent les variables métier que le moteur raisonne déjà (canton, zone, surface, THPE, PLQ, type de toit, métriques H_max_m / IUS).

**En pratique aujourd’hui:** Eratos **consomme en production** surtout le **catalogue** (brick0), le **moissonnage de capacités** OGC/ArcGIS (brick0 + brick17), les **fetchers** parcelle / OeRB / RegBL (brick0), et les **faits** passés à brick3/brick6 via l’API et les tests. Une **large fraction** des colonnes Excel (zones détaillées GE, permis, jurisprudence tabulaire, séries OFS/loyers) est **adressable sans nouveau protocole** mais nécessite **ingestion / mapping** (EGRID, communes, temporalité).

**Nombre d’entrées inventoriées:** 139 clés `metadata_key` (voir §6 et module Python). Elles couvrent l’ensemble des familles listées ci-dessous sans dupliquer chaque couche WMS individuelle (celles-ci se déclinent via `harvest_layer_*` après GetCapabilities).

---

## 2. Taxonomie des familles de sources

| Famille métier | Feuilles / origine principale (sources_geodata) | Notes |
|----------------|--------------------------------------------------|-------|
| Cadastre / parcelles | `CADASTRE_REGISTRE_FONCIER`, `REGISTRE_FONCIER`, e-GRID / AV | WFS/WMS/ArcGIS; identifiants et géométries officielles. |
| Zoning / planification | `PLANIFICATION_ZONES`, `ZONES_REGLEMENTAIRES_GE`, `PROJETS_URBAINS`, ARE | Zones à bâtir CH + table normative GE très riche. |
| Restrictions / OEREB / RDPPF | `REGISTRE_FONCIER` (RDPPF API), services OeRB (via fetcher code) | Thèmes DP + extract JSON réduit. |
| Risques | `RISQUES_NATURELS`, `BRUIT_NUISANCES`, parties `ENVIRONNEMENT_NATURE` | Aléas, bruit SonBase, hydrologie. |
| Bâtiments / RegBL / logement | `BATIMENTS_LOGEMENT`, `PARC_IMMOBILIER_COMMUNE_GE`, `BATIMENTS_SOUSSECTEUR_GE` | RegBL fédéral + statistiques parc GE. |
| Réseaux | `RESEAUX_ENTERRES`, `RESEAUX_INFRASTRUCTURES`, `TELECOM_FIBRE` | SIKAD, Swissgrid, OFCOM — souvent portail ou accès restreint. |
| Imagerie / 3D / terrain | `IMAGERIE_TELEDETECTION`, `SWISSTOPO_3D_GE`, `GEOLOGIE_SOL`, `SOLAIRE_PV`, `GEOTECHNIQUE` | STAC, MNT, géologie, aptitude toits. |
| Corpus juridiques | `LEGISLATIONS_SUISSE`, `CORPUS_FEDERAL`, `CORPUS_CANTONAL_GE`, métadonnées `CORPUS_METADATA` | Texte structuré par article. |
| Jurisprudence | `JURIS_DECISIONS`, `JURIS_STATS`, `JURIS_MOTIFS`, `JURIS_METADATA` | ATA Genève, taxonomie et stats. |
| Administratif / permis | `PERMIS_CONSTRUIRE`, `PERMIS_ADMINISTRATIF`, `PERMIS_CONSTRUIRE_SAD_GE`, stats associées | SAD GE + agrégats zone/commune. |
| Marché / socio-éco | `TRANSACTIONS_PRIX_IMMO`, `MARCHE_LOCATIF`, `STATISTIQUES_SOCIOECO`, loyers / IMPI / vacance | STAT-TAB, indices, tables dérivées GE. |
| Catalogues | `Sources géospatiales Suisse`, `OPENDATA_PLATFORMS` | Point d’entrée CKAN, Geocat. |
| Autres | `MOBILITE_TRANSPORT`, `SMART_CITY_IOT`, `ECONOMIE_ENTREPRISES`, `ESG_DURABILITE`, `VALUATION_ESTIMATION`, `SUBVENTIONS` | Contexte marché, ESG, IoT, APIs privées. |

**ERATOS_Knowledge_Base_Complete.xlsx:** méta-corpus de recherche (papers, SIA/INTERLIS, portails, techno RDF/PostGIS, BIM, GeoSPARQL, Dublin Core). Chaque ligne est une **ressource documentaire** avec URL, domaine, format — utile pour **brick2** (priorisation ontologie) et **brick13** (formats), pas pour un extract terrain direct.

---

## 3. Jeux de données internes (repo)

| Artefact | Contenu extractible | Rôle moteur |
|----------|---------------------|-------------|
| `tests/golden_dataset.py` | `canton`, `zone`, `area_m2`, `energy_std`, `pdcom_densification`, `plq_height_m`, `roof_type`, `metric`, `expected` | Régression brick3 / compile sur IUS et H_max_m. |
| `tests/data/benchmark_corpus_ge_vd_v1.json` | `parcel_id`, `metric`, `facts`, `expected_regulatory`, `expected_items`, `metadata.source_kind` | brick15 — alignement citations et valeurs réglementaires. |
| `tests/test_phase3_e2e.py` | Mêmes faits que golden + IDs parcelles E2E | Validation bout-en-bout API `/compile`, `/report`, `/reason`. |

Aucun autre fichier sous `tests/data/` au-delà du benchmark JSON. Les métadonnées **benchmark_only** de l’inventaire recensent explicitement ces champs.

---

## 4. Schéma des champs d’inventaire (par entrée)

Chaque enregistrement dans `METADATA_INVENTORY` comporte:

| Champ | Description |
|-------|-------------|
| `metadata_key` | Clé stable snake_case. |
| `label` | Libellé humain. |
| `category` | Granularité large (alignée sur le moteur / Excel). |
| `sub_category` | Affinage. |
| `description` | Ce que représente la métadonnée pour Eratos. |
| `source_family` | Origine logique (excel_*, api_*, benchmark_*, derived_engine, …). |
| `source_examples` | Feuille Excel, endpoint, ou module code. |
| `origin_type` | `direct` \| `derived` \| `inferred` \| `benchmark_only`. |
| `likely_format` | string, json, gml, geotiff, table, … |
| `territorial_scope` | `parcel` \| `building` \| `zone` \| `canton` \| `municipality` \| `network` \| `legal`. |
| `epistemic_level` | `fact` \| `rule` \| `interpretation` \| `prediction` (hiérarchie 3A/3B/3C du projet : ce champ est une **étiquette sémantique**, pas le flag 3A/3B/3C lui-même). |
| `availability_status` | `available_now` \| `available_with_harvest` \| `available_with_integration` \| `speculative`. |
| `used_by_bricks` | Briques ou tests qui consomment ou valident. |
| `notes` | Limites, couplages, conformité interfaces. |

---

## 5. Exemple (5 lignes complètes — tous les champs)

| metadata_key | label | category | sub_category | description | source_family | source_examples | origin_type | likely_format | territorial_scope | epistemic_level | availability_status | used_by_bricks | notes |
|--------------|-------|----------|--------------|-------------|---------------|-----------------|-------------|---------------|---------------------|-----------------|---------------------|----------------|-------|
| `parcel_geometry_esri` | Géométrie parcelle (Esri JSON) | cadastre_parcelles | geometrie | Polygone identify cadastre | api_geo_admin | SwissGeoDataFetcher.fetch_parcel_geometry | direct | json | parcel | fact | available_now | brick0, brick12 | Interface stable documentée. |
| `oereb_restrictions_bundle` | Jeu de restrictions OeRB réduit | restrictions_oereb | dp_public | Thèmes DP par parcelle | api_oereb | fetch_oereb_restrictions | direct | json | parcel | rule | available_now | brick0, brick3 | JSON reduced/geometry. |
| `ge_zone_h_max_m` | Hauteur maximale (m) — zone GE | zoning | planification_cantonale | Paramètre réglementaire par zone | excel_zoning_table | ZONES_REGLEMENTAIRES_GE | direct | number | zone | rule | available_with_integration | brick1, brick2, brick3 | À lier à la zone réelle parcelle. |
| `juris_outcome` | Résultat | jurisprudence | tribunal_ge | ADMIS/REJETE/… | excel_juris | JURIS_DECISIONS | direct | string | legal | interpretation | available_with_integration | brick3, brick4, brick15 | Matière 3B / defeasible. |
| `fact_plq_height_m` | Hauteur PLQ / plan local (m) | zoning | plan_local | Dérogation communale | benchmark_golden | GD-06, e2e | benchmark_only | number | parcel | rule | available_now | brick3, tests | Injecté comme fait utilisateur. |

---

## 6. Tableau compact — inventaire complet (139 clés)

Les colonnes `description`, `source_family`, `source_examples`, `notes` sont dans le module Python (éviter table kilométrique ici).

| metadata_key | label (abrégé) | category | origin_type | availability | scope | epistemic | bricks |
|---|---|---|---|---|---|---|---|
| `svc_connector_name` | Nom connecteur source | catalogue_sources | direct | available_now | legal | fact | brick0 |
| `svc_url_portal` | URL portail | catalogue_sources | direct | available_now | legal | fact | brick0 |
| `svc_endpoint_technical` | Endpoint technique | catalogue_sources | direct | available_now | legal | fact | brick0, brick17 |
| `svc_protocol_type` | Type de service | catalogue_sources | direct | available_now | legal | fact | brick0 |
| `svc_administrative_level` | Niveau institutionnel | catalogue_sources | direct | available_now | canton | fact | brick0 |
| `svc_notes` | Notes source | catalogue_sources | direct | available_now | legal | interpretation | brick0 |
| `harvest_service_title` | Titre du service (GetCapabilities) | moissonnage_ogc | direct | available_with_harvest | legal | fact | brick0, brick17 |
| `harvest_service_description` | Description service | moissonnage_ogc | direct | available_with_harvest | legal | fact | brick0, brick17 |
| `harvest_layer_name` | Nom technique couche | moissonnage_ogc | direct | available_with_harvest | zone | fact | brick0, brick17 |
| `harvest_layer_title` | Titre humain couche | moissonnage_ogc | direct | available_with_harvest | zone | fact | brick0, brick17 |
| `harvest_layer_abstract` | Résumé couche | moissonnage_ogc | direct | available_with_harvest | parcel | fact | brick0, brick17 |
| `harvest_geometry_type` | Type de géométrie | moissonnage_ogc | direct | available_with_harvest | parcel | fact | brick0, brick17 |
| `harvest_attribute_schema` | Liste des attributs | moissonnage_ogc | direct | available_with_harvest | parcel | fact | brick0, brick10 |
| `harvest_output_formats` | Formats de sortie | moissonnage_ogc | direct | available_with_harvest | legal | fact | brick0 |
| `capability_territorial_roles` | Rôles territoriaux inférés | capability_registry | inferred | available_now | parcel | interpretation | brick17 |
| `capability_relevance_score` | Score de pertinence par intent | capability_registry | inferred | available_now | legal | interpretation | brick17 |
| `parcel_geometry_esri` | Géométrie parcelle (Esri JSON) | cadastre_parcelles | direct | available_now | parcel | fact | brick0, brick12 |
| `parcel_search_attrs` | Attributs recherche parcelle | cadastre_parcelles | direct | available_now | parcel | fact | brick0 |
| `oereb_restrictions_bundle` | Jeu de restrictions OeRB réduit | restrictions_oereb | direct | available_now | parcel | rule | brick0, brick3 |
| `regbl_building_records` | Fiches bâtiments RegBL | batiments_regbl | direct | available_now | building | fact | brick0, brick10 |
| `legislation_index_acronym` | Abréviation texte légal | corpus_juridique | direct | available_with_integration | legal | fact | brick2 |
| `legislation_full_name` | Nom complet texte légal | corpus_juridique | direct | available_with_integration | legal | fact | brick2 |
| `legislation_domain` | Domaine juridique principal | corpus_juridique | direct | available_with_integration | legal | interpretation | brick2 |
| `legislation_rs_reference` | Référence RS / ELI | corpus_juridique | direct | available_with_integration | legal | rule | brick2, brick5 |
| `legislation_official_url` | URL officielle texte | corpus_juridique | direct | available_with_integration | legal | fact | brick1, brick2 |
| `are_bauzone_geometry` | Géométrie zones à bâtir fédérales | zoning | direct | available_with_harvest | zone | fact | brick10, brick12 |
| `rdppf_topic_list` | Liste thèmes RDPPF | restrictions_rdppf | direct | available_with_integration | parcel | rule | brick0, brick3 |
| `egrid_identifier` | Identifiant EGRID | cadastre_parcelles | direct | available_now | parcel | fact | brick0 |
| `risk_flood_hazard_layer` | Couches aléa hydrique | risques | direct | available_with_harvest | parcel | fact | brick6, brick10 |
| `risk_noise_sonbase` | Cartes bruit SonBase | risques | derived | available_with_harvest | parcel | fact | brick6, brick10 |
| `network_sikad_reference` | Référence cadastre réseaux | reseaux | direct | available_with_integration | network | fact | brick10 |
| `imagery_swissimage_stac` | STAC orthophoto Swissimage | imagerie | direct | available_with_harvest | parcel | fact | brick13, brick14 |
| `terrain_swissalti3d_tile` | Tuile MNT SwissALTI3D | imagerie_3d | direct | available_with_integration | parcel | fact | brick12 |
| `building_3d_swissbuildings` | SwissBUILDINGS3D LOD2 | imagerie_3d | direct | available_with_integration | building | fact | brick12 |
| `solar_roof_suitability` | Aptitude solaire toiture | energie | direct | available_with_harvest | building | fact | brick6 |
| `geology_layer_vector` | Géologie vectorielle / raster | autres | direct | available_with_harvest | parcel | fact | brick10 |
| `mobility_gtfs` | Données transport GTFS | autres | direct | available_with_integration | municipality | fact | brick6 |
| `stats_bfs_pxweb` | Séries STAT-TAB OFS | autres | direct | available_with_integration | canton | fact | brick6, brick7 |
| `market_rent_index_ch` | Indice loyers CH | autres | direct | available_with_integration | canton | fact | brick6, brick7 |
| `market_rent_by_canton_pieces` | Loyers moyens par canton et pièces | autres | direct | available_with_integration | canton | fact | brick6 |
| `ge_vacancy_commune` | Vacance logement par commune GE | autres | direct | available_with_integration | municipality | fact | brick7 |
| `ge_immo_invest_commune_year` | Investissement immo par commune et année | autres | direct | available_with_integration | municipality | fact | brick7, brick9 |
| `ge_parc_immo_snapshot` | Parc immobilier snapshot communal | batiments_regbl | direct | available_with_integration | municipality | fact | brick7, brick10 |
| `ge_building_stock_by_subsector` | Parc bâti par sous-secteur GE | batiments_regbl | direct | available_with_integration | municipality | fact | brick4, brick10 |
| `ge_permit_stats_zone` | Statistiques permis agrégées par zone | administratif_permis | derived | available_with_integration | zone | fact | brick4, brick15 |
| `ge_permit_stats_commune` | Statistiques permis par commune GE | administratif_permis | derived | available_with_integration | municipality | fact | brick15 |
| `juris_stats_category` | Statistiques jurisprudence agrégées | jurisprudence | derived | available_with_integration | legal | fact | brick4, brick15 |
| `kb_entry_title` | Titre entrée base de connaissance | autres | direct | available_with_integration | legal | fact | brick2 |
| `kb_entry_url` | URL ressource KB | autres | direct | available_with_integration | legal | fact | brick2 |
| `kb_ontology_relevance` | Pertinence ontologique (qualitative) | autres | inferred | available_with_integration | legal | interpretation | brick2 |
| `kb_data_format` | Format de données associé | autres | direct | available_with_integration | legal | fact | brick2, brick13 |
| `fact_canton` | Canton (code) | zoning | benchmark_only | available_now | canton | fact | brick3, brick6, tests |
| `fact_zone_class` | Classe de zone urbanistique | zoning | benchmark_only | available_now | zone | fact | brick3, tests |
| `fact_parcel_area_m2` | Surface de parcelle (m²) | cadastre_parcelles | benchmark_only | available_now | parcel | fact | brick3, brick6, tests |
| `fact_energy_standard` | Standard énergétique projet | autres | benchmark_only | available_now | building | fact | brick3, tests |
| `fact_pdcom_densification` | Indicateur PdCom densification | zoning | benchmark_only | available_now | municipality | rule | brick3, tests |
| `fact_plq_height_m` | Hauteur PLQ / plan local (m) | zoning | benchmark_only | available_now | parcel | rule | brick3, tests |
| `fact_roof_type` | Type de toiture projet | autres | benchmark_only | available_now | building | fact | brick3, tests |
| `fact_vd_h_pga_communal` | Hauteur PGA communale (VD) | zoning | benchmark_only | available_now | parcel | rule | brick3, brick15 |
| `fact_vd_ius_pga_communal` | IUS PGA communal (VD) | zoning | benchmark_only | available_now | parcel | rule | brick3, brick15 |
| `benchmark_expected_metric_value` | Valeur réglementaire attendue (benchmark) | corpus_juridique | benchmark_only | available_now | parcel | rule | brick15 |
| `benchmark_expected_legal_citations` | Articles attendus (liste) | corpus_juridique | benchmark_only | available_now | legal | rule | brick15 |
| `benchmark_case_metadata` | Métadonnées cas benchmark | autres | benchmark_only | available_now | legal | fact | brick15 |
| `golden_expected_ius_or_hmax` | Valeur attendue golden dataset | autres | benchmark_only | available_now | parcel | rule | brick3, tests |
| `private_valuation_api_presence` | API valorisation privée (référence) | autres | direct | speculative | canton | prediction | brick6, brick7 |
| `esg_label_minergie_snbs` | Labels durabilité bâtiment | autres | direct | speculative | building | fact | brick7 |
| `subsidies_building_programs` | Programmes de subvention | autres | direct | speculative | building | rule | brick6 |
| `smart_city_sensors_ch` | Capteurs citoyens / smart city | autres | direct | speculative | municipality | fact | brick9 |
| `enterprise_registry_uid` | Registre entreprises IDE | autres | direct | available_with_integration | municipality | fact | brick7 |
| `geocat_metadata_record` | Fiche métadonnée Geocat | catalogue_sources | direct | available_with_harvest | legal | fact | brick0 |
| `ckan_package_descriptor` | Descripteur dataset CKAN | catalogue_sources | direct | available_with_harvest | legal | fact | brick0 |
| `stac_collection_item_metadata` | Item STAC collection | imagerie | direct | available_with_harvest | parcel | fact | brick13 |
| `hydrology_station_time_series` | Séries hydrométriques | risques | direct | available_with_integration | network | fact | brick9 |
| `air_quality_nabel` | Mesures qualité air NABEL | autres | direct | available_with_integration | municipality | fact | brick9 |
| `swissgrid_energy_stats` | Données réseau électrique | reseaux | direct | available_with_integration | network | fact | brick10 |
| `urban_project_zoning_national_roads` | Zones projet infrastructure routière | zoning | direct | available_with_harvest | zone | rule | brick10 |
| `lex_koller_reference` | Référence Lex Koller / LFAIE | corpus_juridique | direct | available_with_integration | legal | rule | brick3, brick6 |
| `corpus_metadata_provenance_block` | Bloc métadonnées corpus (clé/valeur) | corpus_juridique | direct | available_with_integration | legal | fact | brick11 |
| `transactions_pipeline_meta` | Métadonnées pipeline transactions | autres | direct | available_with_integration | municipality | fact | brick11 |
| `impi_price_index_ch` | Indice IMPI trimestriel | autres | direct | available_with_integration | canton | fact | brick7 |
| `ge_zone_code` | Code zone d'affectation (GE) | zoning | direct | available_with_integration | zone | fact | brick1, brick2, brick3 |
| `ge_zone_name` | Nom de zone (GE) | zoning | direct | available_with_integration | zone | fact | brick1, brick2, brick3 |
| `ge_zone_description` | Description qualitative zone (GE) | zoning | direct | available_with_integration | zone | interpretation | brick1, brick2, brick3 |
| `ge_zone_cus_standard` | CUS standard (GE) | zoning | direct | available_with_integration | zone | rule | brick1, brick2, brick3 |
| `ge_zone_cus_thpe` | CUS THPE (GE) | zoning | direct | available_with_integration | zone | rule | brick1, brick2, brick3 |
| `ge_zone_cus_note` | Note CUS (GE) | zoning | direct | available_with_integration | zone | interpretation | brick1, brick2, brick3 |
| `ge_zone_h_max_m` | Hauteur maximale (m) — zone GE | zoning | direct | available_with_integration | zone | rule | brick1, brick2, brick3 |
| `ge_zone_h_note` | Note hauteur (GE) | zoning | direct | available_with_integration | zone | interpretation | brick1, brick2, brick3 |
| `ge_zone_levels_max` | Niveaux max (GE) | zoning | direct | available_with_integration | zone | rule | brick1, brick2, brick3 |
| `ge_zone_levels_note` | Note niveaux (GE) | zoning | direct | available_with_integration | zone | interpretation | brick1, brick2, brick3 |
| `ge_zone_setback_front_m` | Recul avant (m) GE | zoning | direct | available_with_integration | zone | rule | brick1, brick2, brick3 |
| `ge_zone_setback_rear_m` | Recul arrière (m) GE | zoning | direct | available_with_integration | zone | rule | brick1, brick2, brick3 |
| `ge_zone_setback_side_m` | Recul latéral (m) GE | zoning | direct | available_with_integration | zone | rule | brick1, brick2, brick3 |
| `ge_zone_parcel_surface_min` | Surface minimale de parcelle (GE) | zoning | direct | available_with_integration | zone | rule | brick1, brick2, brick3 |
| `ge_zone_ipt` | Indice pleine terre (GE) | zoning | direct | available_with_integration | zone | rule | brick1, brick2, brick3 |
| `ge_zone_density_note` | Densité / gabarit (texte) GE | zoning | direct | available_with_integration | zone | interpretation | brick1, brick2, brick3 |
| `ge_zone_land_use` | Affectations / usages (GE) | zoning | direct | available_with_integration | zone | rule | brick1, brick2, brick3 |
| `ge_zone_regime` | Régime urbanistique (GE) | zoning | direct | available_with_integration | zone | rule | brick1, brick2, brick3 |
| `ge_zone_buildable` | Constructible (oui/non) GE | zoning | direct | available_with_integration | zone | rule | brick1, brick2, brick3 |
| `ge_zone_source_provenance` | Sources provenance (GE) | zoning | direct | available_with_integration | zone | fact | brick1, brick2, brick3 |
| `ge_zone_article_refs` | Articles de loi / RSG (GE) | zoning | direct | available_with_integration | zone | rule | brick1, brick2, brick3 |
| `corpus_law_acronym` | Sigle loi (corpus) | corpus_juridique | direct | available_with_integration | legal | rule | brick1, brick2, brick3, brick5 |
| `corpus_law_reference` | Référence officielle | corpus_juridique | direct | available_with_integration | legal | rule | brick1, brick2, brick3, brick5 |
| `corpus_law_title` | Titre de loi | corpus_juridique | direct | available_with_integration | legal | rule | brick1, brick2, brick3, brick5 |
| `corpus_article_number` | Numéro d'article | corpus_juridique | direct | available_with_integration | legal | rule | brick1, brick2, brick3, brick5 |
| `corpus_article_title` | Titre d'article | corpus_juridique | direct | available_with_integration | legal | rule | brick1, brick2, brick3, brick5 |
| `corpus_article_excerpt` | Extrait de texte | corpus_juridique | direct | available_with_integration | legal | rule | brick1, brick2, brick3, brick5 |
| `corpus_article_citation` | Citation normalisée | corpus_juridique | direct | available_with_integration | legal | rule | brick1, brick2, brick3, brick5 |
| `corpus_effective_date` | Date d'entrée en vigueur | corpus_juridique | direct | available_with_integration | legal | rule | brick1, brick2, brick3, brick5 |
| `permis_id` | Identifiant dossier permis | administratif_permis | direct | available_with_integration | parcel | fact | brick9, brick11, brick15 |
| `permis_type` | Type de demande | administratif_permis | direct | available_with_integration | parcel | fact | brick9, brick11, brick15 |
| `permis_number` | Numéro de permis | administratif_permis | direct | available_with_integration | parcel | fact | brick9, brick11, brick15 |
| `permis_complement` | Complément numéro | administratif_permis | direct | available_with_integration | parcel | fact | brick9, brick11, brick15 |
| `permis_commune` | Commune (permis) | administratif_permis | direct | available_with_integration | parcel | fact | brick9, brick11, brick15 |
| `permis_address` | Adresse chantier | administratif_permis | direct | available_with_integration | parcel | fact | brick9, brick11, brick15 |
| `permis_parcel_ref` | Référence parcelle(s) | administratif_permis | direct | available_with_integration | parcel | fact | brick9, brick11, brick15 |
| `permis_zone_codes` | Zones réglementaires liées | administratif_permis | direct | available_with_integration | parcel | fact | brick9, brick11, brick15 |
| `permis_workflow_status` | Statut workflow | administratif_permis | direct | available_with_integration | parcel | fact | brick9, brick11, brick15 |
| `permis_da_status` | Statut DA | administratif_permis | direct | available_with_integration | parcel | fact | brick9, brick11, brick15 |
| `permis_deposit_date` | Date dépôt | administratif_permis | direct | available_with_integration | parcel | fact | brick9, brick11, brick15 |
| `permis_status_date` | Date statut | administratif_permis | direct | available_with_integration | parcel | fact | brick9, brick11, brick15 |
| `permis_decision` | Décision | administratif_permis | direct | available_with_integration | parcel | fact | brick9, brick11, brick15 |
| `permis_duration_days` | Durée instruction (j) | administratif_permis | direct | available_with_integration | parcel | fact | brick9, brick11, brick15 |
| `permis_sbp_projected` | SBP projetée | administratif_permis | direct | available_with_integration | parcel | fact | brick9, brick11, brick15 |
| `permis_description` | Description projet | administratif_permis | direct | available_with_integration | parcel | fact | brick9, brick11, brick15 |
| `juris_ata_ref` | Référence ATA | jurisprudence | direct | available_with_integration | legal | interpretation | brick3, brick4, brick15 |
| `juris_decision_date` | Date décision | jurisprudence | direct | available_with_integration | legal | interpretation | brick3, brick4, brick15 |
| `juris_decision_date_iso` | Date ISO | jurisprudence | direct | available_with_integration | legal | interpretation | brick3, brick4, brick15 |
| `juris_tapi_ref` | Référence TAPI | jurisprudence | direct | available_with_integration | legal | interpretation | brick3, brick4, brick15 |
| `juris_outcome` | Résultat | jurisprudence | direct | available_with_integration | legal | interpretation | brick3, brick4, brick15 |
| `juris_dispute_type` | Type de litige | jurisprudence | direct | available_with_integration | legal | interpretation | brick3, brick4, brick15 |
| `juris_norms_cited` | Normes invoquées | jurisprudence | direct | available_with_integration | legal | interpretation | brick3, brick4, brick15 |
| `juris_parcel_ref` | Parcelle (texte) | jurisprudence | direct | available_with_integration | legal | interpretation | brick3, brick4, brick15 |
| `juris_egrid` | EGRID | jurisprudence | direct | available_with_integration | legal | interpretation | brick3, brick4, brick15 |
| `juris_commune` | Commune | jurisprudence | direct | available_with_integration | legal | interpretation | brick3, brick4, brick15 |
| `juris_zone` | Zone | jurisprudence | direct | available_with_integration | legal | interpretation | brick3, brick4, brick15 |
| `juris_descriptors` | Descripteurs thématiques | jurisprudence | direct | available_with_integration | legal | interpretation | brick3, brick4, brick15 |
| `juris_summary` | Résumé | jurisprudence | direct | available_with_integration | legal | interpretation | brick3, brick4, brick15 |
| `juris_url` | URL décision | jurisprudence | direct | available_with_integration | legal | interpretation | brick3, brick4, brick15 |

---

## 7. Métadonnées déjà exploitées par Eratos (état actuel)

- **Catalogue Excel → connecteurs:** champs `svc_*` via `SwissSourceCatalog` (brick0).
- **Moissonnage services:** `harvest_*` via `SourceMetadataHarvester` (brick0) alimentant `CapabilityRegistry` / `QueryCapabilityPlanner` (brick17).
- **Données parcelle live:** `parcel_geometry_esri`, `parcel_search_attrs`, `oereb_restrictions_bundle`, `regbl_building_records`, `egrid_identifier` via `SwissGeoDataFetcher` (brick0).
- **Raisonnement / compilation:** faits `fact_*` issus des tests et API (brick3, brick6) — pas inférés automatiquement depuis les WFS dans le flux standard.
- **Benchmark:** `benchmark_*` et fichier JSON (brick15).

---

## 8. Métadonnées présentes dans les sources Excel mais non encore matérialisées dans le moteur

- **Table `ZONES_REGLEMENTAIRES_GE`:** l’ensemble des `ge_zone_*` (21 colonnes) — extraction déjà tabulaire; manque le **lien géométrique parcelle → zone** et la **synchronisation** avec les règles codées brick3.
- **`CORPUS_FEDERAL` / `CORPUS_CANTONAL_GE`:** tous les `corpus_*` — prêts pour NLP (brick1) et ontologie (brick2); pas encore ingestés comme graphe de règles exécutables hors moteur actuel.
- **`PERMIS_CONSTRUIRE_SAD_GE` + stats:** `permis_*`, `ge_permit_stats_*` — nécessitent **résolution d’identité** (parcelle SITG vs EGRID) et politique de **fraîcheur**.
- **`JURIS_DECISIONS` + stats / motifs:** `juris_*` — riches pour **3B** et apprentissage brick4; extraction d’entités parcelle encore partielle dans les lignes observées.
- **Marché / loyers / IMPI / vacance:** séries tabulaires — utiles brick6/brick7; **pas** de rattachement parcelle direct.
- **Tuiles `SWISSTOPO_3D_GE`:** métadonnées de **couverture** (bbox, résolution, date) pour **brick12/brick13** — pas encore indexées dans le store territorial.
- **Knowledge Base xlsx:** métadonnées bibliographiques — gouvernance ontologie, pas runtime terrain.

---

## 9. Métadonnées issues uniquement des golden / benchmark / e2e

- `fact_*` (sauf extension future), `golden_expected_ius_or_hmax`, `benchmark_expected_*`, `benchmark_case_metadata`.
- Ces clés sont **benchmark_only** : elles définissent le **contrat de test** du moteur, pas une chaîne d’acquisition terrain tant qu’elles ne sont pas produites par brick0/brick10.

---

## 10. Top 50 métadonnées prioritaires pour ancrer le moteur dans le réel

Ordre = impact sur **vérité terrain 3A** + **couverture cantonale** + **déblocage produit**.

1. `egrid_identifier`  
2. `parcel_geometry_esri`  
3. `oereb_restrictions_bundle`  
4. `regbl_building_records`  
5. `are_bauzone_geometry` (+ intersection parcelle)  
6. `ge_zone_code` / `ge_zone_name` (résolution zone réelle)  
7. `ge_zone_h_max_m`  
8. `ge_zone_cus_standard` / `ge_zone_cus_thpe`  
9. `ge_zone_setback_front_m` / `ge_zone_setback_rear_m` / `ge_zone_setback_side_m`  
10. `ge_zone_land_use`  
11. `ge_zone_article_refs`  
12. `rdppf_topic_list` (+ thèmes actifs par parcelle)  
13. `harvest_layer_name` / `harvest_attribute_schema` (toutes couches cadastre/zonage)  
14. `capability_territorial_roles`  
15. `capability_relevance_score`  
16. `risk_flood_hazard_layer`  
17. `risk_noise_sonbase`  
18. `terrain_swissalti3d_tile`  
19. `building_3d_swissbuildings`  
20. `solar_roof_suitability`  
21. `imagery_swissimage_stac`  
22. `corpus_article_citation`  
23. `corpus_article_excerpt`  
24. `corpus_effective_date`  
25. `legislation_rs_reference`  
26. `lex_koller_reference`  
27. `juris_outcome`  
28. `juris_norms_cited`  
29. `juris_descriptors`  
30. `juris_summary`  
31. `juris_egrid` (remplissage / extraction)  
32. `permis_zone_codes`  
33. `permis_parcel_ref`  
34. `permis_workflow_status`  
35. `permis_decision`  
36. `permis_duration_days`  
37. `ge_permit_stats_zone`  
38. `ge_parc_immo_snapshot`  
39. `ge_building_stock_by_subsector`  
40. `ge_immo_invest_commune_year`  
41. `market_rent_by_canton_pieces`  
42. `ge_vacancy_commune`  
43. `impi_price_index_ch`  
44. `stac_collection_item_metadata`  
45. `geocat_metadata_record` (découverte)  
46. `ckan_package_descriptor`  
47. `network_sikad_reference` (au moins présence contrainte)  
48. `urban_project_zoning_national_roads`  
49. `fact_zone_class` — **passage de benchmark_only à derived** via WFS plan d’affectation  
50. `fact_parcel_area_m2` — **passage de benchmark_only à direct** via couche cadastrale attributaire  

---

## 11. Gaps critiques

| Gap | Impact |
|-----|--------|
| Pas d’ingestion systématique **WFS zonage cantonal** → faits `zone` / `area` encore **manuel ou test** | Moteur 3A décorrélé du plan d’affectation réel hors scénarios guidés. |
| **Corpus Excel** non relié au **graphe d’exécution** brick3 | Risque de divergence texte vs règles codées. |
| **Permis SAD** sans clé EGRID stable | Impossible alertes brick9 / lineage brick11 fines sans résolution adresse/parcelle. |
| **Jurisprudence** : EGRID / parcelle souvent vides | Faible ancrage spatial des règles 3B. |
| **Réseaux enterrés** : accès souvent **non public** | Métadonnère « présence de source » sans géométrie exploitable. |
| **APIs privées** (valorisation) listées mais **speculative** | Pas de métadonnée prix au niveau parcelle sans contrat. |
| **Autres cantons** : table `ZONES_REGLEMENTAIRES_GE` est **GE-only** dans le classeur | Extension VD/VS/ZH exige nouvelles tables ou parsers PLU. |

---

## 12. Synthèse des statuts (module Python)

Comptage automatique (`inventory_counts_by_category()` au 2026-04-02) :

- **Total:** 139 entrées.
- **Disponibilité:** `available_now` 26 · `available_with_harvest` 18 · `available_with_integration` 91 · `speculative` 4.

---

## 13. Maintenance

- Après mise à jour des classeurs Excel ou extension cantonale : dupliquer une ligne dans `metadata_inventory.py` ou régénérer via procédure interne, puis `python3 -m pytest tests/test_metadata_inventory.py`.
- Ne pas modifier les briques métier dans ce cadre : cet inventaire est **recherche / traçabilité** pour la roadmap du moteur ontologique.

---

*Codex terminé — diff prêt pour review Claude*
