from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
import xml.etree.ElementTree as ET

import requests

from .catalog import SourceConnector


OGC_NAMESPACES = {
    "wfs": "http://www.opengis.net/wfs/2.0",
    "ows": "http://www.opengis.net/ows/1.1",
    "wms": "http://www.opengis.net/wms",
    "wmts": "http://www.opengis.net/wmts/1.0",
}


@dataclass
class SourceLayerMetadata:
    name: str
    title: str = ""
    description: str = ""
    geometry_type: str = ""
    fields: list[str] = field(default_factory=list)
    formats: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "geometry_type": self.geometry_type,
            "fields": list(self.fields),
            "formats": list(self.formats),
        }


@dataclass
class SourceServiceMetadata:
    connector_name: str
    connector_kind: str
    endpoint: str
    request_url: str
    service_type: str
    service_title: str = ""
    description: str = ""
    formats: list[str] = field(default_factory=list)
    layers: list[SourceLayerMetadata] = field(default_factory=list)
    top_level_keys: list[str] = field(default_factory=list)
    status: str = "ok"
    issue: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "connector_name": self.connector_name,
            "connector_kind": self.connector_kind,
            "endpoint": self.endpoint,
            "request_url": self.request_url,
            "service_type": self.service_type,
            "service_title": self.service_title,
            "description": self.description,
            "formats": list(self.formats),
            "layers": [layer.to_dict() for layer in self.layers],
            "layers_count": len(self.layers),
            "top_level_keys": list(self.top_level_keys),
            "status": self.status,
            "issue": self.issue,
        }


