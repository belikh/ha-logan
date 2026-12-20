"""Sensor platform for the Logan City Council integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfLength,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from . import LoganConfigEntry
from .const import (
    DEVICE_COMMUNITY,
    DEVICE_EMERGENCY,
    DEVICE_ENVIRONMENT,
    DEVICE_PLANNING,
    DEVICE_PROPERTY,
    DEVICE_WASTE,
    LOCAL_TIMEZONE,
)
from .entity import LoganEntity
from .models import (
    BushfireWarning,
    CommunityData,
    EmergencyData,
    EnvironmentData,
)
from .waste import (
    collection_type,
    next_collection_date,
    next_green_waste_date,
    next_recycle_date,
    normalise_weekday,
    this_week_bins,
)

DEVICE_NAME_WASTE = "Logan Waste"
DEVICE_NAME_EMERGENCY = "Logan Emergency"
DEVICE_NAME_ENVIRONMENT = "Logan Weather & Water"
DEVICE_NAME_PLANNING = "Logan Planning"
DEVICE_NAME_COMMUNITY = "Logan Community"
DEVICE_NAME_PROPERTY = "Logan Property Profile"
_QLD_TZ = ZoneInfo(LOCAL_TIMEZONE)


@dataclass(frozen=True, kw_only=True)
class LoganSensorDescription[DataT](SensorEntityDescription):
    """Describe a Logan City Council sensor entity."""

    device_group: str
    device_name: str
    value_fn: Callable[[DataT], StateType | date | datetime]
    attrs_fn: Callable[[DataT], dict[str, Any]] | None = None


def _today() -> date:
    """Return today's date in Queensland local time (``Australia/Brisbane``)."""
    return dt_util.now(_QLD_TZ).date()


def _bushfire_severity_rank(level: str) -> int:
    """Rank QFD bushfire warning levels from lowest to highest severity."""
    lowered = level.lower()
    if "emergency" in lowered:
        return 3
    if "watch" in lowered:
        return 2
    if "advice" in lowered:
        return 1
    return 0


def _highest_bushfire_level(warnings: tuple[BushfireWarning, ...]) -> str | None:
    """Return the highest-severity warning level among active warnings."""
    if not warnings:
        return None
    return max(warnings, key=lambda item: _bushfire_severity_rank(item.level)).level


def _next_bin_value(data: CommunityData) -> date | None:
    """Return the next general waste collection date."""
    if data.waste is None:
        return None
    return next_collection_date(data.waste.bin_day, _today())


