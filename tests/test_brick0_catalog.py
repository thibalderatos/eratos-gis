from __future__ import annotations

from pathlib import Path
import zipfile

from eratos.brick0.catalog import SwissSourceCatalog


def _build_minimal_xlsx(path: Path) -> None:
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
      <c r="F1" t="inlineStr"><is><t>Notes</t></is></c>
    </row>
    <row r="2">
      <c r="A2" t="inlineStr"><is><t>geo.admin.ch — Parcelles AV ArcGIS REST</t></is></c>
      <c r="B2" t="inlineStr"><is><t>https://api3.geo.admin.ch</t></is></c>
      <c r="C2" t="inlineStr"><is><t>https://api3.geo.admin.ch/rest/services/ech/MapServer/ch.swisstopo.amtliches-strassenverzeichnis</t></is></c>
      <c r="D2" t="inlineStr"><is><t>ArcGIS REST</t></is></c>
      <c r="E2" t="inlineStr"><is><t>Fédéral CH</t></is></c>
      <c r="F2" t="inlineStr"><is><t>Cadastre officiel swisstopo</t></is></c>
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
      <c r="E1" t="inlineStr"><is><t>Résumé</t></is></c>
    </row>
    <row r="2">
      <c r="A2" t="inlineStr"><is><t>ATA/194/2026</t></is></c>
      <c r="B2" t="inlineStr"><is><t>2026-02-17</t></is></c>
      <c r="C2" t="inlineStr"><is><t>LCI</t></is></c>
      <c r="D2" t="inlineStr"><is><t>https://justice.ge.ch/apps/decis/fr/ata/show/3463542</t></is></c>
      <c r="E2" t="inlineStr"><is><t>Décision sur permis de construire</t></is></c>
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


def test_source_catalog_reads_sheets_and_records(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)

    catalog = SwissSourceCatalog.from_xlsx(str(workbook))

    assert catalog.total_sheets == 2
    assert catalog.total_records == 2
    assert catalog.sheets[0].name == "CADASTRE_REGISTRE_FONCIER"


def test_source_catalog_prioritizes_compiler_ready_sources(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)

    catalog = SwissSourceCatalog.from_xlsx(str(workbook))
    ready = catalog.compiler_ready_sources()

    assert len(ready) == 2
    assert ready[0].priority >= 80
    assert ready[0].compiler_role in {"parcel", "jurisprudence"}


def test_source_catalog_groups_records_by_role(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)

    catalog = SwissSourceCatalog.from_xlsx(str(workbook))
    grouped = catalog.records_by_role()

    assert "parcel" in grouped
    assert "jurisprudence" in grouped


def test_source_catalog_to_dict_contains_summary(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)

    payload = SwissSourceCatalog.from_xlsx(str(workbook)).to_dict()

    assert payload["total_sheets"] == 2
    assert payload["total_records"] == 2
    assert payload["compiler_ready_count"] == 2
    assert payload["map_connectors_count"] >= 1
    assert payload["legal_connectors_count"] >= 1


def test_source_catalog_builds_map_connectors(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)

    connectors = SwissSourceCatalog.from_xlsx(str(workbook)).map_connectors()

    assert len(connectors) == 1
    assert connectors[0].connector_kind == "arcgis"


def test_source_catalog_builds_legal_connectors(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)

    connectors = SwissSourceCatalog.from_xlsx(str(workbook)).legal_connectors()

    assert len(connectors) == 1
    assert connectors[0].connector_kind == "legal_corpus"


def test_source_catalog_quality_report(tmp_path: Path):
    workbook = tmp_path / "catalog.xlsx"
    _build_minimal_xlsx(workbook)

    report = SwissSourceCatalog.from_xlsx(str(workbook)).quality_report()

    assert report["connectors_total"] >= 2
    assert report["connectors_valid"] >= 2
    assert report["connectors_invalid"] == 0
    assert "by_kind" in report["distribution"]
