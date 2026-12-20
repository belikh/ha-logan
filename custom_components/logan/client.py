"""Async API client for Logan City Council and Queensland Open Data feeds.

All endpoints queried by this client are public, token-free feeds verified live:
- Logan City Council ArcGIS Open Data (org ``ZUCWDRj8F77Xo351``)
- Queensland Fire Department (QFD) live bushfire warnings GeoJSON
- Queensland Water Monitoring Information Portal (WMIP) Basin 145 river gauges
- Bureau of Meteorology (BoM) AWS JSON observations around Logan
- Seqwater dam levels page
- Nager.Date Australian public holidays JSON (filtered to ``AU-QLD``)
- Queensland Department of Education school holidays ICS
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import UTC, date, datetime, timedelta
from html.parser import HTMLParser
from typing import Any
from zoneinfo import ZoneInfo

from aiohttp import ClientError, ClientResponseError, ClientSession, ClientTimeout

from .const import (
    BOM_STATIONS,
    HTTP_MAX_RETRIES,
    HTTP_RETRY_BACKOFF_SECONDS,
    HTTP_TIMEOUT_SECONDS,
    LOCAL_TIMEZONE,
    MAX_CONCURRENT_REQUESTS,
    QLD_COUNTY_CODE,
    SEQWATER_TARGET_DAMS,
    URL_BOM_OBS,
    URL_BUILDING_WORKS,
    URL_DECIDED_DA,
    URL_EMERGENCY_SERVICES,
    URL_LIBRARIES,
    URL_NAGER_HOLIDAYS,
    URL_OPERATIONAL_WORKS,
    URL_PARKS,
    URL_PLUMBING_APPS,
    URL_PROPERTY_REPORT,
    URL_QFD_BUSHFIRE,
    URL_QLD_SCHOOL_HOLIDAYS_ICS,
    URL_SEQWATER_DAMS,
    URL_SUBURBS,
    URL_UNDECIDED_DA,
    URL_WASTE,
    URL_WMIP_WEBSERVICE,
    WMIP_LOGAN_STATIONS,
    WMIP_LOOKBACK_HOURS,
    WMIP_TIMEOUT_SECONDS,
    WMIP_VAR_WATER_LEVEL,
)
from .models import (
    BushfireWarning,
    DamLevel,
    DevelopmentApplication,
    EmergencyServiceFacility,
    HolidayEvent,
    NearbyLibrary,
    NearbyPark,
    OperationalWorks,
    PropertyProfile,
    RiverGauge,
    WasteProperty,
    WeatherObservation,
)
from .proximity import bbox_envelope_str, feature_centroid, haversine_km

_LOGGER = logging.getLogger(__name__)
_QLD_TZ = ZoneInfo(LOCAL_TIMEZONE)

_WASTE_OUT_FIELDS = (
    "Property_Key,Start_Unit_Number,End_Unit_Number,Start_House_Number,"
    "End_House_Number,Street,Suburb,Postcode,Formatted_Property_Address,"
    "Collection_Day,Recycling_Week,Green_Waste_Week,Latitude,Longitude"
)

_PROPERTY_OVERLAY_GROUPS: dict[str, tuple[str, ...]] = {
    "flood_hazard": (
        "OM_Text_0501A",
        "OM_Text_0502A",
        "OM_Text_0503A",
        "OM_Text_0503B",
        "OM_Text_0504A",
        "OM_Text_0504B",
        "OM_Text_0504C",
        "OM_Text_0504D",
    ),
    "bushfire_hazard": (
        "OM_Text_0301A",
        "OM_Text_0301B",
        "OM_Text_0301C",
        "OM_Text_0301D",
    ),
    "landslide_hazard": (
        "OM_Text_0801A",
        "OM_Text_0801B",
        "OM_Text_0801C",
        "OM_Text_0801D",
    ),
    "waterway_overlay": (
        "OM_Text_1401A",
        "OM_Text_1401B",
        "OM_Text_1401C",
        "OM_Text_1401D",
    ),
    "wetland_overlay": (
        "OM_Text_1402A",
        "OM_Text_1402B",
        "OM_Text_1402C",
    ),
    "erosion_overlay": ("OM_Text_1403A",),
    "acid_sulphate_overlay": ("OM_Text_0101A", "OM_Text_0101B"),
    "biodiversity_overlay": (
        "OM_Text_0201A",
        "OM_Text_0201B",
        "OM_Text_0202A",
        "OM_Text_0202B",
        "OM_Text_0202C",
        "OM_Text_0203A",
        "OM_Text_0203B",
        "OM_Text_0203C",
        "OM_Text_0203D",
        "OM_Text_0203E",
        "OM_Text_0203F",
        "OM_Text_0204A",
        "OM_Text_0204B",
        "OM_Text_0204C",
    ),
}

_PROPERTY_OUT_FIELDS = ",".join(
    [
        "Division",
        "PLAN_AREA",
        "Zone",
        "Precinct",
        "Formatted_Lot_Plan",
        "Property_Key",
        *(col for cols in _PROPERTY_OVERLAY_GROUPS.values() for col in cols),
    ]
)

_RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})
_USER_AGENT = "HomeAssistant-Logan/1.0 (+https://github.com/belikh/ha-logan)"


class LoganApiError(Exception):
    """Raised when an upstream Logan or Queensland Open Data request fails."""


def _escape_sql(value: str) -> str:
    """Escape single quotes for ArcGIS SQL WHERE clauses."""
    return value.replace("'", "''")


def normalise_address(address: str) -> str:
    """Normalise an address string for ``Formatted_Property_Address`` matching."""
    return " ".join(address.upper().strip().split())


def build_where_clause(address: str) -> str:
    """Build an ArcGIS WHERE clause for an exact address match."""
    escaped = _escape_sql(normalise_address(address))
    return f"upper(Formatted_Property_Address) = '{escaped}'"


def _clean_str(value: Any) -> str | None:
    """Return a stripped non-empty string, or None."""
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _clean_float(value: Any) -> float | None:
    """Parse a finite float, returning None on invalid values."""
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if parsed != parsed or parsed in (float("inf"), float("-inf")):
        return None
    return parsed


def _clean_int(value: Any) -> int | None:
    """Parse an integer, returning None on invalid values."""
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _parse_arcgis_timestamp(value: Any) -> datetime | None:
    """Parse an ArcGIS epoch-ms timestamp or ISO datetime string to UTC datetime."""
    if value is None or value == "" or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        raw = float(value)
        seconds = raw / 1000.0 if abs(raw) > 1e11 else raw
        try:
            return datetime.fromtimestamp(seconds, tz=UTC)
        except (OSError, OverflowError, ValueError):
            return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
        except ValueError:
            return None
    return None


def _format_arcgis_date(value: Any) -> str | None:
    """Format an ArcGIS epoch-ms or string date as an ISO date/time string."""
    dt = _parse_arcgis_timestamp(value)
    if dt is not None:
        return dt.astimezone(_QLD_TZ).date().isoformat()
    return _clean_str(value)


def _join_range(start: Any, end: Any) -> str | None:
    """Format a start/end unit or house number pair cleanly."""
    s_val = _clean_str(start)
    e_val = _clean_str(end)
    if s_val and e_val and s_val != e_val:
        return f"{s_val}-{e_val}"
    return s_val or e_val


def _clean_overlay_label(raw: str) -> str:
    """Strip Logan ``OM - XX.XX - `` prefix from overlay text for readability."""
    return re.sub(r"^\s*OM\s*-\s*\d+\.\d+\s*-\s*", "", raw).strip()


def parse_waste_feature(attributes: dict[str, Any]) -> WasteProperty:
    """Build a :class:`WasteProperty` from ArcGIS bin-collection attributes."""
    postcode_raw = attributes.get("Postcode")
    postcode = _clean_str(postcode_raw)
    return WasteProperty(
        address=_clean_str(attributes.get("Formatted_Property_Address")) or "",
        bin_day=_clean_str(attributes.get("Collection_Day")),
        recycle_week=_clean_str(attributes.get("Recycling_Week")),
        green_waste_week=_clean_str(attributes.get("Green_Waste_Week")),
        suburb=_clean_str(attributes.get("Suburb")),
        postcode=postcode,
        street=_clean_str(attributes.get("Street")),
        house_no=_join_range(
            attributes.get("Start_House_Number"), attributes.get("End_House_Number")
        ),
        unit_no=_join_range(
            attributes.get("Start_Unit_Number"), attributes.get("End_Unit_Number")
        ),
        property_key=_clean_str(attributes.get("Property_Key")),
    )


def parse_bushfire_geojson(
    payload: dict[str, Any],
    lat: float,
    lon: float,
    radius_km: float,
) -> list[BushfireWarning]:
    """Parse QFD bushfire GeoJSON FeatureCollection and filter by *radius_km*."""
    warnings: list[BushfireWarning] = []
    for feature in payload.get("features") or []:
        props = feature.get("properties") or {}
        centroid = feature_centroid(feature.get("geometry"))
        if centroid is None:
            continue
        feat_lat, feat_lon = centroid
        distance = haversine_km(lat, lon, feat_lat, feat_lon)
        if distance > radius_km:
            continue
        unique_id = (
            _clean_str(props.get("UniqueID"))
            or _clean_str(props.get("id"))
            or f"qfd_{round(feat_lat, 4)}_{round(feat_lon, 4)}"
        )
        title = _clean_str(props.get("WarningTitle")) or "Bushfire Warning"
        level = _clean_str(props.get("WarningLevel")) or "Advice"
        warnings.append(
            BushfireWarning(
                unique_id=unique_id,
                title=title,
                level=level,
                call_to_action=_clean_str(props.get("CallToAction")),
                text=_clean_str(props.get("WarningText")),
                latitude=feat_lat,
                longitude=feat_lon,
                distance_km=round(distance, 2),
            )
        )
    warnings.sort(key=lambda item: item.distance_km)
    return warnings


def _parse_wmip_timestamp(raw: Any) -> datetime | None:
    """Parse a WMIP ``YYYYMMDDHHMMSS`` timestamp in AEST (UTC+10)."""
    text = str(raw or "").strip()
    if len(text) < 14 or not text[:14].isdigit():
        return None
    try:
        dt = datetime.strptime(text[:14], "%Y%m%d%H%M%S")
    except ValueError:
        return None
    return dt.replace(tzinfo=_QLD_TZ)


def parse_wmip_river_traces(
    payload: dict[str, Any],
    lat: float,
    lon: float,
) -> RiverGauge | None:
    """Parse WMIP ``get_ts_traces`` JSON and return the nearest live river gauge."""
    traces = (payload.get("return") or {}).get("traces") or []
    best: RiverGauge | None = None
    for trace in traces:
        if not isinstance(trace, dict) or trace.get("error_num", 0) != 0:
            continue
        details = trace.get("site_details") or {}
        site_lat = _clean_float(details.get("latitude"))
        site_lon = _clean_float(details.get("longitude"))
        if site_lat is None or site_lon is None:
            continue
        points = trace.get("trace") or []
        latest_point: dict[str, Any] | None = None
        for pt in reversed(points):
            if not isinstance(pt, dict):
                continue
            if str(pt.get("q")) == "255":
                continue
            val = _clean_float(pt.get("v"))
            if val is not None:
                latest_point = pt
                break
        if latest_point is None:
            continue
        dist = haversine_km(lat, lon, site_lat, site_lon)
        if best is not None and dist >= best.distance_km:
            continue
        best = RiverGauge(
            site_id=_clean_str(trace.get("site")) or "unknown",
            site_name=_clean_str(details.get("name")) or "Unknown River Gauge",
            water_level_m=round(float(latest_point["v"]), 3),
            last_reading_time=_parse_wmip_timestamp(latest_point.get("t")),
            latitude=site_lat,
            longitude=site_lon,
            distance_km=round(dist, 2),
        )
    return best


def select_nearest_bom_station(lat: float, lon: float) -> tuple[str, str, float, float]:
    """Return the nearest BoM AWS tuple ``(wmo_id, name, lat, lon)``."""
    return min(
        BOM_STATIONS,
        key=lambda item: haversine_km(lat, lon, item[2], item[3]),
    )


def _parse_bom_timestamp(raw: Any) -> datetime | None:
    """Parse a BoM ``YYYYMMDDHHMMSS`` local timestamp in ``Australia/Brisbane``."""
    text = str(raw or "").strip()
    if len(text) < 14 or not text[:14].isdigit():
        return None
    try:
        dt = datetime.strptime(text[:14], "%Y%m%d%H%M%S")
    except ValueError:
        return None
    return dt.replace(tzinfo=_QLD_TZ)


def parse_bom_observation(
    payload: dict[str, Any],
    station_id: str,
    user_lat: float,
    user_lon: float,
) -> WeatherObservation | None:
    """Parse a BoM IDQ60801 JSON payload into a :class:`WeatherObservation`."""
    observations = payload.get("observations") or {}
    headers = observations.get("header") or []
    rows = observations.get("data") or []
    if not rows:
        return None
    latest = rows[0]
    header = headers[0] if headers else {}
    obs_lat = _clean_float(latest.get("lat")) or 0.0
    obs_lon = _clean_float(latest.get("lon")) or 0.0
    distance = haversine_km(user_lat, user_lon, obs_lat, obs_lon)
    return WeatherObservation(
        station_id=station_id,
        name=_clean_str(header.get("name")) or f"BoM {station_id}",
        latitude=obs_lat,
        longitude=obs_lon,
        distance_km=round(distance, 2),
        temperature_c=_clean_float(latest.get("air_temp")),
        rain_trace_mm=_clean_float(latest.get("rain_trace")),
        humidity_pct=_clean_float(latest.get("rel_hum")),
        wind_speed_kmh=_clean_float(latest.get("wind_spd_kmh")),
        wind_gust_kmh=_clean_float(latest.get("gust_kmh")),
        pressure_hpa=_clean_float(latest.get("press")),
        observation_time=_parse_bom_timestamp(latest.get("local_date_time_full")),
    )


class _SeqwaterTableParser(HTMLParser):
    """Parse Seqwater dam-levels HTML rows from ``/dam-levels``."""

    def __init__(self) -> None:
        super().__init__()
        self._in_row = False
        self._in_dam_link = False
        self._in_pct_cell = False
        self._buf: list[str] = []
        self._current_slug: str | None = None
        self._current_name: str | None = None
        self._current_pct: float | None = None
        self._current_source_id: str | None = None
        self.rows: list[tuple[str, str, float, str | None]] = []

    def _flush(self) -> None:
        if self._current_slug and self._current_name and self._current_pct is not None:
            self.rows.append(
                (
                    self._current_slug,
                    self._current_name,
                    self._current_pct,
                    self._current_source_id,
                )
            )
        self._current_slug = None
        self._current_name = None
        self._current_pct = None
        self._current_source_id = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        cls = attr_map.get("class") or ""
        href = attr_map.get("href") or ""

        if tag == "tr":
            self._flush()
            self._in_row = True
            return

        if not self._in_row:
            return

        if tag == "a" and href.startswith("/dams/") and self._current_slug is None:
            slug = href.removeprefix("/dams/").strip("/").lower()
            if slug:
                self._current_slug = slug
                self._in_dam_link = True
                self._buf = []
        elif tag == "a" and "source=" in href and self._current_source_id is None:
            match = re.search(r"source=(\d+)", href)
            if match:
                self._current_source_id = match.group(1)
        elif tag == "td" and "percent" in cls.split() and self._current_pct is None:
            self._in_pct_cell = True
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._in_dam_link or self._in_pct_cell:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._in_dam_link:
            text = " ".join("".join(self._buf).split())
            if text:
                self._current_name = text
            self._in_dam_link = False
            self._buf = []
        elif tag == "td" and self._in_pct_cell:
            text = "".join(self._buf).strip()
            match = re.search(r"(\d+(?:\.\d+)?)\s*%", text)
            if match:
                self._current_pct = float(match.group(1))
            self._in_pct_cell = False
            self._buf = []
        elif tag == "tr" and self._in_row:
            self._flush()
            self._in_row = False

    def close(self) -> None:
        """Flush any trailing row at EOF."""
        self._flush()
        super().close()


def parse_seqwater_dams_html(html_text: str) -> dict[str, DamLevel]:
    """Parse Seqwater dam-levels HTML for key Logan/SEQ supply dams.

    Only consumes rows carrying a ``source=`` historical link (the primary
    drinking-water supply table) so flood-mitigation compartment tables are
    ignored.
    """
    parser = _SeqwaterTableParser()
    parser.feed(html_text)
    parser.close()
    dams: dict[str, DamLevel] = {}
    for slug, dam_name, pct, source_id in parser.rows:
        if source_id is None:
            continue
        slug_key = slug.replace("-", "_")
        lowered = dam_name.lower()
        for key, target in SEQWATER_TARGET_DAMS.items():
            if key in dams:
                continue
            if (
                slug_key == key
                or slug_key.startswith(f"{key}_")
                or (target.lower() in lowered)
            ):
                dams[key] = DamLevel(
                    key=key,
                    name=dam_name,
                    percentage=pct,
                    source_id=source_id,
                )
    return dams


def parse_nager_holidays(payload: list[dict[str, Any]]) -> list[HolidayEvent]:
    """Parse Nager.Date Australian public holidays filtered to Queensland."""
    events: list[HolidayEvent] = []
    seen: set[tuple[date, str]] = set()
    for item in payload:
        is_global = bool(item.get("global"))
        counties = item.get("counties") or []
        if not is_global and QLD_COUNTY_CODE not in counties:
            continue
        raw_date = _clean_str(item.get("date"))
        if not raw_date:
            continue
        try:
            start = date.fromisoformat(raw_date)
        except ValueError:
            continue
        name = (
            _clean_str(item.get("localName"))
            or _clean_str(item.get("name"))
            or "Public Holiday"
        )
        dedupe_key = (start, name)
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        events.append(
            HolidayEvent(
                name=name,
                start_date=start,
                end_date=start + timedelta(days=1),
                kind="public",
                description="Queensland public holiday",
            )
        )
    events.sort(key=lambda ev: (ev.start_date, ev.name))
    return events


def _parse_ics_date(raw: str) -> date | None:
    """Parse an ICS DATE or DATE-TIME value (e.g. ``20260403``)."""
    digits = raw.strip().split("T", 1)[0].replace("-", "")
    if len(digits) < 8 or not digits[:8].isdigit():
        return None
    try:
        return date(int(digits[0:4]), int(digits[4:6]), int(digits[6:8]))
    except ValueError:
        return None


def parse_school_holidays_ics(ics_text: str) -> list[HolidayEvent]:
    """Parse QLD Department of Education ICS, keeping only School Holidays."""
    unfolded = re.sub(r"\r?\n[ \t]", "", ics_text)
    events: list[HolidayEvent] = []
    in_event = False
    summary = ""
    description = ""
    dtstart: date | None = None
    dtend: date | None = None

    for raw_line in unfolded.splitlines():
        line = raw_line.strip()
        if line == "BEGIN:VEVENT":
            in_event = True
            summary = ""
            description = ""
            dtstart = None
            dtend = None
            continue
        if line == "END:VEVENT":
            if (
                in_event
                and summary
                and dtstart is not None
                and "school holiday" in summary.lower()
            ):
                end = (
                    dtend
                    if dtend is not None and dtend > dtstart
                    else dtstart + timedelta(days=1)
                )
                events.append(
                    HolidayEvent(
                        name=summary,
                        start_date=dtstart,
                        end_date=end,
                        kind="school",
                        description=description or "Queensland state school holidays",
                    )
                )
            in_event = False
            continue
        if not in_event or ":" not in line:
            continue
        prop, value = line.split(":", 1)
        prop_name = prop.split(";", 1)[0].upper()
        if prop_name == "SUMMARY":
            summary = value.replace("\\,", ",").replace("\\;", ";").strip()
        elif prop_name == "DESCRIPTION":
            cleaned = value.replace("\\n", " ").replace("\\,", ",").strip()
            description = " ".join(cleaned.split())
        elif prop_name == "DTSTART":
            dtstart = _parse_ics_date(value)
        elif prop_name == "DTEND":
            dtend = _parse_ics_date(value)

    events.sort(key=lambda ev: (ev.start_date, ev.end_date, ev.name))
    return events


def parse_property_profile(
    attributes: dict[str, Any], suburb: str | None = None
) -> PropertyProfile:
    """Parse a Logan ``Property_Report_(LPS2015_with_TLPI_1_2026)`` record."""
    overlay_values: dict[str, str | None] = {}
    for field_name, columns in _PROPERTY_OVERLAY_GROUPS.items():
        labels: list[str] = []
        for col in columns:
            raw = _clean_str(attributes.get(col))
            if raw:
                cleaned = _clean_overlay_label(raw)
                if cleaned and cleaned not in labels:
                    labels.append(cleaned)
        overlay_values[field_name] = "; ".join(labels) if labels else None

    return PropertyProfile(
        division=_clean_str(attributes.get("Division")),
        suburb=suburb,
        plan_area=_clean_str(attributes.get("PLAN_AREA")),
        planning_zone=_clean_str(attributes.get("Zone")),
        zone_precinct=_clean_str(attributes.get("Precinct")),
        lot_plan=_clean_str(attributes.get("Formatted_Lot_Plan")),
        property_key=_clean_str(attributes.get("Property_Key")),
        flood_hazard=overlay_values["flood_hazard"],
        bushfire_hazard=overlay_values["bushfire_hazard"],
        landslide_hazard=overlay_values["landslide_hazard"],
        waterway_overlay=overlay_values["waterway_overlay"],
        wetland_overlay=overlay_values["wetland_overlay"],
        erosion_overlay=overlay_values["erosion_overlay"],
        acid_sulphate_overlay=overlay_values["acid_sulphate_overlay"],
        biodiversity_overlay=overlay_values["biodiversity_overlay"],
    )


def parse_library_feature(
    feature: dict[str, Any], lat: float, lon: float
) -> NearbyLibrary | None:
    """Parse one ``Logan_City_Council_Library_Locations`` feature."""
    attrs = feature.get("attributes") or {}
    lib_lat = _clean_float(attrs.get("Lat"))
    lib_lon = _clean_float(attrs.get("Long"))
    if lib_lat is None or lib_lon is None:
        centroid = feature_centroid(feature.get("geometry"))
        if centroid is None:
            return None
        lib_lat, lib_lon = centroid
    hours: dict[str, str] = {}
    for day in (
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ):
        val = _clean_str(attrs.get(day))
        if val:
            hours[day] = val
    access_raw = _clean_str(attrs.get("Access"))
    access = " ".join(access_raw.split()) if access_raw else None
    return NearbyLibrary(
        name=_clean_str(attrs.get("Name")) or "Logan Library",
        address=_clean_str(attrs.get("Address")),
        services=_clean_str(attrs.get("Services")),
        access=access,
        phone=_clean_str(attrs.get("Phone")),
        hours=hours,
        latitude=lib_lat,
        longitude=lib_lon,
        distance_km=round(haversine_km(lat, lon, lib_lat, lib_lon), 2),
    )


class LoganClient:
    """Async HTTP client for Logan City Council and Queensland Open Data feeds."""

    def __init__(self, session: ClientSession) -> None:
        """Initialise with a shared aiohttp session and concurrency guard."""
        self._session = session
        self._semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

    async def _request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
        timeout_seconds: float = HTTP_TIMEOUT_SECONDS,
        expect: str = "json",
    ) -> Any:
        """Execute an HTTP request with timeout, semaphore, and transient retries."""
        headers = {"User-Agent": _USER_AGENT}
        timeout = ClientTimeout(total=timeout_seconds)
        last_error: Exception | None = None

        for attempt in range(HTTP_MAX_RETRIES + 1):
            try:
                async with (
                    self._semaphore,
                    self._session.request(
                        method,
                        url,
                        params=params,
                        json=json_body,
                        headers=headers,
                        timeout=timeout,
                    ) as response,
                ):
                    if (
                        response.status in _RETRYABLE_STATUSES
                        and attempt < HTTP_MAX_RETRIES
                    ):
                        await asyncio.sleep(HTTP_RETRY_BACKOFF_SECONDS * (2**attempt))
                        continue
                    response.raise_for_status()
                    if expect == "text":
                        return await response.text()
                    text = await response.text()
                    return json.loads(text)
            except ClientResponseError as err:
                if err.status in _RETRYABLE_STATUSES and attempt < HTTP_MAX_RETRIES:
                    last_error = err
                    await asyncio.sleep(HTTP_RETRY_BACKOFF_SECONDS * (2**attempt))
                    continue
                raise LoganApiError(f"HTTP {err.status} from {url}") from err
            except (ClientError, TimeoutError, json.JSONDecodeError) as err:
                last_error = err
                if attempt < HTTP_MAX_RETRIES:
                    await asyncio.sleep(HTTP_RETRY_BACKOFF_SECONDS * (2**attempt))
                    continue
                raise LoganApiError(f"Request failed for {url}: {err}") from err

        raise LoganApiError(f"Request failed for {url}: {last_error}")

    async def _arcgis_query(
        self, url: str, params: dict[str, str]
    ) -> list[dict[str, Any]]:
        """Query an ArcGIS FeatureServer layer and return its ``features`` list."""
        merged = dict(params)
        merged["f"] = "json"
        payload = await self._request("GET", url, params=merged)
        if not isinstance(payload, dict):
            raise LoganApiError(f"Unexpected ArcGIS payload from {url}")
        if "error" in payload:
            message = (payload["error"] or {}).get("message", "ArcGIS query error")
            raise LoganApiError(f"ArcGIS error from {url}: {message}")
        return list(payload.get("features") or [])

    async def _arcgis_count(self, url: str, params: dict[str, str]) -> int:
        """Return ``count`` from an ArcGIS ``returnCountOnly=true`` query."""
        merged = dict(params)
        merged["returnCountOnly"] = "true"
        merged["f"] = "json"
        payload = await self._request("GET", url, params=merged)
        if not isinstance(payload, dict):
            raise LoganApiError(f"Unexpected ArcGIS count payload from {url}")
        if "error" in payload:
            message = (payload["error"] or {}).get("message", "ArcGIS count error")
            raise LoganApiError(f"ArcGIS error from {url}: {message}")
        raw = payload.get("count")
        return int(raw) if isinstance(raw, (int, float)) else 0

    # ------------------------------------------------------------------
    # Waste collection
    # ------------------------------------------------------------------

    async def fetch_waste_property(self, address: str) -> WasteProperty | None:
        """Look up bin day, recycling week, and green waste week by address."""
        features = await self._arcgis_query(
            URL_WASTE,
            {
                "where": build_where_clause(address),
                "outFields": _WASTE_OUT_FIELDS,
                "returnGeometry": "false",
                "resultRecordCount": "5",
            },
        )
        if not features:
            return None
        return parse_waste_feature(features[0].get("attributes") or {})

    async def fetch_waste_for_point(
        self, lat: float, lon: float
    ) -> WasteProperty | None:
        """Return the nearest bin-collection property within 150 m of a point."""
        features = await self._arcgis_query(
            URL_WASTE,
            {
                "geometry": f"{lon},{lat}",
                "geometryType": "esriGeometryPoint",
                "inSR": "4326",
                "distance": "150",
                "units": "esriSRUnit_Meter",
                "spatialRel": "esriSpatialRelIntersects",
                "outFields": _WASTE_OUT_FIELDS,
                "returnGeometry": "true",
                "outSR": "4326",
                "resultRecordCount": "10",
            },
        )
        if not features:
            return None
        best_attrs: dict[str, Any] | None = None
        best_dist = float("inf")
        for feat in features:
            centroid = feature_centroid(feat.get("geometry"))
            if centroid is None:
                continue
            dist = haversine_km(lat, lon, centroid[0], centroid[1])
            if dist < best_dist:
                best_dist = dist
                best_attrs = feat.get("attributes") or {}
        if best_attrs is None:
            best_attrs = features[0].get("attributes") or {}
        return parse_waste_feature(best_attrs)

    # ------------------------------------------------------------------
    # Emergency & live river telemetry
    # ------------------------------------------------------------------

    async def fetch_bushfire_warnings(
        self, lat: float, lon: float, radius_km: float
    ) -> list[BushfireWarning]:
        """Fetch live QFD bushfire warnings within *radius_km* of ``(lat, lon)``."""
        payload = await self._request("GET", URL_QFD_BUSHFIRE)
        if not isinstance(payload, dict):
            return []
        return parse_bushfire_geojson(payload, lat, lon, radius_km)

    async def fetch_nearest_river_gauge(
        self, lat: float, lon: float
    ) -> RiverGauge | None:
        """Fetch live WMIP Basin 145 water-level traces and return the nearest."""
        now_local = datetime.now(tz=_QLD_TZ)
        start_local = now_local - timedelta(hours=WMIP_LOOKBACK_HOURS)
        payload = await self._request(
            "POST",
            URL_WMIP_WEBSERVICE,
            json_body={
                "function": "get_ts_traces",
                "version": "1",
                "params": {
                    "site_list": ",".join(WMIP_LOGAN_STATIONS),
                    "datasource": "AT",
                    "varfrom": WMIP_VAR_WATER_LEVEL,
                    "varto": WMIP_VAR_WATER_LEVEL,
                    "start_time": start_local.strftime("%Y%m%d%H%M00"),
                    "end_time": now_local.strftime("%Y%m%d%H%M00"),
                    "data_type": "point",
                    "interval": "hour",
                    "multiplier": "1",
                },
            },
            timeout_seconds=WMIP_TIMEOUT_SECONDS,
        )
        if not isinstance(payload, dict):
            return None
        return parse_wmip_river_traces(payload, lat, lon)

    async def fetch_nearest_emergency_service(
        self, lat: float, lon: float
    ) -> EmergencyServiceFacility | None:
        """Return the nearest Logan emergency service facility."""
        features = await self._arcgis_query(
            URL_EMERGENCY_SERVICES,
            {
                "where": "1=1",
                "outFields": "NAME,FEATURETYPE,BUILDINGSTATUS",
                "returnGeometry": "true",
                "outSR": "4326",
                "resultRecordCount": "100",
            },
        )
        best: EmergencyServiceFacility | None = None
        for feat in features:
            centroid = feature_centroid(feat.get("geometry"))
            if centroid is None:
                continue
            dist = haversine_km(lat, lon, centroid[0], centroid[1])
            if best is not None and dist >= best.distance_km:
                continue
            attrs = feat.get("attributes") or {}
            best = EmergencyServiceFacility(
                name=_clean_str(attrs.get("NAME")) or "Emergency Service",
                facility_type=_clean_str(attrs.get("FEATURETYPE")),
                status=_clean_str(attrs.get("BUILDINGSTATUS")),
                latitude=centroid[0],
                longitude=centroid[1],
                distance_km=round(dist, 2),
            )
        return best

    # ------------------------------------------------------------------
    # Weather (BoM) & Seqwater dams
    # ------------------------------------------------------------------

    async def fetch_weather_observation(
        self, lat: float, lon: float
    ) -> WeatherObservation | None:
        """Fetch latest BoM AWS observation for the nearest station to Logan."""
        wmo_id, _, _, _ = select_nearest_bom_station(lat, lon)
        payload = await self._request("GET", URL_BOM_OBS.format(wmo_id=wmo_id))
        if not isinstance(payload, dict):
            return None
        return parse_bom_observation(payload, wmo_id, lat, lon)

    async def fetch_dam_levels(self) -> dict[str, DamLevel]:
        """Fetch Seqwater dam storage percentages for Logan/SEQ supply dams."""
        html_text = await self._request("GET", URL_SEQWATER_DAMS, expect="text")
        if not isinstance(html_text, str):
            return {}
        return parse_seqwater_dams_html(html_text)

    # ------------------------------------------------------------------
    # Planning & development applications
    # ------------------------------------------------------------------

    async def fetch_development_applications(
        self, lat: float, lon: float, radius_km: float
    ) -> list[DevelopmentApplication]:
        """Fetch undecided development applications within *radius_km*."""
        features = await self._arcgis_query(
            URL_UNDECIDED_DA,
            {
                "geometry": bbox_envelope_str(lat, lon, radius_km),
                "geometryType": "esriGeometryEnvelope",
                "inSR": "4326",
                "spatialRel": "esriSpatialRelIntersects",
                "outFields": (
                    "Application_Number,Application_Description,Application_Status,"
                    "Application_Decision_Status,Application_Lodgement_Date,"
                    "Application_Development_Type_De,Application_Assessment_Category,"
                    "Application_Property_Suburb,Application_Property_Division,"
                    "PDonline_Link,Latitude,Longitude"
                ),
                "returnGeometry": "true",
                "outSR": "4326",
                "resultRecordCount": "500",
            },
        )
        apps: list[DevelopmentApplication] = []
        for feat in features:
            attrs = feat.get("attributes") or {}
            feat_lat = _clean_float(attrs.get("Latitude"))
            feat_lon = _clean_float(attrs.get("Longitude"))
            if feat_lat is None or feat_lon is None:
                centroid = feature_centroid(feat.get("geometry"))
                if centroid is None:
                    continue
                feat_lat, feat_lon = centroid
            dist = haversine_km(lat, lon, feat_lat, feat_lon)
            if dist > radius_km:
                continue
            apps.append(
                DevelopmentApplication(
                    application_number=(
                        _clean_str(attrs.get("Application_Number")) or "Unknown"
                    ),
                    description=_clean_str(attrs.get("Application_Description")),
                    status=_clean_str(attrs.get("Application_Status")),
                    decision_status=_clean_str(
                        attrs.get("Application_Decision_Status")
                    ),
                    lodged_date=_format_arcgis_date(
                        attrs.get("Application_Lodgement_Date")
                    ),
                    app_type=_clean_str(attrs.get("Application_Development_Type_De")),
                    assessment_category=_clean_str(
                        attrs.get("Application_Assessment_Category")
                    ),
                    suburb=_clean_str(attrs.get("Application_Property_Suburb")),
                    division=_clean_str(attrs.get("Application_Property_Division")),
                    tracker_url=_clean_str(attrs.get("PDonline_Link")),
                    latitude=feat_lat,
                    longitude=feat_lon,
                    distance_km=round(dist, 2),
                )
            )
        apps.sort(key=lambda item: item.distance_km)
        return apps

    async def fetch_operational_works(
        self, lat: float, lon: float, radius_km: float
    ) -> list[OperationalWorks]:
        """Fetch active operational works construction sites within *radius_km*."""
        features = await self._arcgis_query(
            URL_OPERATIONAL_WORKS,
            {
                "where": "OpWorks_CompletedDate IS NULL",
                "geometry": bbox_envelope_str(lat, lon, radius_km),
                "geometryType": "esriGeometryEnvelope",
                "inSR": "4326",
                "spatialRel": "esriSpatialRelIntersects",
                "outFields": (
                    "Application_Number,Description_of_Works,OpWorks_StartDate,"
                    "OpWorks_CompletedDate,Suburb,Division,Latitude,Longitude,"
                    "PDonline_Link"
                ),
                "returnGeometry": "true",
                "outSR": "4326",
                "resultRecordCount": "500",
            },
        )
        works: list[OperationalWorks] = []
        for feat in features:
            attrs = feat.get("attributes") or {}
            feat_lat = _clean_float(attrs.get("Latitude"))
            feat_lon = _clean_float(attrs.get("Longitude"))
            if feat_lat is None or feat_lon is None:
                centroid = feature_centroid(feat.get("geometry"))
                if centroid is None:
                    continue
                feat_lat, feat_lon = centroid
            dist = haversine_km(lat, lon, feat_lat, feat_lon)
            if dist > radius_km:
                continue
            works.append(
                OperationalWorks(
                    application_number=(
                        _clean_str(attrs.get("Application_Number")) or "Unknown"
                    ),
                    description=_clean_str(attrs.get("Description_of_Works")),
                    start_date=_format_arcgis_date(attrs.get("OpWorks_StartDate")),
                    completed_date=_format_arcgis_date(
                        attrs.get("OpWorks_CompletedDate")
                    ),
                    suburb=_clean_str(attrs.get("Suburb")),
                    division=_clean_str(attrs.get("Division")),
                    tracker_url=_clean_str(attrs.get("PDonline_Link")),
                    latitude=feat_lat,
                    longitude=feat_lon,
                    distance_km=round(dist, 2),
                )
            )
        works.sort(key=lambda item: item.distance_km)
        return works

    async def _fetch_recent_application_count(
        self, url: str, lat: float, lon: float, radius_km: float
    ) -> int:
        """Count current-year applications in the configured bounding box."""
        year = datetime.now(tz=_QLD_TZ).year
        return await self._arcgis_count(
            url,
            {
                "where": f"Application_Lodged_Year >= {year}",
                "geometry": bbox_envelope_str(lat, lon, radius_km),
                "geometryType": "esriGeometryEnvelope",
                "inSR": "4326",
                "spatialRel": "esriSpatialRelIntersects",
            },
        )

    async def fetch_recent_decided_da_count(
        self, lat: float, lon: float, radius_km: float
    ) -> int:
        """Count decided development applications lodged this year nearby."""
        return await self._fetch_recent_application_count(
            URL_DECIDED_DA, lat, lon, radius_km
        )

    async def fetch_recent_building_works_count(
        self, lat: float, lon: float, radius_km: float
    ) -> int:
        """Count building works applications lodged this year nearby."""
        return await self._fetch_recent_application_count(
            URL_BUILDING_WORKS, lat, lon, radius_km
        )

    async def fetch_recent_plumbing_count(
        self, lat: float, lon: float, radius_km: float
    ) -> int:
        """Count plumbing applications lodged this year nearby."""
        return await self._fetch_recent_application_count(
            URL_PLUMBING_APPS, lat, lon, radius_km
        )

    # ------------------------------------------------------------------
    # Property profile & overlays
    # ------------------------------------------------------------------

    async def fetch_property_profile(
        self, lat: float, lon: float
    ) -> PropertyProfile | None:
        """Fetch LPS2015 planning scheme profile and overlays for a coordinate."""
        prop_task = self._arcgis_query(
            URL_PROPERTY_REPORT,
            {
                "geometry": f"{lon},{lat}",
                "geometryType": "esriGeometryPoint",
                "inSR": "4326",
                "spatialRel": "esriSpatialRelIntersects",
                "outFields": _PROPERTY_OUT_FIELDS,
                "returnGeometry": "false",
                "resultRecordCount": "1",
            },
        )
        suburb_task = self._arcgis_query(
            URL_SUBURBS,
            {
                "geometry": f"{lon},{lat}",
                "geometryType": "esriGeometryPoint",
                "inSR": "4326",
                "spatialRel": "esriSpatialRelIntersects",
                "outFields": "Locality",
                "returnGeometry": "false",
                "resultRecordCount": "1",
            },
        )
        gathered: tuple[
            list[dict[str, Any]] | BaseException,
            list[dict[str, Any]] | BaseException,
        ] = await asyncio.gather(prop_task, suburb_task, return_exceptions=True)
        prop_res, suburb_res = gathered
        suburb: str | None = None
        if not isinstance(suburb_res, BaseException) and suburb_res:
            suburb = _clean_str((suburb_res[0].get("attributes") or {}).get("Locality"))
        if isinstance(prop_res, BaseException):
            raise prop_res
        if not prop_res:
            return PropertyProfile(suburb=suburb) if suburb else None
        return parse_property_profile(prop_res[0].get("attributes") or {}, suburb)

    # ------------------------------------------------------------------
    # Community amenities (libraries, parks)
    # ------------------------------------------------------------------

    async def fetch_nearest_library(
        self, lat: float, lon: float
    ) -> NearbyLibrary | None:
        """Return the nearest Logan City Council library branch."""
        features = await self._arcgis_query(
            URL_LIBRARIES,
            {
                "where": "1=1",
                "outFields": (
                    "Name,Services,Access,Address,Lat,Long,Phone,"
                    "Monday,Tuesday,Wednesday,Thursday,Friday,Saturday,Sunday"
                ),
                "returnGeometry": "true",
                "outSR": "4326",
                "resultRecordCount": "50",
            },
        )
        best: NearbyLibrary | None = None
        for feat in features:
            lib = parse_library_feature(feat, lat, lon)
            if lib is None:
                continue
            if best is None or lib.distance_km < best.distance_km:
                best = lib
        return best

    async def fetch_nearest_park(self, lat: float, lon: float) -> NearbyPark | None:
        """Return the nearest active Logan City Council park (excluding cemeteries)."""
        features = await self._arcgis_query(
            URL_PARKS,
            {
                "where": (
                    "Park_Type IN ('Parks', 'Parks - Developer', 'LCC') "
                    "AND (Deleted IS NULL OR Deleted = 0)"
                ),
                "geometry": bbox_envelope_str(lat, lon, 10.0),
                "geometryType": "esriGeometryEnvelope",
                "inSR": "4326",
                "spatialRel": "esriSpatialRelIntersects",
                "outFields": "Park_Name,Location,Park_Type,Park_Area",
                "returnGeometry": "true",
                "outSR": "4326",
                "resultRecordCount": "500",
            },
        )
        best: NearbyPark | None = None
        for feat in features:
            centroid = feature_centroid(feat.get("geometry"))
            if centroid is None:
                continue
            dist = haversine_km(lat, lon, centroid[0], centroid[1])
            if best is not None and dist >= best.distance_km:
                continue
            attrs = feat.get("attributes") or {}
            best = NearbyPark(
                name=_clean_str(attrs.get("Park_Name")) or "Logan Park",
                location=_clean_str(attrs.get("Location")),
                park_type=_clean_str(attrs.get("Park_Type")),
                area_sqm=_clean_float(attrs.get("Park_Area")),
                latitude=centroid[0],
                longitude=centroid[1],
                distance_km=round(dist, 2),
            )
        return best

    # ------------------------------------------------------------------
    # Queensland public & school holidays
    # ------------------------------------------------------------------

    async def fetch_public_holidays(
        self, year: int | None = None
    ) -> list[HolidayEvent]:
        """Fetch Queensland public holidays for the current and following year."""
        base_year = year if year is not None else datetime.now(tz=_QLD_TZ).year
        results = await asyncio.gather(
            self._request("GET", URL_NAGER_HOLIDAYS.format(year=base_year)),
            self._request("GET", URL_NAGER_HOLIDAYS.format(year=base_year + 1)),
            return_exceptions=True,
        )
        combined: list[HolidayEvent] = []
        errors: list[BaseException] = []
        for res in results:
            if isinstance(res, BaseException):
                errors.append(res)
            elif isinstance(res, list):
                combined.extend(parse_nager_holidays(res))
        if not combined and len(errors) == len(results):
            raise errors[0]
        # Deduplicate across overlapping years and keep sorted order.
        unique: dict[tuple[date, str], HolidayEvent] = {
            (ev.start_date, ev.name): ev for ev in combined
        }
        return sorted(unique.values(), key=lambda ev: (ev.start_date, ev.name))

    async def fetch_school_holidays(self) -> list[HolidayEvent]:
        """Fetch Queensland state school holiday periods from the Education ICS."""
        ics_text = await self._request(
            "GET", URL_QLD_SCHOOL_HOLIDAYS_ICS, expect="text"
        )
        if not isinstance(ics_text, str):
            return []
        return parse_school_holidays_ics(ics_text)
