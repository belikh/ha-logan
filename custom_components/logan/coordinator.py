"""Tiered DataUpdateCoordinators for Logan City Council."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import LoganClient
from .const import (
    CONF_ADDRESS,
    CONF_BUSHFIRE_RADIUS_KM,
    CONF_COMMUNITY_INTERVAL_HOURS,
    CONF_EMERGENCY_INTERVAL_MIN,
    CONF_ENVIRONMENT_INTERVAL_MIN,
    CONF_RADIUS_KM,
    CONF_SCAN_INTERVAL,
    CONF_ZONE,
    DEFAULT_BUSHFIRE_RADIUS_KM,
    DEFAULT_COMMUNITY_INTERVAL,
    DEFAULT_DAM_REFRESH_INTERVAL,
    DEFAULT_EMERGENCY_INTERVAL,
    DEFAULT_ENVIRONMENT_INTERVAL,
    DEFAULT_RADIUS_KM,
    DEFAULT_ZONE,
    DOMAIN,
)
from .models import (
    CommunityData,
    EmergencyData,
    EnvironmentData,
    WasteProperty,
)

_LOGGER = logging.getLogger(__name__)


def get_entry_option(entry: ConfigEntry, key: str, default: Any = None) -> Any:
    """Return a config setting where options always override data."""
    if key in entry.options and entry.options[key] is not None:
        return entry.options[key]
    if key in entry.data and entry.data[key] is not None:
        return entry.data[key]
    return default


def resolve_coordinates(hass: HomeAssistant, entry: ConfigEntry) -> tuple[float, float]:
    """Resolve ``(latitude, longitude)`` from the configured zone or HA home config.

    Always reads ``entry.options`` before ``entry.data``.
    """
    zone_entity = str(get_entry_option(entry, CONF_ZONE, DEFAULT_ZONE) or DEFAULT_ZONE)
    zone_state = hass.states.get(zone_entity)
    if zone_state is not None:
        raw_lat = zone_state.attributes.get("latitude")
        raw_lon = zone_state.attributes.get("longitude")
        if raw_lat is not None and raw_lon is not None:
            try:
                return (float(raw_lat), float(raw_lon))
            except (TypeError, ValueError):
                _LOGGER.debug(
                    "Invalid coordinates on %s; falling back to HA home coordinates",
                    zone_entity,
                )
    return (float(hass.config.latitude), float(hass.config.longitude))


def _float_option(entry: ConfigEntry, key: str, default: float) -> float:
    """Parse a positive float setting from options/data."""
    raw = get_entry_option(entry, key, default)
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


class EmergencyCoordinator(DataUpdateCoordinator[EmergencyData]):
    """Fast-cadence coordinator for QFD bushfires and emergency services."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: LoganClient,
    ) -> None:
        """Initialise the emergency coordinator."""
        interval_min = _float_option(
            entry,
            CONF_EMERGENCY_INTERVAL_MIN,
            DEFAULT_EMERGENCY_INTERVAL.total_seconds() / 60.0,
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_emergency",
            update_interval=timedelta(minutes=interval_min),
        )
        self.client = client

    @property
    def bushfire_radius_km(self) -> float:
        """Return configured bushfire warning radius in kilometres."""
        return _float_option(
            self.config_entry, CONF_BUSHFIRE_RADIUS_KM, DEFAULT_BUSHFIRE_RADIUS_KM
        )

    async def _async_update_data(self) -> EmergencyData:
        """Fetch live bushfire warnings, nearest river gauge, and emergency station."""
        lat, lon = resolve_coordinates(self.hass, self.config_entry)
        prev = self.data or EmergencyData()

        results = await asyncio.gather(
            self.client.fetch_bushfire_warnings(lat, lon, self.bushfire_radius_km),
            self.client.fetch_nearest_river_gauge(lat, lon),
            self.client.fetch_nearest_emergency_service(lat, lon),
            return_exceptions=True,
        )

        labels = (
            "bushfire_warnings",
            "river_gauge",
            "nearest_emergency_service",
        )
        failures = 0
        for label, res in zip(labels, results, strict=True):
            if isinstance(res, BaseException):
                failures += 1
                _LOGGER.warning("Logan emergency source %s failed: %s", label, res)

        if failures == len(results):
            raise UpdateFailed("All Logan emergency data sources failed")

        fire_res, river_res, svc_res = results
        return EmergencyData(
            bushfire_warnings=(
                prev.bushfire_warnings
                if isinstance(fire_res, BaseException)
                else tuple(fire_res)
            ),
            river_gauge=(
                prev.river_gauge if isinstance(river_res, BaseException) else river_res
            ),
            nearest_emergency_service=(
                prev.nearest_emergency_service
                if isinstance(svc_res, BaseException)
                else svc_res
            ),
        )


