from __future__ import annotations

from eratos.brick0.fetch import SwissGeoDataFetcher


class _FakeResponse:
    def __init__(self, payload: dict):
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self._payload


def test_fetch_parcel_geometry_uses_search_then_identify(monkeypatch) -> None:
    calls: list[tuple[str, dict]] = []

    def fake_get(url: str, params: dict, timeout: float):
        calls.append((url, params))
        if "SearchServer" in url:
            return _FakeResponse(
                {
                    "results": [
                        {
                            "id": 856703,
                            "attrs": {
                                "x": 2495041.25,
                                "y": 1114535.125,
                                "origin": "parcel",
                                "label": "<b>Confignon</b> 10729 (CH 4365 8263 4201)",
                            },
                        }
                    ]
                }
            )
        return _FakeResponse(
            {
                "results": [
                    {
                        "geometry": {
                            "rings": [
                                [
                                    [2495016.0, 1114541.7],
                                    [2495045.5, 1114562.7],
                                    [2495016.0, 1114541.7],
                                ]
                            ],
                            "spatialReference": {"wkid": 2056},
                        }
                    }
                ]
            }
        )

    fetcher = SwissGeoDataFetcher()
    monkeypatch.setattr(fetcher.session, "get", fake_get)

    result = fetcher.fetch_parcel_geometry("CH436582634201")

    assert result.egrid == "CH436582634201"
    assert result.geom is not None
    assert result.raw["search"]["attrs"]["origin"] == "parcel"
    assert result.raw["identify"]["results"][0]["geometry"]["spatialReference"]["wkid"] == 2056

    assert len(calls) == 2
    assert "SearchServer" in calls[0][0]
    assert calls[0][1]["type"] == "locations"
    assert calls[0][1]["origins"] == "parcel"
    assert calls[0][1]["sr"] == 2056
    assert "MapServer/identify" in calls[1][0]
    assert calls[1][1]["geometry"] == "2495041.25,1114535.125"


def test_fetch_parcel_geometry_raises_when_search_returns_no_match(monkeypatch) -> None:
    def fake_get(url: str, params: dict, timeout: float):
        return _FakeResponse({"results": []})

    fetcher = SwissGeoDataFetcher()
    monkeypatch.setattr(fetcher.session, "get", fake_get)

    try:
        fetcher.fetch_parcel_geometry("UNKNOWN")
    except ValueError as exc:
        assert "introuvable" in str(exc)
    else:
        raise AssertionError("Expected ValueError for missing parcel match")


def test_fetch_parcel_geometry_swaps_lv95_coordinates_when_needed(monkeypatch) -> None:
    calls: list[tuple[str, dict]] = []

    def fake_get(url: str, params: dict, timeout: float):
        calls.append((url, params))
        if "SearchServer" in url:
            return _FakeResponse(
                {
                    "results": [
                        {
                            "id": 856703,
                            "attrs": {
                                "x": 1114535.125,
                                "y": 2495041.25,
                                "origin": "parcel",
                            },
                        }
                    ]
                }
            )
        return _FakeResponse({"results": []})

    fetcher = SwissGeoDataFetcher()
    monkeypatch.setattr(fetcher.session, "get", fake_get)

    fetcher.fetch_parcel_geometry("CH436582634201")

    assert calls[1][1]["geometry"] == "2495041.25,1114535.125"
