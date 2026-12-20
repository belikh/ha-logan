"""Tests for Logan City Council config, reconfigure, and options flows."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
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
from tests.conftest import SAMPLE_ADDRESS, make_waste_property


@pytest.fixture(autouse=True)
def _patch_setup(hass: HomeAssistant):
    with patch(
        "custom_components.logan.async_setup_entry",
        return_value=True,
    ):
        yield


async def test_user_flow_auto_detect_and_confirm(
    hass: HomeAssistant, mock_zone: None
) -> None:
    waste = make_waste_property()
    with patch("custom_components.logan.config_flow.LoganClient") as mock_cls:
        mock_cls.return_value.fetch_waste_for_point = AsyncMock(return_value=waste)

        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "user"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_ZONE: "zone.home",
                CONF_RADIUS_KM: 5.0,
                CONF_BUSHFIRE_RADIUS_KM: 25.0,
                CONF_ADDRESS: "",
            },
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "confirm"
        placeholders = result["description_placeholders"]
        assert placeholders is not None
        assert SAMPLE_ADDRESS in placeholders["waste_summary"]

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_ADDRESS: SAMPLE_ADDRESS},
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["title"] == "Logan City Council (Home)"
        assert result["data"][CONF_ADDRESS] == SAMPLE_ADDRESS


async def test_user_flow_manual_address_not_found(
    hass: HomeAssistant, mock_zone: None
) -> None:
    with patch("custom_components.logan.config_flow.LoganClient") as mock_cls:
        mock_cls.return_value.fetch_waste_property = AsyncMock(return_value=None)

        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_ZONE: "zone.home",
                CONF_RADIUS_KM: 5.0,
                CONF_BUSHFIRE_RADIUS_KM: 25.0,
                CONF_ADDRESS: "999 NOWHERE ST",
            },
        )
        assert result["type"] is FlowResultType.FORM
        assert result["errors"] == {CONF_ADDRESS: "address_not_found"}


async def test_user_flow_invalid_zone(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_ZONE: "zone.missing",
            CONF_RADIUS_KM: 5.0,
            CONF_BUSHFIRE_RADIUS_KM: 25.0,
            CONF_ADDRESS: "",
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_ZONE: "invalid_zone"}


async def test_user_flow_cannot_connect(hass: HomeAssistant, mock_zone: None) -> None:
    with patch("custom_components.logan.config_flow.LoganClient") as mock_cls:
        mock_cls.return_value.fetch_waste_for_point = AsyncMock(
            side_effect=LoganApiError("offline")
        )

        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_ZONE: "zone.home",
                CONF_RADIUS_KM: 5.0,
                CONF_BUSHFIRE_RADIUS_KM: 25.0,
                CONF_ADDRESS: "",
            },
        )
        assert result["type"] is FlowResultType.FORM
        assert result["errors"] == {"base": "cannot_connect"}


async def test_user_flow_duplicate_aborts(
    hass: HomeAssistant, mock_zone: None, mock_config_entry: MockConfigEntry
) -> None:
    waste = make_waste_property()
    with patch("custom_components.logan.config_flow.LoganClient") as mock_cls:
        mock_cls.return_value.fetch_waste_for_point = AsyncMock(return_value=waste)
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_ZONE: "zone.home",
                CONF_RADIUS_KM: 5.0,
                CONF_BUSHFIRE_RADIUS_KM: 25.0,
                CONF_ADDRESS: "",
            },
        )
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "already_configured"


async def test_confirm_step_override_address_and_clear(
    hass: HomeAssistant, mock_zone: None
) -> None:
    override = make_waste_property(address="200 OTHER ST, BEENLEIGH QLD 4207")
    with patch("custom_components.logan.config_flow.LoganClient") as mock_cls:
        mock_cls.return_value.fetch_waste_for_point = AsyncMock(return_value=None)
        mock_cls.return_value.fetch_waste_property = AsyncMock(
            side_effect=[None, override]
        )

        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_ZONE: "zone.home",
                CONF_RADIUS_KM: 5.0,
                CONF_BUSHFIRE_RADIUS_KM: 25.0,
                CONF_ADDRESS: "",
            },
        )
        assert result["step_id"] == "confirm"
        placeholders = result["description_placeholders"]
        assert placeholders is not None
        assert "No waste schedule matched" in placeholders["waste_summary"]

        # Invalid manual override shows address_not_found
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: "BAD ADDRESS"}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["errors"] == {CONF_ADDRESS: "address_not_found"}

        # Valid manual override succeeds
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: "200 other st, beenleigh qld 4207"}
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["data"][CONF_ADDRESS] == override.address


async def test_reconfigure_flow_updates_entry_and_blocks_duplicate(
    hass: HomeAssistant, mock_zone: None, mock_config_entry: MockConfigEntry
) -> None:
    hass.states.async_set(
        "zone.work",
        "0",
        {"friendly_name": "Work", "latitude": -27.717, "longitude": 153.200},
    )
    other_waste = make_waste_property(address="50 WORK RD, BEENLEIGH QLD 4207")
    other = MockConfigEntry(
        domain=DOMAIN,
        title="Logan City Council (Work)",
        unique_id="zone.work_50 work rd, beenleigh qld 4207",
        data={CONF_ZONE: "zone.work", CONF_ADDRESS: other_waste.address},
    )
    other.add_to_hass(hass)

    with patch("custom_components.logan.config_flow.LoganClient") as mock_cls:
        mock_cls.return_value.fetch_waste_property = AsyncMock(return_value=other_waste)

        # Attempt to reconfigure mock_config_entry to match `other` -> abort
        result = await mock_config_entry.start_reconfigure_flow(hass)
        assert result["type"] is FlowResultType.FORM
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_ZONE: "zone.work",
                CONF_RADIUS_KM: 10.0,
                CONF_BUSHFIRE_RADIUS_KM: 30.0,
                CONF_ADDRESS: other_waste.address,
            },
        )
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "already_configured"

        # Now reconfigure with blank address (unique) -> success
        result = await mock_config_entry.start_reconfigure_flow(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_ZONE: "zone.work",
                CONF_RADIUS_KM: 10.0,
                CONF_BUSHFIRE_RADIUS_KM: 30.0,
                CONF_ADDRESS: "",
            },
        )
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "reconfigure_successful"
        assert mock_config_entry.data[CONF_ZONE] == "zone.work"
        assert mock_config_entry.data[CONF_RADIUS_KM] == 10.0
        assert mock_config_entry.unique_id == "zone.work_auto"


async def test_options_flow_saves_intervals_and_validates_zone(
    hass: HomeAssistant, mock_zone: None, mock_config_entry: MockConfigEntry
) -> None:
    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    bad = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_ZONE: "zone.missing",
            CONF_ADDRESS: "",
            CONF_RADIUS_KM: 5.0,
            CONF_BUSHFIRE_RADIUS_KM: 25.0,
            CONF_EMERGENCY_INTERVAL_MIN: 10,
            CONF_ENVIRONMENT_INTERVAL_MIN: 30,
            CONF_COMMUNITY_INTERVAL_HOURS: 6,
        },
    )
    assert bad["type"] is FlowResultType.FORM
    assert bad["errors"] == {CONF_ZONE: "invalid_zone"}

    ok = await hass.config_entries.options.async_configure(
        bad["flow_id"],
        {
            CONF_ZONE: "zone.home",
            CONF_ADDRESS: SAMPLE_ADDRESS,
            CONF_RADIUS_KM: 8.0,
            CONF_BUSHFIRE_RADIUS_KM: 35.0,
            CONF_EMERGENCY_INTERVAL_MIN: 15,
            CONF_ENVIRONMENT_INTERVAL_MIN: 45,
            CONF_COMMUNITY_INTERVAL_HOURS: 12,
        },
    )
    assert ok["type"] is FlowResultType.CREATE_ENTRY
    assert ok["data"][CONF_EMERGENCY_INTERVAL_MIN] == 15
    assert ok["data"][CONF_ENVIRONMENT_INTERVAL_MIN] == 45
    assert ok["data"][CONF_COMMUNITY_INTERVAL_HOURS] == 12