class EnvironmentCoordinator(DataUpdateCoordinator[EnvironmentData]):
    """Medium-cadence coordinator for BoM weather and Seqwater dam levels."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: LoganClient,
    ) -> None:
        """Initialise the environment coordinator."""
        interval_min = _float_option(
            entry,
            CONF_ENVIRONMENT_INTERVAL_MIN,
            DEFAULT_ENVIRONMENT_INTERVAL.total_seconds() / 60.0,
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_environment",
            update_interval=timedelta(minutes=interval_min),
        )
        self.client = client
        self._last_dams_fetch: datetime | None = None

    def _should_refresh_dams(self, prev: EnvironmentData) -> bool:
        """Return True if Seqwater dam levels are due for a refresh (every 6 h)."""
        if self._last_dams_fetch is None or not prev.dams:
            return True
        return (datetime.now(tz=UTC) - self._last_dams_fetch) >= (
            DEFAULT_DAM_REFRESH_INTERVAL
        )

    async def _async_update_data(self) -> EnvironmentData:
        """Fetch BoM observations and throttled Seqwater dam levels."""
        lat, lon = resolve_coordinates(self.hass, self.config_entry)
        prev = self.data or EnvironmentData()
        refresh_dams = self._should_refresh_dams(prev)

        coros: list[Any] = [self.client.fetch_weather_observation(lat, lon)]
        labels = ["weather"]
        if refresh_dams:
            coros.append(self.client.fetch_dam_levels())
            labels.append("dams")

        results = await asyncio.gather(*coros, return_exceptions=True)
        failures = 0
        for label, res in zip(labels, results, strict=True):
            if isinstance(res, BaseException):
                failures += 1
                _LOGGER.warning("Logan environment source %s failed: %s", label, res)

        if failures == len(results):
            raise UpdateFailed("All Logan environment data sources failed")

        weather_res = results[0]
        dams = prev.dams
        if refresh_dams:
            dam_res = results[1]
            if not isinstance(dam_res, BaseException):
                dams = dam_res
                self._last_dams_fetch = datetime.now(tz=UTC)

        return EnvironmentData(
            weather=(
                prev.weather if isinstance(weather_res, BaseException) else weather_res
            ),
            dams=dams,
        )


class CommunityCoordinator(DataUpdateCoordinator[CommunityData]):
    """Slow-cadence coordinator for waste, planning, property, amenities, holidays."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: LoganClient,
    ) -> None:
        """Initialise the community coordinator."""
        default_hours = DEFAULT_COMMUNITY_INTERVAL.total_seconds() / 3600.0
        if CONF_COMMUNITY_INTERVAL_HOURS in entry.options or (
            CONF_COMMUNITY_INTERVAL_HOURS in entry.data
        ):
            interval_hours = _float_option(
                entry, CONF_COMMUNITY_INTERVAL_HOURS, default_hours
            )
        else:
            interval_hours = _float_option(entry, CONF_SCAN_INTERVAL, default_hours)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_community",
            update_interval=timedelta(hours=interval_hours),
        )
        self.client = client

    @property
    def radius_km(self) -> float:
        """Return configured local proximity radius in kilometres."""
        return _float_option(self.config_entry, CONF_RADIUS_KM, DEFAULT_RADIUS_KM)

    @property
    def address(self) -> str | None:
        """Return configured waste address override, if any."""
        raw = get_entry_option(self.config_entry, CONF_ADDRESS)
        text = str(raw).strip() if raw else ""
        return text or None

    async def _fetch_waste(self, lat: float, lon: float) -> WasteProperty | None:
        """Resolve waste property by configured address or spatial point fallback."""
        if self.address:
            prop = await self.client.fetch_waste_property(self.address)
            if prop is not None:
                return prop
        return await self.client.fetch_waste_for_point(lat, lon)

    async def _async_update_data(self) -> CommunityData:
        """Fetch waste, planning, property profile, amenities, and holidays."""
        lat, lon = resolve_coordinates(self.hass, self.config_entry)
        prev = self.data or CommunityData()
        radius = self.radius_km

        batch_a, batch_b = await asyncio.gather(
            asyncio.gather(
                self._fetch_waste(lat, lon),
                self.client.fetch_development_applications(lat, lon, radius),
                self.client.fetch_operational_works(lat, lon, radius),
                self.client.fetch_recent_decided_da_count(lat, lon, radius),
                self.client.fetch_recent_building_works_count(lat, lon, radius),
                self.client.fetch_recent_plumbing_count(lat, lon, radius),
                return_exceptions=True,
            ),
            asyncio.gather(
                self.client.fetch_property_profile(lat, lon),
                self.client.fetch_nearest_library(lat, lon),
                self.client.fetch_nearest_park(lat, lon),
                self.client.fetch_public_holidays(),
                self.client.fetch_school_holidays(),
                return_exceptions=True,
            ),
        )

        waste_res, da_res, opw_res, dec_res, bld_res, plm_res = batch_a
        prof_res, lib_res, park_res, pub_res, sch_res = batch_b

        all_results: tuple[tuple[str, Any], ...] = (
            ("waste", waste_res),
            ("development_applications", da_res),
            ("operational_works", opw_res),
            ("decided_da_count_recent", dec_res),
            ("building_works_count_recent", bld_res),
            ("plumbing_apps_count_recent", plm_res),
            ("property_profile", prof_res),
            ("nearest_library", lib_res),
            ("nearest_park", park_res),
            ("public_holidays", pub_res),
            ("school_holidays", sch_res),
        )
        failures = 0
        for label, res in all_results:
            if isinstance(res, BaseException):
                failures += 1
                _LOGGER.warning("Logan community source %s failed: %s", label, res)

        if failures == len(all_results):
            raise UpdateFailed("All Logan community data sources failed")

        return CommunityData(
            waste=prev.waste if isinstance(waste_res, BaseException) else waste_res,
            development_applications=(
                prev.development_applications
                if isinstance(da_res, BaseException)
                else tuple(da_res)
            ),
            operational_works=(
                prev.operational_works
                if isinstance(opw_res, BaseException)
                else tuple(opw_res)
            ),
            decided_da_count_recent=(
                prev.decided_da_count_recent
                if isinstance(dec_res, BaseException)
                else dec_res
            ),
            building_works_count_recent=(
                prev.building_works_count_recent
                if isinstance(bld_res, BaseException)
                else bld_res
            ),
            plumbing_apps_count_recent=(
                prev.plumbing_apps_count_recent
                if isinstance(plm_res, BaseException)
                else plm_res
            ),
            property_profile=(
                prev.property_profile
                if isinstance(prof_res, BaseException)
                else prof_res
            ),
            nearest_library=(
                prev.nearest_library if isinstance(lib_res, BaseException) else lib_res
            ),
            nearest_park=(
                prev.nearest_park if isinstance(park_res, BaseException) else park_res
            ),
            public_holidays=(
                prev.public_holidays
                if isinstance(pub_res, BaseException)
                else tuple(pub_res)
            ),
            school_holidays=(
                prev.school_holidays
                if isinstance(sch_res, BaseException)
                else tuple(sch_res)
            ),
        )
