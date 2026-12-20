"""Tests for Logan City Council and Queensland Open Data parsers and HTTP client."""

from __future__ import annotations

import asyncio
from datetime import date
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp import ClientError, ClientResponseError, RequestInfo
from yarl import URL

from custom_components.logan.client import (
    LoganApiError,
    LoganClient,
    build_where_clause,
    normalise_address,
    parse_bom_observation,
    parse_bushfire_geojson,
    parse_library_feature,
    parse_nager_holidays,
    parse_property_profile,
    parse_school_holidays_ics,
    parse_seqwater_dams_html,
    parse_waste_feature,
    parse_wmip_river_traces,
    select_nearest_bom_station,
)
from tests.conftest import (
    SAMPLE_ADDRESS,
    SAMPLE_BOM_RESPONSE,
    SAMPLE_LAT,
    SAMPLE_LON,
    SAMPLE_NAGER_HOLIDAYS,
    SAMPLE_PROPERTY_ATTRS,
    SAMPLE_QFD_GEOJSON,
    SAMPLE_QLD_ICS,
    SAMPLE_SEQWATER_HTML,
    SAMPLE_WASTE_ATTRS,
    SAMPLE_WMIP_RESPONSE,
)


def _mock_response(
    *, status: int = 200, text: str = "{}", raise_error: Exception | None = None
) -> MagicMock:
    resp = MagicMock()
    resp.status = status
    resp.text = AsyncMock(return_value=text)
    if raise_error is not None:
        resp.raise_for_status = MagicMock(side_effect=raise_error)
    else:
        resp.raise_for_status = MagicMock()
    ctx = MagicMock()
    ctx.__aenter__ = AsyncMock(return_value=resp)
    ctx.__aexit__ = AsyncMock(return_value=None)
    return ctx


def test_normalise_and_build_where_clause() -> None:
    assert normalise_address("  12  o'brien   st ") == "12 O'BRIEN ST"
    clause = build_where_clause("5 O'Brien St")
    assert clause == "upper(Formatted_Property_Address) = '5 O''BRIEN ST'"


def test_parse_waste_feature() -> None:
    prop = parse_waste_feature(SAMPLE_WASTE_ATTRS)
    assert prop.address == SAMPLE_ADDRESS
    assert prop.bin_day == "WED"
    assert prop.recycle_week == "Week 1"
    assert prop.green_waste_week == "Week 2"
    assert prop.postcode == "4114"
    assert prop.house_no == "100-102"
    assert prop.property_key == "900001"


def test_parse_waste_feature_single_house_number_and_no_green_waste() -> None:
    prop = parse_waste_feature(
        {
            "Formatted_Property_Address": "10 TEST RD, BEENLEIGH QLD 4207",
            "Start_House_Number": "10",
            "End_House_Number": "10",
            "Collection_Day": "TUE",
            "Recycling_Week": "Week 2",
            "Green_Waste_Week": None,
        }
    )
    assert prop.house_no == "10"
    assert prop.green_waste_week is None


def test_parse_bushfire_geojson_filters_by_radius_and_uses_centroid() -> None:
    warnings = parse_bushfire_geojson(SAMPLE_QFD_GEOJSON, SAMPLE_LAT, SAMPLE_LON, 25.0)
    assert len(warnings) == 1
    assert warnings[0].unique_id == "WARN-9001"
    assert warnings[0].level == "Advice"
    assert warnings[0].call_to_action == "Avoid Smoke"
    assert warnings[0].distance_km < 5.0


def test_parse_bushfire_geojson_fallback_id_and_skips_bad_geometry() -> None:
    payload = {
        "features": [
            {"geometry": None, "properties": {"UniqueID": "SKIP"}},
            {
                "geometry": {"type": "Point", "coordinates": [SAMPLE_LON, SAMPLE_LAT]},
                "properties": {},
            },
        ]
    }
    warnings = parse_bushfire_geojson(payload, SAMPLE_LAT, SAMPLE_LON, 5.0)
    assert len(warnings) == 1
    assert warnings[0].unique_id.startswith("qfd_")
    assert warnings[0].title == "Bushfire Warning"
    assert warnings[0].level == "Advice"


def test_parse_wmip_river_traces_skips_quality_255_and_errors() -> None:
    gauge = parse_wmip_river_traces(SAMPLE_WMIP_RESPONSE, SAMPLE_LAT, SAMPLE_LON)
    assert gauge is not None
    assert gauge.site_id == "145014A"
    assert gauge.site_name == "Logan River at Yarrahappini"
    assert gauge.water_level_m == 1.766
    assert gauge.last_reading_time is not None
    assert gauge.last_reading_time.hour == 11
    assert gauge.last_reading_time.utcoffset() is not None


