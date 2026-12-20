"""Shared fixtures and synthetic payloads for Logan City Council tests.

All street addresses, property keys, and lot/plan strings below are synthetic
placeholders modelled on verified public API schemas.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.logan.const import (
    CONF_ADDRESS,
    CONF_BUSHFIRE_RADIUS_KM,
    CONF_RADIUS_KM,
    CONF_ZONE,
    DOMAIN,
    LOCAL_TIMEZONE,
)
from custom_components.logan.models import (
    BushfireWarning,
    CommunityData,
    DamLevel,
    DevelopmentApplication,
    EmergencyData,
    EmergencyServiceFacility,
    EnvironmentData,
    HolidayEvent,
    NearbyLibrary,
    NearbyPark,
    OperationalWorks,
    PropertyProfile,
    RiverGauge,
    WasteProperty,
    WeatherObservation,
)

QLD_TZ = ZoneInfo(LOCAL_TIMEZONE)

SAMPLE_LAT = -27.6389
SAMPLE_LON = 153.1095
SAMPLE_ADDRESS = "100 SAMPLE STREET, LOGAN CENTRAL QLD 4114"

SAMPLE_WASTE_ATTRS: dict[str, Any] = {
    "Property_Key": "900001",
    "Start_Unit_Number": None,
    "End_Unit_Number": None,
    "Start_House_Number": "100",
    "End_House_Number": "102",
    "Street": "SAMPLE STREET",
    "Suburb": "LOGAN CENTRAL",
    "Postcode": 4114,
    "Formatted_Property_Address": SAMPLE_ADDRESS,
    "Collection_Day": "WED",
    "Recycling_Week": "Week 1",
    "Green_Waste_Week": "Week 2",
    "Latitude": str(SAMPLE_LAT),
    "Longitude": str(SAMPLE_LON),
}

SAMPLE_QFD_GEOJSON: dict[str, Any] = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "geometry": {
                "type": "Polygon",
                "coordinates": [
                    [
                        [153.12, -27.65],
                        [153.13, -27.65],
                        [153.13, -27.66],
                        [153.12, -27.66],
                        [153.12, -27.65],
                    ]
                ],
            },
            "properties": {
                "UniqueID": "WARN-9001",
                "WarningTitle": "AVOID SMOKE - Logan Reserve",
                "WarningLevel": "Advice",
                "CallToAction": "Avoid Smoke",
                "WarningText": "Smoke drifting across local roads.",
            },
        },
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [146.8, -19.25]},
            "properties": {
                "UniqueID": "WARN-FAR",
                "WarningTitle": "Far North Grass Fire",
                "WarningLevel": "Watch and Act",
            },
        },
    ],
}

SAMPLE_WMIP_RESPONSE: dict[str, Any] = {
    "error_num": 0,
    "return": {
        "traces": [
            {
                "site": "145014A",
                "error_num": 0,
                "site_details": {
                    "name": "Logan River at Yarrahappini",
                    "latitude": "-27.833618000",
                    "longitude": "152.987672000",
                },
                "trace": [
                    {"v": "1.750", "t": 20261220100000, "q": 130, "d": 1},
                    {"v": "1.766", "t": 20261220110000, "q": 130, "d": 1},
                    {"v": "0.000", "t": 20261220120000, "q": 255, "d": 1},
                ],
            },
            {
                "site": "145102B",
                "error_num": 0,
                "site_details": {
                    "name": "Albert River at Bromfleet",
                    "latitude": "-27.909154000",
                    "longitude": "153.106498000",
                },
                "trace": [
                    {"v": "0.297", "t": 20261220110001, "q": 130, "d": 1},
                ],
            },
            {
                "site": "145008A",
                "error_num": 125,
                "site_details": {},
                "trace": [],
            },
        ]
    },
}

SAMPLE_BOM_RESPONSE: dict[str, Any] = {
    "observations": {
        "header": [{"name": "Greenbank (Defence)"}],
        "data": [
            {
                "lat": -27.7,
                "lon": 153.0,
                "air_temp": 23.5,
                "rain_trace": "0.6",
                "rel_hum": 69,
                "wind_spd_kmh": 6,
                "gust_kmh": 13,
                "press": None,
                "local_date_time_full": "20261220113000",
            }
        ],
    }
}

SAMPLE_SEQWATER_HTML = """
<table>
  <tr>
    <td>
      <a href="/dams/wyaralong">Wyaralong</a>
      <a class="historical-link" href="/historic-dam-levels#source=130">History</a>
    </td>
    <td class="volume">102,883 ML</td>
    <td class="percent" data-sort-method="number">101.0%</td>
  </tr>
  <tr>
    <td>
      <a href="/dams/hinze">Hinze</a>
      <a class="historical-link" href="/historic-dam-levels#source=142">History</a>
    </td>
    <td class="percent">100.1%</td>
  </tr>
  <tr>
    <td>
      <a href="/dams/leslie-harrison">Leslie Harrison</a>
      <a class="historical-link" href="/historic-dam-levels#source=131">History</a>
    </td>
    <td class="percent">80.1%</td>
  </tr>
  <tr>
    <td>
      <a href="/dams/somerset">Somerset</a>
      <span class="tooltip hidden">
        Temporary FSL for <a href="/dams/somerset">Somerset Dam</a>
        and <a href="/dams/wivenhoe">Wivenhoe Dam</a>.
      </span>
      <a class="historical-link" href="/historic-dam-levels#source=127">History</a>
    </td>
    <td class="percent">79.9%</td>
  </tr>
  <tr>
    <td>
      <a href="/dams/wivenhoe">Wivenhoe</a>
      <span class="tooltip hidden">
        Temporary FSL for <a href="/dams/somerset">Somerset Dam</a>
        and <a href="/dams/wivenhoe">Wivenhoe Dam</a>.
      </span>
      <a class="historical-link" href="/historic-dam-levels#source=490">History</a>
    </td>
    <td class="percent">83.1%</td>
  </tr>
  <tr>
    <td>
      <a href="/dams/somerset">Somerset</a>
    </td>
    <td class="percent">0.1%</td>
    <td class="percent">99.9%</td>
  </tr>
  <tr>
    <td>
      <a href="/dams/wivenhoe">Wivenhoe</a>
    </td>
    <td class="percent">0.0%</td>
    <td class="percent">100.0%</td>
  </tr>
