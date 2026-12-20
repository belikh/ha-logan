"""Tests for Logan City Council tiered DataUpdateCoordinators."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.logan.client import LoganApiError
from custom_components.logan.const import (
    CONF_ADDRESS,
    CONF_BUSHFIRE_RADIUS_KM,
    CONF_COMMUNITY_INTERVAL_HOURS,
    CONF_EMERGENCY_INTERVAL_MIN,
    CONF_ENVIRONMENT_INTERVAL_MIN,
    CONF_RADIUS_KM,
    CONF_ZONE,
    DOMAIN,
)
from custom_components.logan.coordinator import (
    CommunityCoordinator,
    EmergencyCoordinator,
    EnvironmentCoordinator,
    get_entry_option,
    resolve_coordinates,
)
from tests.conftest import SAMPLE_ADDRESS, SAMPLE_LAT, SAMPLE_LON


def test_get_entry_option_prefers_options_over_data(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_RADIUS_KM: 5.0, CONF_ADDRESS: "OLD"},
        options={CONF_RADIUS_KM: 12.0},
    )
    entry.add_to_hass(hass)
    assert get_entry_option(entry, CONF_RADIUS_KM, 1.0) == 12.0
    assert get_entry_option(entry, CONF_ADDRESS, "") == "OLD"
    assert get_entry_option(entry, "missing", "fallback") == "fallback"


def test_resolve_coordinates_zone_and_fallback(
    hass: HomeAssistant, mock_zone: None, mock_config_entry: MockConfigEntry
) -> None:
    assert resolve_coordinates(hass, mock_config_entry) == (SAMPLE_LAT, SAMPLE_LON)

    hass.states.async_set(
        "zone.other",
        "0",
        {"latitude": "bad", "longitude": 153.2},
    )
    entry_bad = MockConfigEntry(domain=DOMAIN, data={CONF_ZONE: "zone.other"})
    entry_bad.add_to_hass(hass)
    assert resolve_coordinates(hass, entry_bad) == (
        float(hass.config.latitude),
        float(hass.config.longitude),
    )


def test_coordinator_intervals_from_options(
    hass: HomeAssistant, mock_client: AsyncMock
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_ZONE: "zone.home"},
        options={
            CONF_EMERGENCY_INTERVAL_MIN: 15,
            CONF_ENVIRONMENT_INTERVAL_MIN: 45,
            CONF_COMMUNITY_INTERVAL_HOURS: 12,
            CONF_RADIUS_KM: 8.5,
            CONF_BUSHFIRE_RADIUS_KM: 40.0,
        },
    )
    entry.add_to_hass(hass)
    emergency = EmergencyCoordinator(hass, entry, mock_client)
    env = EnvironmentCoordinator(hass, entry, mock_client)
    community = CommunityCoordinator(hass, entry, mock_client)
    assert emergency.update_interval == timedelta(minutes=15)
    assert emergency.bushfire_radius_km == 40.0
    assert env.update_interval == timedelta(minutes=45)
    assert community.update_interval == timedelta(hours=12)
    assert community.radius_km == 8.5


async def test_emergency_coordinator_partial_failure_keeps_previous(
    hass: HomeAssistant,
    mock_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    coordinator = EmergencyCoordinator(hass, mock_config_entry, mock_client)
    first = await coordinator._async_update_data()
    coordinator.data = first
    assert len(first.bushfire_warnings) == 1
    assert first.river_gauge is not None

    mock_client.fetch_nearest_river_gauge.side_effect = LoganApiError("timeout")
    second = await coordinator._async_update_data()
    assert second.river_gauge == first.river_gauge
    assert second.bushfire_warnings == first.bushfire_warnings


async def test_emergency_coordinator_all_fail_raises_update_failed(
    hass: HomeAssistant,
    mock_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    mock_client.fetch_bushfire_warnings.side_effect = LoganApiError("down")
    mock_client.fetch_nearest_river_gauge.side_effect = LoganApiError("down")
    mock_client.fetch_nearest_emergency_service.side_effect = LoganApiError("down")
    coordinator = EmergencyCoordinator(hass, mock_config_entry, mock_client)
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


async def test_environment_coordinator_throttles_dam_refresh(
    hass: HomeAssistant,
    mock_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    coordinator = EnvironmentCoordinator(hass, mock_config_entry, mock_client)
    first = await coordinator._async_update_data()
    coordinator.data = first
    assert mock_client.fetch_dam_levels.call_count == 1
    assert "wyaralong" in first.dams

    # Within 6 hours: dams are cached and not refetched.
    await coordinator._async_update_data()
    assert mock_client.fetch_dam_levels.call_count == 1

    # After 6 hours: dams are refreshed.
    coordinator._last_dams_fetch = datetime.now(tz=UTC) - timedelta(hours=7)
    await coordinator._async_update_data()
    assert mock_client.fetch_dam_levels.call_count == 2


async def test_environment_coordinator_partial_and_total_failure(
    hass: HomeAssistant,
    mock_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    coordinator = EnvironmentCoordinator(hass, mock_config_entry, mock_client)
    first = await coordinator._async_update_data()
    coordinator.data = first

    # When dams are due, weather failing keeps the previous weather reading.
    coordinator._last_dams_fetch = datetime.now(tz=UTC) - timedelta(hours=7)
    mock_client.fetch_weather_observation.side_effect = LoganApiError("bom down")
    second = await coordinator._async_update_data()
    assert second.weather == first.weather

    # When dams are not due, only weather runs, so weather failing = all failed.
    coordinator.data = second
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


async def test_community_coordinator_waste_fallback_to_point(
    hass: HomeAssistant,
    mock_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    mock_client.fetch_waste_property.return_value = None
    coordinator = CommunityCoordinator(hass, mock_config_entry, mock_client)
    data = await coordinator._async_update_data()
    assert data.waste is not None
    assert mock_client.fetch_waste_property.call_args.args == (SAMPLE_ADDRESS,)
    assert mock_client.fetch_waste_for_point.call_count == 1


async def test_community_coordinator_partial_failure_retains_stale_fields(
    hass: HomeAssistant,
    mock_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    coordinator = CommunityCoordinator(hass, mock_config_entry, mock_client)
    first = await coordinator._async_update_data()
    coordinator.data = first

    mock_client.fetch_development_applications.side_effect = LoganApiError("da err")
    mock_client.fetch_nearest_park.side_effect = LoganApiError("park err")
    mock_client.fetch_public_holidays.side_effect = LoganApiError("hol err")
    second = await coordinator._async_update_data()
    assert second.development_applications == first.development_applications
    assert second.nearest_park == first.nearest_park
    assert second.public_holidays == first.public_holidays


async def test_community_coordinator_all_fail_raises_update_failed(
    hass: HomeAssistant,
    mock_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    err = LoganApiError("down")
    for method in (
        "fetch_waste_property",
        "fetch_development_applications",
        "fetch_operational_works",
        "fetch_recent_decided_da_count",
        "fetch_recent_building_works_count",
        "fetch_recent_plumbing_count",
        "fetch_property_profile",
        "fetch_nearest_library",
        "fetch_nearest_park",
        "fetch_public_holidays",
        "fetch_school_holidays",
    ):
        getattr(mock_client, method).side_effect = err

    coordinator = CommunityCoordinator(hass, mock_config_entry, mock_client)
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