def _next_bin_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the next bin collection sensor."""
    if data.waste is None:
        return {
            "bin_day": None,
            "bins": [],
            "recycle_week": None,
            "green_waste_week": None,
            "days_until": None,
            "address": None,
            "suburb": None,
        }
    today = _today()
    nxt = next_collection_date(data.waste.bin_day, today)
    bins = list(
        this_week_bins(
            data.waste.bin_day,
            data.waste.recycle_week,
            data.waste.green_waste_week,
            today,
        )
    )
    return {
        "bin_day": normalise_weekday(data.waste.bin_day) or data.waste.bin_day,
        "bins": bins,
        "recycle_week": data.waste.recycle_week,
        "green_waste_week": data.waste.green_waste_week,
        "days_until": (nxt - today).days if nxt is not None else None,
        "address": data.waste.address,
        "suburb": data.waste.suburb,
        "postcode": data.waste.postcode,
    }


def _next_recycle_value(data: CommunityData) -> date | None:
    """Return the next recycling collection date."""
    if data.waste is None:
        return None
    return next_recycle_date(data.waste.bin_day, data.waste.recycle_week, _today())


def _next_green_waste_value(data: CommunityData) -> date | None:
    """Return the next green waste collection date (if subscribed)."""
    if data.waste is None:
        return None
    return next_green_waste_date(
        data.waste.bin_day, data.waste.green_waste_week, _today()
    )


def _bin_day_value(data: CommunityData) -> str | None:
    """Return the canonical weekday name for kerbside collection."""
    if data.waste is None or not data.waste.bin_day:
        return None
    return normalise_weekday(data.waste.bin_day) or data.waste.bin_day


def _this_week_bins_value(data: CommunityData) -> str | None:
    """Return a concise label describing the next upcoming bin collection."""
    if data.waste is None or not data.waste.bin_day:
        return None
    return collection_type(
        data.waste.bin_day,
        data.waste.recycle_week,
        data.waste.green_waste_week,
        _today(),
    )


def _bushfire_attrs(data: EmergencyData) -> dict[str, Any]:
    """Return attributes summarising nearby QFD bushfire warnings."""
    warnings = data.bushfire_warnings
    return {
        "highest_level": _highest_bushfire_level(warnings),
        "warnings": [
            {
                "id": w.unique_id,
                "title": w.title,
                "level": w.level,
                "call_to_action": w.call_to_action,
                "distance_km": w.distance_km,
            }
            for w in warnings[:10]
        ],
    }


def _river_attrs(data: EmergencyData) -> dict[str, Any]:
    """Return metadata for the nearest live WMIP river gauge."""
    gauge = data.river_gauge
    if gauge is None:
        return {}
    return {
        "site_id": gauge.site_id,
        "site_name": gauge.site_name,
        "distance_km": gauge.distance_km,
        "last_reading_time": (
            gauge.last_reading_time.isoformat() if gauge.last_reading_time else None
        ),
    }


def _emergency_service_attrs(data: EmergencyData) -> dict[str, Any]:
    """Return metadata for the nearest Logan emergency service facility."""
    svc = data.nearest_emergency_service
    if svc is None:
        return {}
    return {
        "facility_type": svc.facility_type,
        "status": svc.status,
        "distance_km": svc.distance_km,
    }


def _weather_attrs(data: EnvironmentData) -> dict[str, Any]:
    """Return BoM station metadata attributes."""
    obs = data.weather
    if obs is None:
        return {}
    return {
        "station_id": obs.station_id,
        "station_name": obs.name,
        "distance_km": obs.distance_km,
        "observation_time": (
            obs.observation_time.isoformat() if obs.observation_time else None
        ),
    }


def _dam_description(
    key: str, translation_key: str, dam_key: str
) -> LoganSensorDescription[EnvironmentData]:
    """Build a Seqwater dam percentage sensor description."""

    def _value(data: EnvironmentData) -> float | None:
        dam = data.dams.get(dam_key)
        return dam.percentage if dam is not None else None

    def _attrs(data: EnvironmentData) -> dict[str, Any]:
        dam = data.dams.get(dam_key)
        if dam is None:
            return {}
        return {"dam_name": dam.name, "source_id": dam.source_id}

    return LoganSensorDescription[EnvironmentData](
        key=key,
        translation_key=translation_key,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:water-percent",
        device_group=DEVICE_ENVIRONMENT,
        device_name=DEVICE_NAME_ENVIRONMENT,
        value_fn=_value,
        attrs_fn=_attrs,
    )


def _da_attrs(data: CommunityData) -> dict[str, Any]:
    """Return summary attributes for nearby undecided development applications."""
    apps = data.development_applications
    return {
        "applications": [
            {
                "application_number": app.application_number,
                "type": app.app_type,
                "status": app.status,
                "assessment_category": app.assessment_category,
                "description": app.description,
                "suburb": app.suburb,
                "division": app.division,
                "lodged_date": app.lodged_date,
                "distance_km": app.distance_km,
                "tracker_url": app.tracker_url,
            }
            for app in apps[:10]
        ]
    }


def _op_works_attrs(data: CommunityData) -> dict[str, Any]:
    """Return summary attributes for nearby active operational works."""
    works = data.operational_works
    return {
        "works": [
            {
                "application_number": item.application_number,
                "description": item.description,
                "start_date": item.start_date,
                "suburb": item.suburb,
                "division": item.division,
                "distance_km": item.distance_km,
                "tracker_url": item.tracker_url,
            }
            for item in works[:10]
        ]
    }


def _library_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the nearest Logan library branch."""
    lib = data.nearest_library
    if lib is None:
        return {}
    return {
        "address": lib.address,
        "services": lib.services,
        "access": lib.access,
        "phone": lib.phone,
        "hours": lib.hours,
        "distance_km": lib.distance_km,
    }


