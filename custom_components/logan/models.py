"""Domain data models for the City of Logan integration."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .client import LoganClient
    from .coordinator import (
        CommunityCoordinator,
        EmergencyCoordinator,
        EnvironmentCoordinator,
    )


@dataclass(frozen=True)
class WasteProperty:
    """Waste collection metadata for a single Logan property."""

    address: str
    bin_day: str | None = None
    recycle_week: str | None = None
    green_waste_week: str | None = None
    suburb: str | None = None
    postcode: str | None = None
    street: str | None = None
    house_no: str | None = None
    unit_no: str | None = None
    property_key: str | None = None


@dataclass(frozen=True)
class WasteEvent:
    """One scheduled kerbside waste collection event for calendar display."""

    start_date: date
    end_date: date
    summary: str
    description: str
    bins: tuple[str, ...]


@dataclass(frozen=True)
class RiverGauge:
    """Nearest live Queensland WMIP stream/river water-level gauge."""

    site_id: str
    site_name: str
    water_level_m: float | None
    last_reading_time: datetime | None
    latitude: float
    longitude: float
    distance_km: float


@dataclass(frozen=True)
class WeatherObservation:
    """Nearest live Bureau of Meteorology AWS observation."""

    station_id: str
    name: str
    latitude: float
    longitude: float
    distance_km: float
    temperature_c: float | None = None
    rain_trace_mm: float | None = None
    humidity_pct: float | None = None
    wind_speed_kmh: float | None = None
    wind_gust_kmh: float | None = None
    pressure_hpa: float | None = None
    observation_time: datetime | None = None


@dataclass(frozen=True)
class BushfireWarning:
    """Active Queensland Fire Department bushfire warning."""

    unique_id: str
    title: str
    level: str
    call_to_action: str | None
    text: str | None
    latitude: float
    longitude: float
    distance_km: float


@dataclass(frozen=True)
class EmergencyServiceFacility:
    """Nearest Logan emergency service station (fire, ambulance, SES, police)."""

    name: str
    facility_type: str | None
    status: str | None
    latitude: float
    longitude: float
    distance_km: float


@dataclass(frozen=True)
class DamLevel:
    """Seqwater dam storage level percentage."""

    key: str
    name: str
    percentage: float
    source_id: str | None = None


@dataclass(frozen=True)
class HolidayEvent:
    """Queensland public holiday or state school holiday period."""

    name: str
    start_date: date
    end_date: date
    kind: str
    description: str = ""


@dataclass(frozen=True)
class DevelopmentApplication:
    """Nearby Logan City Council development application."""

    application_number: str
    description: str | None
    status: str | None
    decision_status: str | None
    lodged_date: str | None
    app_type: str | None
    assessment_category: str | None
    suburb: str | None
    division: str | None
    tracker_url: str | None
    latitude: float
    longitude: float
    distance_km: float


@dataclass(frozen=True)
class OperationalWorks:
    """Nearby active Logan City Council operational works construction site."""

    application_number: str
    description: str | None
    start_date: str | None
    completed_date: str | None
    suburb: str | None
    division: str | None
    tracker_url: str | None
    latitude: float
    longitude: float
    distance_km: float


@dataclass(frozen=True)
class PropertyProfile:
    """Static spatial property profile and LPS2015 planning scheme overlays."""

    division: str | None = None
    suburb: str | None = None
    plan_area: str | None = None
    planning_zone: str | None = None
    zone_precinct: str | None = None
    lot_plan: str | None = None
    property_key: str | None = None
    flood_hazard: str | None = None
    bushfire_hazard: str | None = None
    landslide_hazard: str | None = None
    waterway_overlay: str | None = None
    wetland_overlay: str | None = None
    erosion_overlay: str | None = None
    acid_sulphate_overlay: str | None = None
    biodiversity_overlay: str | None = None


@dataclass(frozen=True)
class NearbyLibrary:
    """Nearest Logan City Council library branch."""

    name: str
    address: str | None
    services: str | None
    access: str | None
    phone: str | None
    hours: dict[str, str]
    latitude: float
    longitude: float
    distance_km: float


@dataclass(frozen=True)
class NearbyPark:
    """Nearest Logan City Council park."""

    name: str
    location: str | None
    park_type: str | None
    area_sqm: float | None
    latitude: float
    longitude: float
    distance_km: float


@dataclass(frozen=True)
class EmergencyData:
    """Aggregated fast-cadence emergency and river telemetry data."""

    bushfire_warnings: tuple[BushfireWarning, ...] = ()
    river_gauge: RiverGauge | None = None
    nearest_emergency_service: EmergencyServiceFacility | None = None


@dataclass(frozen=True)
class EnvironmentData:
    """Aggregated medium-cadence weather and Seqwater dam storage data."""

    weather: WeatherObservation | None = None
    dams: dict[str, DamLevel] = field(default_factory=dict)


@dataclass(frozen=True)
class CommunityData:
    """Aggregated slow-cadence waste, planning, property, amenity, and holiday data."""

    waste: WasteProperty | None = None
    development_applications: tuple[DevelopmentApplication, ...] = ()
    operational_works: tuple[OperationalWorks, ...] = ()
    decided_da_count_recent: int | None = None
    building_works_count_recent: int | None = None
    plumbing_apps_count_recent: int | None = None
    property_profile: PropertyProfile | None = None
    nearest_library: NearbyLibrary | None = None
    nearest_park: NearbyPark | None = None
    public_holidays: tuple[HolidayEvent, ...] = ()
    school_holidays: tuple[HolidayEvent, ...] = ()


@dataclass
class LoganRuntimeData:
    """Runtime data stored on the Home Assistant config entry."""

    client: LoganClient
    emergency: EmergencyCoordinator
    environment: EnvironmentCoordinator
    community: CommunityCoordinator
