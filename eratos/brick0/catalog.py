from __future__ import annotations

from dataclasses import dataclass, field
import re
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET
import zipfile
from urllib.parse import urlparse


MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
NS = {"a": MAIN_NS, "pr": PKG_REL_NS}


@dataclass
class SourceRecord:
    sheet_name: str
    row_index: int
    raw: dict[str, str]
    name: str = ""
    url: str = ""
    endpoint: str = ""
    source_type: str = ""
    level: str = ""
    notes: str = ""
    tags: list[str] = field(default_factory=list)
    compiler_role: str = "support"
    priority: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "sheet_name": self.sheet_name,
            "row_index": self.row_index,
            "name": self.name,
            "url": self.url,
            "endpoint": self.endpoint,
            "source_type": self.source_type,
            "level": self.level,
            "notes": self.notes,
            "tags": self.tags,
            "compiler_role": self.compiler_role,
            "priority": self.priority,
            "raw": self.raw,
        }


@dataclass
class SourceConnector:
    name: str
    sheet_name: str
    endpoint: str
    source_type: str
    level: str
    compiler_role: str
    connector_kind: str
    tags: list[str] = field(default_factory=list)
    notes: str = ""
    priority: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "sheet_name": self.sheet_name,
            "endpoint": self.endpoint,
            "source_type": self.source_type,
            "level": self.level,
            "compiler_role": self.compiler_role,
            "connector_kind": self.connector_kind,
            "tags": self.tags,
            "notes": self.notes,
            "priority": self.priority,
        }


@dataclass
class SheetCatalog:
    name: str
    headers: list[str]
    records: list[SourceRecord]

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "headers": self.headers,
            "records_count": len(self.records),
            "records": [record.to_dict() for record in self.records],
        }


