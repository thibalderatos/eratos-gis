from __future__ import annotations

from eratos.brick0.catalog import SourceConnector
from eratos.brick0.metadata import SourceMetadataHarvester


class _FakeResponse:
    def __init__(self, *, payload=None, text: str = "", status_code: int = 200, content_type: str = "application/json"):
        self._payload = payload
        self.text = text
        self.status_code = status_code
        self.headers = {"content-type": content_type}

    def raise_for_status(self) -> None:
        return None

    def json(self):
        return self._payload


def test_harvest_arcgis_service_metadata(monkeypatch) -> None:
    def fake_get(url: str, timeout: float = 20.0):
        return _FakeResponse(
            payload={
                "mapName": "Cadastre GE",
                "layers": [
                    {"id": 0, "name": "Parcelles"},
                    {"id": 1, "name": "Batiments"},
                ],
            }
        )

    harvester = SourceMetadataHarvester()
    monkeypatch.setattr(harvester.session, "get", fake_get)

    metadata = harvester.harvest(
        SourceConnector(
            name="Cadastre ArcGIS",
            sheet_name="CADASTRE_REGISTRE_FONCIER",
            endpoint="https://example.test/arcgis/rest/services/Cadastre/MapServer",
            source_type="ArcGIS REST",
            level="GE",
            compiler_role="parcel",
            connector_kind="arcgis",
        )
    )

    assert metadata.status == "ok"
    assert metadata.service_type == "ArcGIS REST"
    assert metadata.service_title == "Cadastre GE"
    assert metadata.layers[0].title == "Parcelles"
    assert metadata.request_url.endswith("f=json")


def test_harvest_wfs_service_metadata(monkeypatch) -> None:
    xml = """<?xml version="1.0" encoding="UTF-8"?>
    <wfs:WFS_Capabilities xmlns:wfs="http://www.opengis.net/wfs/2.0" xmlns:ows="http://www.opengis.net/ows/1.1">
      <ows:ServiceIdentification>
        <ows:Title>WFS GE</ows:Title>
      </ows:ServiceIdentification>
      <wfs:FeatureTypeList>
        <wfs:FeatureType>
          <wfs:Name>cadastre:parcelles</wfs:Name>
          <wfs:Title>Parcelles</wfs:Title>
          <wfs:Abstract>Parcelles cadastrales</wfs:Abstract>
        </wfs:FeatureType>
      </wfs:FeatureTypeList>
      <ows:OperationsMetadata>
        <ows:Parameter name="outputFormat">
          <ows:AllowedValues>
            <ows:Value>application/json</ows:Value>
          </ows:AllowedValues>
        </ows:Parameter>
      </ows:OperationsMetadata>
    </wfs:WFS_Capabilities>
    """

    def fake_get(url: str, timeout: float = 20.0):
        return _FakeResponse(text=xml, content_type="text/xml")

    harvester = SourceMetadataHarvester()
    monkeypatch.setattr(harvester.session, "get", fake_get)

    metadata = harvester.harvest(
        SourceConnector(
            name="Cadastre WFS",
            sheet_name="CADASTRE_REGISTRE_FONCIER",
            endpoint="https://example.test/wfs",
            source_type="WFS",
            level="GE",
            compiler_role="parcel",
            connector_kind="wfs",
        )
    )

    assert metadata.status == "ok"
    assert metadata.service_title == "WFS GE"
    assert metadata.layers[0].name == "cadastre:parcelles"
    assert "application/json" in metadata.formats


def test_harvest_rest_service_metadata(monkeypatch) -> None:
    def fake_get(url: str, timeout: float = 20.0):
        return _FakeResponse(payload={"count": 10, "items": []})

    harvester = SourceMetadataHarvester()
    monkeypatch.setattr(harvester.session, "get", fake_get)

    metadata = harvester.harvest(
        SourceConnector(
            name="Legal REST",
            sheet_name="CORPUS_FEDERAL",
            endpoint="https://example.test/api/legal",
            source_type="REST",
            level="CH",
            compiler_role="legal_text",
            connector_kind="rest",
        )
    )

    assert metadata.status == "ok"
    assert metadata.top_level_keys == ["count", "items"]


def test_harvest_unsupported_connector_kind() -> None:
    metadata = SourceMetadataHarvester().harvest(
        SourceConnector(
            name="Tiles 3D",
            sheet_name="SWISSTOPO_3D_GE",
            endpoint="https://example.test/tiles",
            source_type="3D Tiles",
            level="CH",
            compiler_role="geometry_3d",
            connector_kind="tiles_3d",
        )
    )

    assert metadata.status == "unsupported"