</table>
"""

SAMPLE_NAGER_HOLIDAYS: list[dict[str, Any]] = [
    {
        "date": "2026-01-01",
        "localName": "New Year's Day",
        "name": "New Year's Day",
        "global": True,
        "counties": None,
    },
    {
        "date": "2026-03-09",
        "localName": "Labour Day (VIC)",
        "name": "Labour Day",
        "global": False,
        "counties": ["AU-VIC"],
    },
    {
        "date": "2026-05-04",
        "localName": "Labour Day",
        "name": "Labour Day",
        "global": False,
        "counties": ["AU-QLD"],
    },
]

SAMPLE_QLD_ICS = "\r\n".join(
    [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "BEGIN:VEVENT",
        "DTSTART;VALUE=DATE:20260126",
        "DTEND;VALUE=DATE:20260127",
        "SUMMARY;LANGUAGE=en-au:Australia Day Public Holiday",
        "END:VEVENT",
        "BEGIN:VEVENT",
        "DTSTART;VALUE=DATE:20260122",
        "DTEND;VALUE=DATE:20260124",
        "SUMMARY;LANGUAGE=en-au:Staff Development Day/Student Free Day",
        "END:VEVENT",
        "BEGIN:VEVENT",
        "DTSTART;VALUE=DATE:20260403",
        "DTEND;VALUE=DATE:20260418",
        "SUMMARY;LANGUAGE=en-au:School Holidays",
        "DESCRIPTION:Autumn break\\, Queensland",
        "END:VEVENT",
        "BEGIN:VEVENT",
        "DTSTART;VALUE=DATE:20261214",
        "DTEND;VALUE=DATE:20270123",
        "SUMMARY;LANGUAGE=en-au:School Hol",
        " idays",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
)

SAMPLE_PROPERTY_ATTRS: dict[str, Any] = {
    "Division": "2",
    "PLAN_AREA": "3174",
    "Zone": "Low Density Residential",
    "Precinct": "Suburban",
    "Formatted_Lot_Plan": "1RP999999",
    "Property_Key": "900001",
    "OM_Text_0301B": "OM - 03.01 - Bushfire hazard - High potential",
    "OM_Text_0504A": "OM - 05.04 - Flood planning area 1",
    "OM_Text_0801A": "OM - 08.01 - Historical landslide area",
    "OM_Text_1401A": "OM - 14.01 - River waterway",
    "OM_Text_1402A": "OM - 14.02 - Major wetland",
    "OM_Text_1403A": "OM - 14.03 - Erosion prone areas",
    "OM_Text_0101A": "OM - 01.01 - Potential and actual acid sulphate soils <=5 m AHD",
    "OM_Text_0204A": "OM - 02.04 - Matters of state environmental significance",
}


def make_waste_property(**overrides: Any) -> WasteProperty:
    """Return a synthetic :class:`WasteProperty` instance."""
    defaults: dict[str, Any] = {
        "address": SAMPLE_ADDRESS,
        "bin_day": "WED",
        "recycle_week": "Week 1",
        "green_waste_week": "Week 2",
        "suburb": "LOGAN CENTRAL",
        "postcode": "4114",
        "street": "SAMPLE STREET",
        "house_no": "100-102",
        "unit_no": None,
        "property_key": "900001",
    }
    defaults.update(overrides)
    return WasteProperty(**defaults)


def make_emergency_data(**overrides: Any) -> EmergencyData:
    """Return a synthetic :class:`EmergencyData` snapshot."""
    defaults: dict[str, Any] = {
        "bushfire_warnings": (
            BushfireWarning(
                unique_id="WARN-9001",
                title="AVOID SMOKE - Logan Reserve",
                level="Advice",
                call_to_action="Avoid Smoke",
                text="Smoke drifting across local roads.",
                latitude=-27.655,
                longitude=153.125,
                distance_km=2.3,
            ),
        ),
        "river_gauge": RiverGauge(
            site_id="145014A",
            site_name="Logan River at Yarrahappini",
            water_level_m=1.766,
            last_reading_time=datetime(2026, 12, 20, 11, 0, tzinfo=QLD_TZ),
            latitude=-27.833618,
            longitude=152.987672,
            distance_km=24.8,
        ),
        "nearest_emergency_service": EmergencyServiceFacility(
            name="Logan Central Station",
            facility_type="Ambulance Station",
            status=None,
            latitude=-27.64,
            longitude=153.11,
            distance_km=0.13,
        ),
    }
    defaults.update(overrides)
    return EmergencyData(**defaults)


def make_environment_data(**overrides: Any) -> EnvironmentData:
    """Return a synthetic :class:`EnvironmentData` snapshot."""
    defaults: dict[str, Any] = {
        "weather": WeatherObservation(
            station_id="94419",
            name="Greenbank (Defence)",
            latitude=-27.7,
            longitude=153.0,
            distance_km=12.7,
            temperature_c=23.5,
            rain_trace_mm=0.6,
            humidity_pct=69.0,
            wind_speed_kmh=6.0,
            wind_gust_kmh=13.0,
            pressure_hpa=1020.0,
            observation_time=datetime(2026, 12, 20, 11, 30, tzinfo=QLD_TZ),
        ),
        "dams": {
            "wyaralong": DamLevel("wyaralong", "Wyaralong", 101.0, "130"),
            "hinze": DamLevel("hinze", "Hinze", 100.1, "109"),
            "leslie_harrison": DamLevel(
                "leslie_harrison", "Leslie Harrison", 80.1, None
            ),
            "wivenhoe": DamLevel("wivenhoe", "Wivenhoe", 83.1, "129"),
            "somerset": DamLevel("somerset", "Somerset", 79.9, None),
        },
    }
    defaults.update(overrides)
    return EnvironmentData(**defaults)


def make_community_data(**overrides: Any) -> CommunityData:
    """Return a synthetic :class:`CommunityData` snapshot."""
    defaults: dict[str, Any] = {
        "waste": make_waste_property(),
        "development_applications": (
            DevelopmentApplication(
                application_number="OW/185/2025",
                description="Minor Change",
                status="Pending Confirmation Notice",
                decision_status="Undecided",
                lodged_date="2026-12-18",
                app_type="Operational Work",
                assessment_category="Code Assessable",
                suburb="LOGAN CENTRAL",
                division="2",
                tracker_url="https://devet.loganhub.com.au/#/applications/OW-185-2025",
                latitude=-27.641,
                longitude=153.112,
                distance_km=0.34,
            ),
        ),
        "operational_works": (
            OperationalWorks(
                application_number="OW/57/2026",
                description="Operational Work relating to RL/6/2025",
                start_date="2026-12-02",
                completed_date=None,
                suburb="HILLCREST",
                division="07",
                tracker_url="https://devet.loganhub.com.au/#/applications/OW-57-2026",
                latitude=-27.663,
                longitude=153.031,
                distance_km=8.2,
            ),
        ),
        "decided_da_count_recent": 12,
        "building_works_count_recent": 45,
        "plumbing_apps_count_recent": 9,
        "property_profile": PropertyProfile(
            division="2",
            suburb="LOGAN CENTRAL",
            plan_area="3174",
            planning_zone="Low Density Residential",
            zone_precinct="Suburban",
            lot_plan="1RP999999",
            property_key="900001",
            flood_hazard="Flood planning area 1",
            bushfire_hazard="Bushfire hazard - High potential",
            landslide_hazard="Historical landslide area",
            waterway_overlay="River waterway",
            wetland_overlay="Major wetland",
            erosion_overlay="Erosion prone areas",
            acid_sulphate_overlay="Potential and actual acid sulphate soils <=5 m AHD",
            biodiversity_overlay="Matters of state environmental significance",
        ),
        "nearest_library": NearbyLibrary(
            name="Logan Central Library",
            address="26 Wilbur Street, Logan Central, Qld, 4114",
            services="Library, Public Internet",
            access="Wheelchair access",
            phone="(07) 3412 4100",
            hours={"Monday": "9am - 5pm"},
            latitude=-27.638,
            longitude=153.108,
            distance_km=0.18,
        ),
        "nearest_park": NearbyPark(
            name="Civic Park",
            location="Logan Central",
            park_type="Parks",
            area_sqm=5400.0,
            latitude=-27.637,
            longitude=153.111,
            distance_km=0.26,
        ),
        "public_holidays": (
            HolidayEvent(
                "Christmas Day", date(2026, 12, 25), date(2026, 12, 26), "public"
            ),
            HolidayEvent(
                "New Year's Day", date(2027, 1, 1), date(2027, 1, 2), "public"
            ),
        ),
        "school_holidays": (
            HolidayEvent(
                "School Holidays",
                date(2026, 12, 14),
                date(2027, 1, 23),
                "school",
                "Queensland state school holidays",
            ),
        ),
    }
    defaults.update(overrides)
    return CommunityData(**defaults)


@pytest.fixture(autouse=True)
def _auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable custom integrations for all Home Assistant tests."""