class SwissSourceCatalog:
    """
    Catalogue de sources swiss geodata/law ingesté depuis un classeur XLSX.

    Important:
    Le fichier Excel est un registre de sources et de tables dérivées, pas un dump
    brut du cadastre suisse. Cette brique le transforme en catalogue exploitable
    par Eratos pour prioriser les connecteurs d'ingestion réels.
    """

    HIGH_PRIORITY_SHEETS = {
        "CADASTRE_REGISTRE_FONCIER": "parcel",
        "BATIMENTS_LOGEMENT": "building",
        "PLANIFICATION_ZONES": "zoning",
        "ZONES_REGLEMENTAIRES_GE": "zoning",
        "REGISTRE_FONCIER": "parcel",
        "PERMIS_CONSTRUIRE": "permits",
        "PERMIS_ADMINISTRATIF": "permits",
        "CORPUS_FEDERAL": "legal_text",
        "CORPUS_CANTONAL_GE": "legal_text",
        "JURIS_DECISIONS": "jurisprudence",
        "RISQUES_NATURELS": "risk",
        "BRUIT_NUISANCES": "risk",
        "RESEAUX_ENTERRES": "network",
        "SWISSTOPO_3D_GE": "geometry_3d",
    }

    KEYWORD_TAGS = {
        "cadastre": ["cadastre", "parcel"],
        "parcelle": ["cadastre", "parcel"],
        "egrid": ["parcel", "identifier"],
        "zone": ["zoning"],
        "plq": ["planning", "plq"],
        "ppa": ["planning", "ppa"],
        "juris": ["jurisprudence"],
        "ata": ["jurisprudence"],
        "permis": ["permits"],
        "bâtiment": ["building"],
        "building": ["building"],
        "regbl": ["building", "register"],
        "rdppf": ["restriction", "risk"],
        "forêt": ["environment", "risk"],
        "forest": ["environment", "risk"],
        "bruit": ["risk", "noise"],
        "flood": ["risk"],
        "inond": ["risk"],
        "wfs": ["vector_service"],
        "wms": ["raster_service"],
        "rest": ["api"],
        "stac": ["imagery", "api"],
        "3d": ["geometry_3d"],
        "arcgis": ["arcgis", "api"],
        "fedlex": ["legal", "federal_law"],
        "justice.ge.ch": ["legal", "jurisprudence"],
        "corpus": ["legal"],
        "lci": ["legal", "cantonal_law"],
        "latc": ["legal", "cantonal_law"],
    }

    def __init__(self, workbook_path: str, sheets: list[SheetCatalog]):
        self.workbook_path = str(workbook_path)
        self.sheets = sheets

    @classmethod
    def from_xlsx(cls, workbook_path: str) -> "SwissSourceCatalog":
        path = Path(workbook_path)
        sheets = cls._read_xlsx(path)
        return cls(str(path), sheets)

    @property
    def total_sheets(self) -> int:
        return len(self.sheets)

    @property
    def total_records(self) -> int:
        return sum(len(sheet.records) for sheet in self.sheets)

    def compiler_ready_sources(self) -> list[SourceRecord]:
        records = [
            record
            for sheet in self.sheets
            for record in sheet.records
            if record.priority >= 60
        ]
        return sorted(records, key=lambda r: (-r.priority, r.sheet_name, r.name))

    def records_by_role(self) -> dict[str, list[SourceRecord]]:
        grouped: dict[str, list[SourceRecord]] = {}
        for record in self.compiler_ready_sources():
            grouped.setdefault(record.compiler_role, []).append(record)
        return grouped

    def map_connectors(self) -> list[SourceConnector]:
        return self._build_connectors(
            lambda record: (
                record.source_type.lower() in {"wms", "wmts", "wfs", "arcgis rest", "stac / rest", "cesium 3d tiles"}
                or any(tag in record.tags for tag in ("raster_service", "vector_service", "arcgis", "geometry_3d", "imagery"))
            )
        )

    def legal_connectors(self) -> list[SourceConnector]:
        legal_sheet_prefixes = ("LEGISLATIONS", "CORPUS", "JURIS")
        return self._build_connectors(
            lambda record: (
                record.sheet_name.startswith(legal_sheet_prefixes)
                or record.compiler_role in {"legal_text", "jurisprudence"}
                or any(
                    needle in " ".join(
                        [
                            record.name.lower(),
                            record.url.lower(),
                            record.endpoint.lower(),
                            record.notes.lower(),
                        ]
                    )
                    for needle in ("fedlex", "justice.ge.ch", "justice", "lci", "latc", "loi", "ordonnance", "juris", "corpus")
                )
            )
        )

    def all_connectors(self) -> list[SourceConnector]:
        connectors = self.map_connectors() + self.legal_connectors()
        unique: dict[tuple[str, str], SourceConnector] = {}
        for connector in connectors:
            key = (connector.name, connector.endpoint)
            existing = unique.get(key)
            if existing is None or connector.priority > existing.priority:
                unique[key] = connector
        return sorted(unique.values(), key=lambda c: (-c.priority, c.sheet_name, c.name))

    def to_dict(self) -> dict[str, Any]:
        compiler_sources = self.compiler_ready_sources()
        return {
            "workbook_path": self.workbook_path,
            "total_sheets": self.total_sheets,
            "total_records": self.total_records,
            "compiler_ready_count": len(compiler_sources),
            "map_connectors_count": len(self.map_connectors()),
            "legal_connectors_count": len(self.legal_connectors()),
            "compiler_ready_roles": {
                role: [record.to_dict() for record in records]
                for role, records in self.records_by_role().items()
            },
            "sheets": [sheet.to_dict() for sheet in self.sheets],
        }

    def quality_report(self) -> dict[str, Any]:
        connectors = self.all_connectors()
        issues: list[dict[str, Any]] = []
        by_kind: dict[str, int] = {}
        by_role: dict[str, int] = {}
        valid_count = 0

        for connector in connectors:
            by_kind[connector.connector_kind] = by_kind.get(connector.connector_kind, 0) + 1
            by_role[connector.compiler_role] = by_role.get(connector.compiler_role, 0) + 1

            connector_issues = self._validate_connector(connector)
            if connector_issues:
                issues.append(
                    {
                        "name": connector.name,
                        "sheet_name": connector.sheet_name,
                        "endpoint": connector.endpoint,
                        "connector_kind": connector.connector_kind,
                        "compiler_role": connector.compiler_role,
                        "issues": connector_issues,
                    }
                )
            else:
                valid_count += 1

        return {
            "workbook_path": self.workbook_path,
            "connectors_total": len(connectors),
            "connectors_valid": valid_count,
            "connectors_invalid": len(issues),
            "issues": issues,
            "distribution": {
                "by_kind": dict(sorted(by_kind.items())),
                "by_role": dict(sorted(by_role.items())),
            },
        }

    @classmethod
    def _read_xlsx(cls, path: Path) -> list[SheetCatalog]:
        with zipfile.ZipFile(path) as archive:
            shared_strings = cls._read_shared_strings(archive)
            workbook = ET.fromstring(archive.read("xl/workbook.xml"))
            rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
            rel_map = {
                rel.attrib["Id"]: rel.attrib["Target"]
                for rel in rels.findall("pr:Relationship", NS)
            }

            sheet_catalogs: list[SheetCatalog] = []
            for sheet in workbook.find("a:sheets", NS):
                name = sheet.attrib["name"]
                rel_id = sheet.attrib[f"{{{REL_NS}}}id"]
                target = rel_map[rel_id]
                xml_path = target if target.startswith("xl/") else f"xl/{target}"
                sheet_catalogs.append(
                    cls._read_sheet(
                        name=name,
                        xml_bytes=archive.read(xml_path),
                        shared_strings=shared_strings,
                    )
                )
            return sheet_catalogs

    @staticmethod
    def _read_shared_strings(archive: zipfile.ZipFile) -> list[str]:
        if "xl/sharedStrings.xml" not in archive.namelist():
            return []
        root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
        shared_strings: list[str] = []
        for item in root.findall("a:si", NS):
            text = "".join(node.text or "" for node in item.iterfind(".//a:t", NS))
            shared_strings.append(text)
        return shared_strings

    @classmethod
    def _read_sheet(
        cls,
        name: str,
        xml_bytes: bytes,
        shared_strings: list[str],
    ) -> SheetCatalog:
        root = ET.fromstring(xml_bytes)
        rows = root.findall(".//a:sheetData/a:row", NS)
        if not rows:
            return SheetCatalog(name=name, headers=[], records=[])

        parsed_rows: list[dict[str, str]] = []
        for row in rows:
            values: dict[str, str] = {}
            for cell in row.findall("a:c", NS):
                ref = cell.attrib.get("r", "")
                col = re.match(r"[A-Z]+", ref).group(0) if ref else ""
                values[col] = cls._cell_value(cell, shared_strings)
            parsed_rows.append(values)

        header_map = parsed_rows[0]
        ordered_cols = sorted(header_map.keys(), key=cls._column_sort_key)
        headers = [header_map[col].strip() for col in ordered_cols if header_map[col].strip()]

        records: list[SourceRecord] = []
        for idx, row in enumerate(parsed_rows[1:], start=2):
            raw = {}
            for col in ordered_cols:
                header = header_map.get(col, "").strip()
                if not header:
                    continue
                raw[header] = row.get(col, "").strip()

            if not any(value for value in raw.values()):
                continue

            records.append(cls._build_record(name, idx, raw))

        return SheetCatalog(name=name, headers=headers, records=records)

    @staticmethod
    def _column_sort_key(col: str) -> tuple[int, ...]:
        return tuple(ord(char) - 64 for char in col)

    @staticmethod
    def _cell_value(cell: ET.Element, shared_strings: list[str]) -> str:
        cell_type = cell.attrib.get("t")
        value = cell.find("a:v", NS)
        if value is None:
            inline = cell.find("a:is", NS)
            if inline is None:
                return ""
            return "".join(node.text or "" for node in inline.iterfind(".//a:t", NS))

        raw = value.text or ""
        if cell_type == "s" and raw.isdigit():
            idx = int(raw)
            return shared_strings[idx] if idx < len(shared_strings) else raw
        return raw

    @classmethod
    def _build_record(cls, sheet_name: str, row_index: int, raw: dict[str, str]) -> SourceRecord:
        text_blob = " ".join(raw.values()).lower()
        tags: list[str] = []
        for needle, values in cls.KEYWORD_TAGS.items():
            if needle in text_blob:
                tags.extend(values)

        name = cls._first(raw, "Nom du service", "Nom du service / Plateforme", "Abréviation / Sigle", "Catégorie", "Clé")
        url = cls._first(raw, "URL principale", "URL officielle", "URL")
        endpoint = cls._first(raw, "Endpoint / API direct", "Endpoint technique")
        source_type = cls._first(raw, "Type")
        level = cls._first(raw, "Niveau")
        notes = cls._first(raw, "Notes", "Valeur", "Résumé")

        compiler_role = cls.HIGH_PRIORITY_SHEETS.get(sheet_name, "support")
        priority = 20
        if sheet_name in cls.HIGH_PRIORITY_SHEETS:
            priority = 80
        if any(tag in tags for tag in ("parcel", "zoning", "jurisprudence", "risk", "building")):
            priority += 10
        if any(tag in tags for tag in ("vector_service", "api", "register")):
            priority += 5
        priority = min(priority, 100)

        return SourceRecord(
            sheet_name=sheet_name,
            row_index=row_index,
            raw=raw,
            name=name,
            url=url,
            endpoint=endpoint,
            source_type=source_type,
            level=level,
            notes=notes,
            tags=sorted(set(tags)),
            compiler_role=compiler_role,
            priority=priority,
        )

    def _build_connectors(self, predicate) -> list[SourceConnector]:
        connectors: list[SourceConnector] = []
        for sheet in self.sheets:
            for record in sheet.records:
                if not predicate(record):
                    continue
                endpoint = record.endpoint or record.url
                if not endpoint:
                    continue
                connectors.append(
                    SourceConnector(
                        name=record.name or f"{record.sheet_name}:{record.row_index}",
                        sheet_name=record.sheet_name,
                        endpoint=endpoint,
                        source_type=record.source_type,
                        level=record.level,
                        compiler_role=record.compiler_role,
                        connector_kind=self._connector_kind(record),
                        tags=record.tags,
                        notes=record.notes,
                        priority=record.priority,
                    )
                )
        return sorted(connectors, key=lambda c: (-c.priority, c.sheet_name, c.name))

    @staticmethod
    def _connector_kind(record: SourceRecord) -> str:
        source_type = record.source_type.lower()
        endpoint = (record.endpoint or record.url).lower()
        if "arcgis" in source_type or "mapserver" in endpoint:
            return "arcgis"
        if "wfs" in source_type:
            return "wfs"
        if "wms" in source_type:
            return "wms"
        if "wmts" in source_type:
            return "wmts"
        if "stac" in source_type:
            return "stac"
        if "cesium" in source_type or "tileset" in endpoint:
            return "tiles_3d"
        if record.sheet_name.startswith(("LEGISLATIONS", "CORPUS", "JURIS")):
            return "legal_corpus"
        return "rest"

    @staticmethod
    def _validate_connector(connector: SourceConnector) -> list[str]:
        errors: list[str] = []
        if not connector.endpoint:
            errors.append("missing_endpoint")
        else:
            parsed = urlparse(connector.endpoint)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                errors.append("invalid_endpoint_url")
        if not connector.name:
            errors.append("missing_name")
        if connector.compiler_role == "support":
            errors.append("non_compiler_role")
        return errors

    @staticmethod
    def _first(raw: dict[str, str], *keys: str) -> str:
        for key in keys:
            value = raw.get(key, "").strip()
            if value:
                return value
        return ""