def _park_attrs(data: CommunityData) -> dict[str, Any]:
    """Return attributes for the nearest Logan park."""
    park = data.nearest_park
    if park is None:
        return {}
    return {
        "location": park.location,
        "park_type": park.park_type,
        "area_sqm": park.area_sqm,
        "distance_km": park.distance_km,
    }


def _division_attrs(data: CommunityData) -> dict[str, Any]:
    """Return property division and suburb attributes."""
    prof = data.property_profile
    if prof is None:
        return {}
    return {
        "suburb": prof.suburb,
        "plan_area": prof.plan_area,
        "lot_plan": prof.lot_plan,
        "property_key": prof.property_key,
    }


def _planning_zone_attrs(data: CommunityData) -> dict[str, Any]:
    """Return LPS2015 planning zone and overlay attributes."""
    prof = data.property_profile
    if prof is None:
        return {}
    return {
        "zone_precinct": prof.zone_precinct,
        "plan_area": prof.plan_area,
        "flood_hazard": prof.flood_hazard,
        "bushfire_hazard": prof.bushfire_hazard,
        "landslide_hazard": prof.landslide_hazard,
        "waterway_overlay": prof.waterway_overlay,
        "wetland_overlay": prof.wetland_overlay,
        "erosion_overlay": prof.erosion_overlay,
        "acid_sulphate_overlay": prof.acid_sulphate_overlay,
        "biodiversity_overlay": prof.biodiversity_overlay,
    }


EMERGENCY_SENSORS: tuple[LoganSensorDescription[EmergencyData], ...] = (
    LoganSensorDescription[EmergencyData](
        key="bushfire_warnings",
        translation_key="bushfire_warnings",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:fire-alert",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=lambda data: len(data.bushfire_warnings),
        attrs_fn=_bushfire_attrs,
    ),
    LoganSensorDescription[EmergencyData](
        key="nearest_river_level",
        translation_key="nearest_river_level",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:waves",
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=lambda data: (
            data.river_gauge.water_level_m if data.river_gauge is not None else None
        ),
        attrs_fn=_river_attrs,
    ),
    LoganSensorDescription[EmergencyData](
        key="nearest_emergency_service",
        translation_key="nearest_emergency_service",
        icon="mdi:ambulance",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_group=DEVICE_EMERGENCY,
        device_name=DEVICE_NAME_EMERGENCY,
        value_fn=lambda data: (
            data.nearest_emergency_service.name
            if data.nearest_emergency_service is not None
            else None
        ),
        attrs_fn=_emergency_service_attrs,
    ),
)

