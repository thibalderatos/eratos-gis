import json

from eratos.brick1.normalization import LegalTextNormalizer


def test_deterministic_legal_text_normalization():
    raw = (
        "  Art. 5   al. 1  :   Le requérant  doit  déposer un dossier ;\n"
        "Art. 6:La demande est instruite.\n\n\n"
        "  "
    )
    normalizer = LegalTextNormalizer()
    normalized = normalizer.normalize(raw)

    assert normalized.normalized_text == (
        "Art. 5 al. 1: Le requérant doit déposer un dossier;\n"
        "Art. 6: La demande est instruite."
    )
    assert normalized.paragraphs == (
        "Art. 5 al. 1: Le requérant doit déposer un dossier;\nArt. 6: La demande est instruite.",
    )
    assert normalized.article_references == ("Art.5 al.1", "Art.6")


def test_article_references_are_recovered():
    raw = (
        "Conformément à l'art. 12 al. 2, la procédure s'applique.\n"
        "Voir aussi Article 13."
    )
    normalized = LegalTextNormalizer().normalize(raw)
    assert normalized.article_references == ("Art.12 al.2", "Art.13")


def test_normalized_to_dict_is_stable_json():
    raw = "Art. 1: Le présent règlement s'applique."
    normalized = LegalTextNormalizer().normalize(raw)
    data = normalized.to_dict()
    j1 = json.dumps(data, sort_keys=True, ensure_ascii=False)
    j2 = json.dumps(data, sort_keys=True, ensure_ascii=False)
    assert j1 == j2