class SourceMetadataHarvester:
    """
    Moissonne les métadonnées de capacités des services géo et API.

    But:
    transformer un connecteur en service interrogable et comparable
    plutôt qu'en simple URL opaque.
    """

    SUPPORTED_KINDS = {"arcgis", "wfs", "wms", "wmts", "rest"}

    def __init__(self, timeout: float = 20.0, session: Optional[requests.Session] = None):
        self.timeout = timeout
        self.session = session or requests.Session()

    def harvest(self, connector: SourceConnector) -> SourceServiceMetadata:
        if connector.connector_kind not in self.SUPPORTED_KINDS:
            return SourceServiceMetadata(
                connector_name=connector.name,
                connector_kind=connector.connector_kind,
                endpoint=connector.endpoint,
                request_url=connector.endpoint,
                service_type="unsupported",
                status="unsupported",
                issue="connector kind not supported for metadata harvesting",
            )

        try:
            if connector.connector_kind == "arcgis":
                return self._harvest_arcgis(connector)
            if connector.connector_kind == "wfs":
                return self._harvest_wfs(connector)
            if connector.connector_kind == "wms":
                return self._harvest_wms(connector)
            if connector.connector_kind == "wmts":
                return self._harvest_wmts(connector)
            return self._harvest_rest(connector)
        except Exception as exc:
            return SourceServiceMetadata(
                connector_name=connector.name,
                connector_kind=connector.connector_kind,
                endpoint=connector.endpoint,
                request_url=connector.endpoint,
                service_type=connector.connector_kind,
                status="error",
                issue=str(exc),
            )

    def _harvest_arcgis(self, connector: SourceConnector) -> SourceServiceMetadata:
        request_url = self._with_query_defaults(connector.endpoint, {"f": "json"})
        payload = self._get_json(request_url)
        layers: list[SourceLayerMetadata] = []

        for item in payload.get("layers", []):
            layers.append(
                SourceLayerMetadata(
                    name=str(item.get("id", item.get("name", ""))),
                    title=str(item.get("name", "")),
                )
            )

        if not layers and payload.get("fields"):
            layers.append(
                SourceLayerMetadata(
                    name=str(payload.get("name", connector.name)),
                    title=str(payload.get("displayField", payload.get("name", connector.name))),
                    description=str(payload.get("description", "")),
                    geometry_type=str(payload.get("geometryType", "")),
                    fields=[str(field.get("name", "")) for field in payload.get("fields", []) if field.get("name")],
                )
            )

        return SourceServiceMetadata(
            connector_name=connector.name,
            connector_kind=connector.connector_kind,
            endpoint=connector.endpoint,
            request_url=request_url,
            service_type="ArcGIS REST",
            service_title=str(payload.get("mapName", payload.get("name", connector.name))),
            description=str(payload.get("description", "")),
            formats=["json"],
            layers=layers,
            top_level_keys=sorted(str(key) for key in payload.keys()),
        )

    def _harvest_wfs(self, connector: SourceConnector) -> SourceServiceMetadata:
        request_url = self._with_query_defaults(
            connector.endpoint,
            {"SERVICE": "WFS", "REQUEST": "GetCapabilities"},
        )
        root = self._get_xml(request_url)
        title = self._first_text(root, [".//{http://www.opengis.net/ows/1.1}Title", ".//{http://www.opengis.net/wfs/2.0}Title"])
        formats = self._texts(root, ".//{http://www.opengis.net/ows/1.1}Value")
        layers: list[SourceLayerMetadata] = []

        for feature_type in root.findall(".//{http://www.opengis.net/wfs/2.0}FeatureType"):
            layers.append(
                SourceLayerMetadata(
                    name=self._child_text(feature_type, "{http://www.opengis.net/wfs/2.0}Name"),
                    title=self._child_text(feature_type, "{http://www.opengis.net/wfs/2.0}Title"),
                    description=self._child_text(feature_type, "{http://www.opengis.net/wfs/2.0}Abstract"),
                )
            )

        return SourceServiceMetadata(
            connector_name=connector.name,
            connector_kind=connector.connector_kind,
            endpoint=connector.endpoint,
            request_url=request_url,
            service_type="WFS",
            service_title=title or connector.name,
            formats=sorted(set(filter(None, formats))),
            layers=layers,
        )

    def _harvest_wms(self, connector: SourceConnector) -> SourceServiceMetadata:
        request_url = self._with_query_defaults(
            connector.endpoint,
            {"SERVICE": "WMS", "REQUEST": "GetCapabilities"},
        )
        root = self._get_xml(request_url)
        title = self._first_text(root, [".//Service/Title", ".//{http://www.opengis.net/wms}Service/{http://www.opengis.net/wms}Title"])
        formats = self._texts(root, ".//Request/GetMap/Format") + self._texts(root, ".//{http://www.opengis.net/wms}Format")
        layers: list[SourceLayerMetadata] = []

        for layer in root.findall(".//Layer/Layer") + root.findall(".//{http://www.opengis.net/wms}Layer/{http://www.opengis.net/wms}Layer"):
            name = self._child_text_any(layer, ["Name", "{http://www.opengis.net/wms}Name"])
            title_text = self._child_text_any(layer, ["Title", "{http://www.opengis.net/wms}Title"])
            if name or title_text:
                layers.append(
                    SourceLayerMetadata(
                        name=name or title_text,
                        title=title_text,
                        formats=sorted(set(filter(None, formats))),
                    )
                )

        return SourceServiceMetadata(
            connector_name=connector.name,
            connector_kind=connector.connector_kind,
            endpoint=connector.endpoint,
            request_url=request_url,
            service_type="WMS",
            service_title=title or connector.name,
            formats=sorted(set(filter(None, formats))),
            layers=layers,
        )

    def _harvest_wmts(self, connector: SourceConnector) -> SourceServiceMetadata:
        request_url = self._with_query_defaults(
            connector.endpoint,
            {"SERVICE": "WMTS", "REQUEST": "GetCapabilities"},
        )
        root = self._get_xml(request_url)
        title = self._first_text(root, [".//{http://www.opengis.net/ows/1.1}Title"])
        formats = self._texts(root, ".//{http://www.opengis.net/wmts/1.0}Format")
        layers: list[SourceLayerMetadata] = []

        for layer in root.findall(".//{http://www.opengis.net/wmts/1.0}Layer"):
            layers.append(
                SourceLayerMetadata(
                    name=self._child_text(layer, "{http://www.opengis.net/ows/1.1}Identifier"),
                    title=self._child_text(layer, "{http://www.opengis.net/ows/1.1}Title"),
                    formats=sorted(set(filter(None, formats))),
                )
            )

        return SourceServiceMetadata(
            connector_name=connector.name,
            connector_kind=connector.connector_kind,
            endpoint=connector.endpoint,
            request_url=request_url,
            service_type="WMTS",
            service_title=title or connector.name,
            formats=sorted(set(filter(None, formats))),
            layers=layers,
        )

    def _harvest_rest(self, connector: SourceConnector) -> SourceServiceMetadata:
        response = self.session.get(connector.endpoint, timeout=self.timeout)
        response.raise_for_status()
        content_type = response.headers.get("content-type", "")
        payload = response.json()
        return SourceServiceMetadata(
            connector_name=connector.name,
            connector_kind=connector.connector_kind,
            endpoint=connector.endpoint,
            request_url=connector.endpoint,
            service_type="REST",
            service_title=connector.name,
            formats=[content_type] if content_type else [],
            top_level_keys=sorted(str(key) for key in payload.keys()),
        )

    def _get_json(self, request_url: str) -> dict[str, Any]:
        response = self.session.get(request_url, timeout=self.timeout)
        response.raise_for_status()
        return response.json()

    def _get_xml(self, request_url: str) -> ET.Element:
        response = self.session.get(request_url, timeout=self.timeout)
        response.raise_for_status()
        return ET.fromstring(response.text)

    @staticmethod
    def _with_query_defaults(endpoint: str, defaults: dict[str, str]) -> str:
        parsed = urlparse(endpoint)
        query = dict(parse_qsl(parsed.query, keep_blank_values=True))
        for key, value in defaults.items():
            query.setdefault(key, value)
        return urlunparse(parsed._replace(query=urlencode(query)))

    @staticmethod
    def _child_text(node: ET.Element, tag: str) -> str:
        child = node.find(tag)
        return (child.text or "").strip() if child is not None and child.text else ""

    @classmethod
    def _child_text_any(cls, node: ET.Element, tags: list[str]) -> str:
        for tag in tags:
            value = cls._child_text(node, tag)
            if value:
                return value
        return ""

    @staticmethod
    def _texts(root: ET.Element, xpath: str) -> list[str]:
        return [
            (node.text or "").strip()
            for node in root.findall(xpath)
            if node.text and node.text.strip()
        ]

    @classmethod
    def _first_text(cls, root: ET.Element, xpaths: list[str]) -> str:
        for xpath in xpaths:
            values = cls._texts(root, xpath)
            if values:
                return values[0]
        return ""
