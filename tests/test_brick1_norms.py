import json

from eratos.brick1.norms import NormExtractionEngine


def test_extract_definition_candidate():
    text = "Art. 2 Le terme Bâtiment désigne toute construction durable fixée au sol."
    report = NormExtractionEngine().extract(text)

    assert len(report["definitions"]) == 1
    candidate = report["definitions"][0]
    assert candidate["norm_type"] == "definition"
    assert candidate["term"] == "Art. 2 le terme bâtiment"


def test_extract_basic_deontic_norm_candidate():
    text = "Art. 10 Le requérant doit déposer son dossier avant le 1er juin."
    report = NormExtractionEngine().extract(text)

    assert len(report["norms"]) == 1
    candidate = report["norms"][0]
    assert candidate["norm_type"] == "deontic"
    assert candidate["article_reference"] == "Art.10"


def test_extract_simple_meta_norm_candidate():
    text = "Art. 15 Sauf disposition contraire de l'Art. 3, la règle s'applique."
    report = NormExtractionEngine().extract(text)

    assert len(report["meta_norms"]) == 1
    meta = report["meta_norms"][0]
    assert meta["norm_type"] == "meta_norm"
    assert meta["meta_kind"] == "exception_handling"
    assert meta["target_reference"] == "Art.3"


def test_norm_to_dict_json_stability():
    text = "Art. 10 Le requérant doit déposer son dossier."
    report = NormExtractionEngine().extract(text)
    payload = report["norms"][0]
    j1 = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    j2 = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    assert j1 == j2


def test_exception_and_bonus_capture():
    text = (
        "Art. 20 Le propriétaire peut construire si la parcelle est équipée, "
        "sauf en zone protégée, avec bonus de 10%."
    )
    report = NormExtractionEngine().extract(text)
    assert len(report["norms"]) == 1
    norm = report["norms"][0]
    assert norm["condition"] == "la parcelle est équipée, sauf en zone protégée, avec bonus de 10%"
    assert norm["exception"] == "en zone protégée, avec bonus de 10%"
    assert norm["bonus"] == "10%"