def test_parse_wmip_river_traces_empty_returns_none() -> None:
    assert parse_wmip_river_traces({}, SAMPLE_LAT, SAMPLE_LON) is None
    assert (
        parse_wmip_river_traces(
            {"return": {"traces": [{"error_num": 125}]}}, SAMPLE_LAT, SAMPLE_LON
        )
        is None
    )


def test_select_nearest_bom_station_and_parse_observation() -> None:
    wmo_id, name, _, _ = select_nearest_bom_station(SAMPLE_LAT, SAMPLE_LON)
    assert wmo_id in {"94419", "94575"}
    assert name
    obs = parse_bom_observation(SAMPLE_BOM_RESPONSE, "94419", SAMPLE_LAT, SAMPLE_LON)
    assert obs is not None
    assert obs.station_id == "94419"
    assert obs.name == "Greenbank (Defence)"
    assert obs.temperature_c == 23.5
    assert obs.rain_trace_mm == 0.6
    assert obs.humidity_pct == 69.0
    assert obs.wind_speed_kmh == 6.0
    assert obs.wind_gust_kmh == 13.0
    assert obs.pressure_hpa is None
    assert obs.observation_time is not None
    assert parse_bom_observation({}, "94419", SAMPLE_LAT, SAMPLE_LON) is None


def test_parse_seqwater_dams_html_handles_tooltips_and_flood_rows() -> None:
    dams = parse_seqwater_dams_html(SAMPLE_SEQWATER_HTML)
    assert set(dams) == {
        "wyaralong",
        "hinze",
        "leslie_harrison",
        "wivenhoe",
        "somerset",
    }
    assert dams["wyaralong"].name == "Wyaralong"
    assert dams["wyaralong"].percentage == 101.0
    assert dams["wyaralong"].source_id == "130"
    assert dams["hinze"].percentage == 100.1
    assert dams["hinze"].source_id == "142"
    assert dams["leslie_harrison"].percentage == 80.1
    assert dams["leslie_harrison"].source_id == "131"
    assert dams["somerset"].name == "Somerset"
    assert dams["somerset"].percentage == 79.9
    assert dams["somerset"].source_id == "127"
    assert dams["wivenhoe"].name == "Wivenhoe"
    assert dams["wivenhoe"].percentage == 83.1
    assert dams["wivenhoe"].source_id == "490"


def test_parse_nager_holidays_filters_to_qld_and_dedupes() -> None:
    payload = [*SAMPLE_NAGER_HOLIDAYS, SAMPLE_NAGER_HOLIDAYS[0]]
    events = parse_nager_holidays(payload)
    assert [ev.name for ev in events] == ["New Year's Day", "Labour Day"]
    assert events[0].start_date == date(2026, 1, 1)
    assert events[0].end_date == date(2026, 1, 2)
    assert events[1].start_date == date(2026, 5, 4)


def test_parse_school_holidays_ics_filters_only_school_holidays_and_unfolds() -> None:
    events = parse_school_holidays_ics(SAMPLE_QLD_ICS)
    assert len(events) == 2
    assert events[0].name == "School Holidays"
    assert events[0].start_date == date(2026, 4, 3)
    assert events[0].end_date == date(2026, 4, 18)
    assert events[0].description == "Autumn break, Queensland"
    assert events[1].start_date == date(2026, 12, 14)
    assert events[1].end_date == date(2027, 1, 23)


def test_parse_property_profile_strips_om_prefixes() -> None:
    prof = parse_property_profile(SAMPLE_PROPERTY_ATTRS, suburb="LOGAN CENTRAL")
    assert prof.division == "2"
    assert prof.suburb == "LOGAN CENTRAL"
    assert prof.planning_zone == "Low Density Residential"
    assert prof.zone_precinct == "Suburban"
    assert prof.lot_plan == "1RP999999"
    assert prof.flood_hazard == "Flood planning area 1"
    assert prof.bushfire_hazard == "Bushfire hazard - High potential"
    assert prof.landslide_hazard == "Historical landslide area"
    assert prof.waterway_overlay == "River waterway"
    assert prof.wetland_overlay == "Major wetland"
    assert prof.erosion_overlay == "Erosion prone areas"
    assert prof.acid_sulphate_overlay == (
        "Potential and actual acid sulphate soils <=5 m AHD"
    )
    assert prof.biodiversity_overlay == "Matters of state environmental significance"