ENVIRONMENT_SENSORS: tuple[LoganSensorDescription[EnvironmentData], ...] = (
    LoganSensorDescription[EnvironmentData](
        key="bom_temperature",
        translation_key="bom_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_ENVIRONMENT,
        device_name=DEVICE_NAME_ENVIRONMENT,
        value_fn=lambda data: (
            data.weather.temperature_c if data.weather is not None else None
        ),
        attrs_fn=_weather_attrs,
    ),
    LoganSensorDescription[EnvironmentData](
        key="bom_rain_since_9am",
        translation_key="bom_rain_since_9am",
        device_class=SensorDeviceClass.PRECIPITATION,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        device_group=DEVICE_ENVIRONMENT,
        device_name=DEVICE_NAME_ENVIRONMENT,
        value_fn=lambda data: (
            data.weather.rain_trace_mm if data.weather is not None else None
        ),
        attrs_fn=_weather_attrs,
    ),
    LoganSensorDescription[EnvironmentData](
        key="bom_humidity",
        translation_key="bom_humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_ENVIRONMENT,
        device_name=DEVICE_NAME_ENVIRONMENT,
        value_fn=lambda data: (
            data.weather.humidity_pct if data.weather is not None else None
        ),
        attrs_fn=_weather_attrs,
    ),
    LoganSensorDescription[EnvironmentData](
        key="bom_wind_speed",
        translation_key="bom_wind_speed",
        device_class=SensorDeviceClass.WIND_SPEED,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_ENVIRONMENT,
        device_name=DEVICE_NAME_ENVIRONMENT,
        value_fn=lambda data: (
            data.weather.wind_speed_kmh if data.weather is not None else None
        ),
        attrs_fn=_weather_attrs,
    ),
    LoganSensorDescription[EnvironmentData](
        key="bom_wind_gust",
        translation_key="bom_wind_gust",
        device_class=SensorDeviceClass.WIND_SPEED,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_ENVIRONMENT,
        device_name=DEVICE_NAME_ENVIRONMENT,
        value_fn=lambda data: (
            data.weather.wind_gust_kmh if data.weather is not None else None
        ),
        attrs_fn=_weather_attrs,
    ),
    LoganSensorDescription[EnvironmentData](
        key="bom_pressure",
        translation_key="bom_pressure",
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.HPA,
        state_class=SensorStateClass.MEASUREMENT,
        device_group=DEVICE_ENVIRONMENT,
        device_name=DEVICE_NAME_ENVIRONMENT,
        value_fn=lambda data: (
            data.weather.pressure_hpa if data.weather is not None else None
        ),
        attrs_fn=_weather_attrs,
    ),
    _dam_description("dam_wyaralong", "dam_wyaralong", "wyaralong"),
    _dam_description("dam_hinze", "dam_hinze", "hinze"),
    _dam_description("dam_leslie_harrison", "dam_leslie_harrison", "leslie_harrison"),
    _dam_description("dam_wivenhoe", "dam_wivenhoe", "wivenhoe"),
    _dam_description("dam_somerset", "dam_somerset", "somerset"),
)

