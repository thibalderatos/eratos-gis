from pathlib import Path

from eratos.brick0 import SwissSourceCatalog
from eratos.brick2.ontology import EratosOntologyEngine, SourceOntologyBuilder


def _build_source_ontology_xlsx(path: Path) -> None:
    import zipfile

    workbook_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="CADASTRE_REGISTRE_FONCIER" sheetId="1" r:id="rId1"/>
    <sheet name="JURIS_DECISIONS" sheetId="2" r:id="rId2"/>
  </sheets>
</workbook>"""
    rels_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>
</Relationships>"""
    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>"""
    root_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""
    sheet1 = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData>
    <row r="1">
      <c r="A1" t="inlineStr"><is><t>Nom du service</t></is></c>
      <c r="B1" t="inlineStr"><is><t>URL principale</t></is></c>
      <c r="C1" t="inlineStr"><is><t>Endpoint / API direct</t></is></c>
      <c r="D1" t="inlineStr"><is><t>Type</t></is></c>
      <c r="E1" t="inlineStr"><is><t>Niveau</t></is></c>
    </row>
    <row r="2">
      <c r="A2" t="inlineStr"><is><t>GE — Cadastre REST</t></is></c>
      <c r="B2" t="inlineStr"><is><t>https://ge.example/cadastre</t></is></c>
      <c r="C2" t="inlineStr"><is><t>https://ge.example/cadastre/MapServer</t></is></c>
      <c r="D2" t="inlineStr"><is><t>ArcGIS REST</t></is></c>
      <c r="E2" t="inlineStr"><is><t>Cantonal GE</t></is></c>
    </row>
    <row r="3">
      <c r="A3" t="inlineStr"><is><t>VD — Cadastre REST</t></is></c>
      <c r="B3" t="inlineStr"><is><t>https://vd.example/cadastre</t></is></c>
      <c r="C3" t="inlineStr"><is><t>https://vd.example/cadastre/MapServer</t></is></c>
      <c r="D3" t="inlineStr"><is><t>ArcGIS REST</t></is></c>
      <c r="E3" t="inlineStr"><is><t>Cantonal VD</t></is></c>
    </row>
  </sheetData>
</worksheet>"""
    sheet2 = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData>
    <row r="1">
      <c r="A1" t="inlineStr"><is><t>Référence ATA</t></is></c>
      <c r="B1" t="inlineStr"><is><t>Date ISO</t></is></c>
      <c r="C1" t="inlineStr"><is><t>Normes</t></is></c>
      <c r="D1" t="inlineStr"><is><t>URL</t></is></c>
    </row>
    <row r="2">
      <c r="A2" t="inlineStr"><is><t>ATA/194/2026</t></is></c>
      <c r="B2" t="inlineStr"><is><t>2026-02-17</t></is></c>
      <c r="C2" t="inlineStr"><is><t>LCI</t></is></c>
      <c r="D2" t="inlineStr"><is><t>https://justice.ge.ch/apps/decis/fr/ata/show/3463542</t></is></c>
    </row>
  </sheetData>
</worksheet>"""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", root_rels)
        archive.writestr("xl/workbook.xml", workbook_xml)
        archive.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        archive.writestr("xl/worksheets/sheet1.xml", sheet1)
        archive.writestr("xl/worksheets/sheet2.xml", sheet2)


def test_source_ontology_builder_creates_concepts(tmp_path: Path):
    workbook = tmp_path / "sources.xlsx"
    _build_source_ontology_xlsx(workbook)
    catalog = SwissSourceCatalog.from_xlsx(str(workbook))

    graph = SourceOntologyBuilder().build_from_catalog(catalog, limit=10)

    assert len(graph._concepts) >= 3
    assert any(concept.canton == "GE" for concept in graph._concepts.values())
    assert any(concept.canton == "VD" for concept in graph._concepts.values())


def test_source_ontology_engine_reports_source_concepts(tmp_path: Path):
    workbook = tmp_path / "sources.xlsx"
    _build_source_ontology_xlsx(workbook)

    report = EratosOntologyEngine().learn_from_sources(str(workbook), limit=10)

    assert report["source_concepts_added"] >= 3
    assert report["concepts_count_total"] >= report["source_concepts_added"]


def test_source_ontology_engine_induces_ge_vd_service_equivalence(tmp_path: Path):
    workbook = tmp_path / "sources.xlsx"
    _build_source_ontology_xlsx(workbook)

    report = EratosOntologyEngine().learn_from_sources(str(workbook), limit=10)
    proposals = report["source_proposals_top"]

    assert any(
        {"GE_ARCGIS_GE_CADASTRE_REST", "VD_ARCGIS_VD_CADASTRE_REST"} == {item["concept_a"], item["concept_b"]}
        for item in proposals
    )