def test_parse_library_feature() -> None:
    lib = parse_library_feature(
        {
            "attributes": {
                "Name": "Beenleigh Library",
                "Address": "Crete Street, Beenleigh, Qld, 4207",
                "Services": "Library, Public Internet",
                "Access": "Wheelchair access,\nDisabled parking",
                "Phone": "(07) 2899 7300",
                "Lat": "-27.7178838",
                "Long": "153.1987045",
                "Monday": "9am - 5pm",
                "Sunday": "Closed",
            }
        },
        SAMPLE_LAT,
        SAMPLE_LON,
    )
    assert lib is not None
    assert lib.name == "Beenleigh Library"
    assert lib.hours == {"Monday": "9am - 5pm", "Sunday": "Closed"}
    assert lib.access == "Wheelchair access, Disabled parking"
    assert lib.distance_km > 0


async def test_client_retries_transient_503_then_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sleep_mock = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", sleep_mock)
    session = MagicMock()
    session.request = MagicMock(
        side_effect=[
            _mock_response(status=503, text="unavailable"),
            _mock_response(status=200, text='{"features": []}'),
        ]
    )
    client = LoganClient(session)
    res = await client._arcgis_query("https://example.invalid/query", {"where": "1=1"})
    assert res == []
    assert session.request.call_count == 2
    assert sleep_mock.call_count == 1


async def test_client_fails_fast_on_404_and_wraps_arcgis_error() -> None:
    req_info = RequestInfo(
        url=URL("https://example.invalid"),
        method="GET",
        headers={},  # type: ignore[arg-type]
        real_url=URL("https://example.invalid"),
    )
    err_404 = ClientResponseError(req_info, (), status=404, message="Not Found")
    session = MagicMock()
    session.request = MagicMock(
        return_value=_mock_response(status=404, raise_error=err_404)
    )
    client = LoganClient(session)
    with pytest.raises(LoganApiError, match="HTTP 404"):
        await client._arcgis_query("https://example.invalid/query", {"where": "1=1"})
    assert session.request.call_count == 1

    session.request = MagicMock(
        return_value=_mock_response(
            status=200, text='{"error": {"message": "Invalid SQL"}}'
        )
    )
    with pytest.raises(LoganApiError, match="Invalid SQL"):
        await client._arcgis_query("https://example.invalid/query", {"where": "bad"})


async def test_client_retries_network_error_and_raises_after_exhaustion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    session = MagicMock()
    session.request = MagicMock(side_effect=ClientError("boom"))
    client = LoganClient(session)
    with pytest.raises(LoganApiError, match="boom"):
        await client._request("GET", "https://example.invalid/feed")
    assert session.request.call_count == 3


async def test_client_fetch_public_holidays_combines_two_years() -> None:
    import json

    year_a = json.dumps(
        [
            {
                "date": "2026-12-25",
                "localName": "Christmas Day",
                "global": True,
                "counties": None,
            }
        ]
    )
    year_b = json.dumps(
        [
            {
                "date": "2027-01-01",
                "localName": "New Year's Day",
                "global": True,
                "counties": None,
            }
        ]
    )
    session = MagicMock()
    session.request = MagicMock(
        side_effect=[_mock_response(text=year_a), _mock_response(text=year_b)]
    )
    client = LoganClient(session)
    hols = await client.fetch_public_holidays(year=2026)
    assert [(h.start_date, h.name) for h in hols] == [
        (date(2026, 12, 25), "Christmas Day"),
        (date(2027, 1, 1), "New Year's Day"),
    ]


async def test_client_fetch_waste_for_point_picks_nearest() -> None:
    import json

    payload: dict[str, Any] = {
        "features": [
            {
                "geometry": {"x": SAMPLE_LON + 0.002, "y": SAMPLE_LAT + 0.002},
                "attributes": {
                    **SAMPLE_WASTE_ATTRS,
                    "Formatted_Property_Address": "FAR ST",
                },
            },
            {
                "geometry": {"x": SAMPLE_LON + 0.0001, "y": SAMPLE_LAT},
                "attributes": {
                    **SAMPLE_WASTE_ATTRS,
                    "Formatted_Property_Address": "NEAR ST",
                },
            },
        ]
    }
    session = MagicMock()
    session.request = MagicMock(return_value=_mock_response(text=json.dumps(payload)))
    client = LoganClient(session)
    prop = await client.fetch_waste_for_point(SAMPLE_LAT, SAMPLE_LON)
    assert prop is not None
    assert prop.address == "NEAR ST"