@pytest.fixture
def mock_zone(hass: HomeAssistant) -> None:
    """Register a synthetic ``zone.home`` state in Logan Central."""
    hass.states.async_set(
        "zone.home",
        "0",
        {
            "friendly_name": "Home",
            "latitude": SAMPLE_LAT,
            "longitude": SAMPLE_LON,
            "radius": 100,
        },
    )


@pytest.fixture
def mock_config_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Create and register a MockConfigEntry for Logan City Council."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Logan City Council (Home)",
        unique_id="zone.home_100 sample street, logan central qld 4114",
        data={
            CONF_ZONE: "zone.home",
            CONF_RADIUS_KM: 5.0,
            CONF_BUSHFIRE_RADIUS_KM: 25.0,
            CONF_ADDRESS: SAMPLE_ADDRESS,
        },
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def mock_client() -> MagicMock:
    """Return a mock LoganClient preloaded with synthetic domain data."""
    emergency = make_emergency_data()
    env = make_environment_data()
    community = make_community_data()

    client = MagicMock()
    client.fetch_waste_property = AsyncMock(return_value=community.waste)
    client.fetch_waste_for_point = AsyncMock(return_value=community.waste)
    client.fetch_bushfire_warnings = AsyncMock(
        return_value=list(emergency.bushfire_warnings)
    )
    client.fetch_nearest_river_gauge = AsyncMock(return_value=emergency.river_gauge)
    client.fetch_nearest_emergency_service = AsyncMock(
        return_value=emergency.nearest_emergency_service
    )
    client.fetch_weather_observation = AsyncMock(return_value=env.weather)
    client.fetch_dam_levels = AsyncMock(return_value=dict(env.dams))
    client.fetch_development_applications = AsyncMock(
        return_value=list(community.development_applications)
    )
    client.fetch_operational_works = AsyncMock(
        return_value=list(community.operational_works)
    )
    client.fetch_recent_decided_da_count = AsyncMock(
        return_value=community.decided_da_count_recent
    )
    client.fetch_recent_building_works_count = AsyncMock(
        return_value=community.building_works_count_recent
    )
    client.fetch_recent_plumbing_count = AsyncMock(
        return_value=community.plumbing_apps_count_recent
    )
    client.fetch_property_profile = AsyncMock(return_value=community.property_profile)
    client.fetch_nearest_library = AsyncMock(return_value=community.nearest_library)
    client.fetch_nearest_park = AsyncMock(return_value=community.nearest_park)
    client.fetch_public_holidays = AsyncMock(
        return_value=list(community.public_holidays)
    )
    client.fetch_school_holidays = AsyncMock(
        return_value=list(community.school_holidays)
    )
    return client