COMMUNITY_SENSORS: tuple[LoganSensorDescription[CommunityData], ...] = (
    LoganSensorDescription[CommunityData](
        key="next_bin_collection",
        translation_key="next_bin_collection",
        device_class=SensorDeviceClass.DATE,
        icon="mdi:trash-can-outline",
        device_group=DEVICE_WASTE,
        device_name=DEVICE_NAME_WASTE,
        value_fn=_next_bin_value,
        attrs_fn=_next_bin_attrs,
    ),
    LoganSensorDescription[CommunityData](
        key="next_recycling_collection",
        translation_key="next_recycling_collection",
        device_class=SensorDeviceClass.DATE,
        icon="mdi:recycle",
        device_group=DEVICE_WASTE,
        device_name=DEVICE_NAME_WASTE,
        value_fn=_next_recycle_value,
        attrs_fn=_next_bin_attrs,
    ),
    LoganSensorDescription[CommunityData](
        key="next_green_waste_collection",
        translation_key="next_green_waste_collection",
        device_class=SensorDeviceClass.DATE,
        icon="mdi:leaf",
        device_group=DEVICE_WASTE,
        device_name=DEVICE_NAME_WASTE,
        value_fn=_next_green_waste_value,
        attrs_fn=_next_bin_attrs,
    ),
    LoganSensorDescription[CommunityData](
        key="bin_day",
        translation_key="bin_day",
        icon="mdi:calendar-week",
        device_group=DEVICE_WASTE,
        device_name=DEVICE_NAME_WASTE,
        value_fn=_bin_day_value,
    ),
    LoganSensorDescription[CommunityData](
        key="this_week_bins",
        translation_key="this_week_bins",
        icon="mdi:dump-truck",
        device_group=DEVICE_WASTE,
        device_name=DEVICE_NAME_WASTE,
        value_fn=_this_week_bins_value,
        attrs_fn=_next_bin_attrs,
    ),
    LoganSensorDescription[CommunityData](
        key="development_applications",
        translation_key="development_applications",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:home-city-outline",
        device_group=DEVICE_PLANNING,
        device_name=DEVICE_NAME_PLANNING,
        value_fn=lambda data: len(data.development_applications),
        attrs_fn=_da_attrs,
    ),
    LoganSensorDescription[CommunityData](
        key="operational_works",
        translation_key="operational_works",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:excavator",
        device_group=DEVICE_PLANNING,
        device_name=DEVICE_NAME_PLANNING,
        value_fn=lambda data: len(data.operational_works),
        attrs_fn=_op_works_attrs,
    ),
    LoganSensorDescription[CommunityData](
        key="decided_da_count_recent",
        translation_key="decided_da_count_recent",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:check-decagram-outline",
        device_group=DEVICE_PLANNING,
        device_name=DEVICE_NAME_PLANNING,
        value_fn=lambda data: data.decided_da_count_recent,
    ),
    LoganSensorDescription[CommunityData](
        key="building_works_count_recent",
        translation_key="building_works_count_recent",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:hammer-wrench",
        device_group=DEVICE_PLANNING,
        device_name=DEVICE_NAME_PLANNING,
        value_fn=lambda data: data.building_works_count_recent,
    ),
    LoganSensorDescription[CommunityData](
        key="plumbing_apps_count_recent",
        translation_key="plumbing_apps_count_recent",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:pipe-wrench",
        device_group=DEVICE_PLANNING,
        device_name=DEVICE_NAME_PLANNING,
        value_fn=lambda data: data.plumbing_apps_count_recent,
    ),
    LoganSensorDescription[CommunityData](
        key="nearest_library",
        translation_key="nearest_library",
        icon="mdi:library",
        device_group=DEVICE_COMMUNITY,
        device_name=DEVICE_NAME_COMMUNITY,
        value_fn=lambda data: (
            data.nearest_library.name if data.nearest_library is not None else None
        ),
        attrs_fn=_library_attrs,
    ),
    LoganSensorDescription[CommunityData](
        key="nearest_park",
        translation_key="nearest_park",
        icon="mdi:tree-outline",
        device_group=DEVICE_COMMUNITY,
        device_name=DEVICE_NAME_COMMUNITY,
        value_fn=lambda data: (
            data.nearest_park.name if data.nearest_park is not None else None
        ),
        attrs_fn=_park_attrs,
    ),
    LoganSensorDescription[CommunityData](
        key="council_division",
        translation_key="council_division",
        icon="mdi:map-marker-radius-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_group=DEVICE_PROPERTY,
        device_name=DEVICE_NAME_PROPERTY,
        value_fn=lambda data: (
            data.property_profile.division
            if data.property_profile is not None
            else None
        ),
        attrs_fn=_division_attrs,
    ),
    LoganSensorDescription[CommunityData](
        key="planning_zone",
        translation_key="planning_zone",
        icon="mdi:map-legend",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_group=DEVICE_PROPERTY,
        device_name=DEVICE_NAME_PROPERTY,
        value_fn=lambda data: (
            data.property_profile.planning_zone
            if data.property_profile is not None
            else None
        ),
        attrs_fn=_planning_zone_attrs,
    ),
)


class LoganSensor[DataT](LoganEntity[DataUpdateCoordinator[DataT]], SensorEntity):
    """Coordinator-backed sensor entity for Logan City Council."""

    entity_description: LoganSensorDescription[DataT]

    def __init__(
        self,
        coordinator: DataUpdateCoordinator[DataT],
        entry_id: str,
        description: LoganSensorDescription[DataT],
    ) -> None:
        """Initialise the sensor from its entity description."""
        super().__init__(
            coordinator=coordinator,
            entry_id=entry_id,
            group_key=description.device_group,
            device_name=description.device_name,
            unique_suffix=description.key,
        )
        self.entity_description = description

    @property
    def native_value(self) -> StateType | date | datetime:
        """Return the sensor value from the latest coordinator snapshot."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra state attributes for the sensor."""
        if self.coordinator.data is None or self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LoganConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Logan City Council sensor entities from a config entry."""
    runtime = entry.runtime_data
    entities: list[SensorEntity] = [
        *(
            LoganSensor(runtime.emergency, entry.entry_id, desc)
            for desc in EMERGENCY_SENSORS
        ),
        *(
            LoganSensor(runtime.environment, entry.entry_id, desc)
            for desc in ENVIRONMENT_SENSORS
        ),
        *(
            LoganSensor(runtime.community, entry.entry_id, desc)
            for desc in COMMUNITY_SENSORS
        ),
    ]
    async_add_entities(entities)
