"""Tests for Logan City Council platforms, setup, unload, and diagnostics."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.logan.const import LOCAL_TIMEZONE
from custom_components.logan.diagnostics import async_get_config_entry_diagnostics
from custom_components.logan.models import BushfireWarning
from tests.conftest import (
    SAMPLE_ADDRESS,
    make_community_data,
    make_emergency_data,
    make_waste_property,
)

QLD_TZ = ZoneInfo(LOCAL_TIMEZONE)


def _get_state(hass: HomeAssistant, entity_id: str) -> State:
    state = hass.states.get(entity_id)
    assert state is not None, f"Missing state for {entity_id}"
    return state


async def _setup_integration(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    with patch(
        "custom_components.logan.LoganClient",
        return_value=mock_client,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()


async def test_setup_loads_all_platforms_and_unloads(
    hass: HomeAssistant,
    mock_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    await _setup_integration(hass, mock_config_entry, mock_client)
    ent_reg = er.async_get(hass)
    entries = er.async_entries_for_config_entry(ent_reg, mock_config_entry.entry_id)
    domains = {e.domain for e in entries}
    assert domains == {"sensor", "binary_sensor", "calendar", "geo_location"}
    assert len([e for e in entries if e.domain == "sensor"]) == 28
    assert len([e for e in entries if e.domain == "binary_sensor"]) == 6
    assert len([e for e in entries if e.domain == "calendar"]) == 2
    assert len([e for e in entries if e.domain == "geo_location"]) == 1

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()


async def test_sensor_values_and_attributes(
    hass: HomeAssistant,
    mock_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    with patch(
        "custom_components.logan.sensor.dt_util.now",
        return_value=datetime(2026, 1, 5, 8, 0, tzinfo=QLD_TZ),
    ):
        await _setup_integration(hass, mock_config_entry, mock_client)
        ent_reg = er.async_get(hass)
        by_uid = {
            e.unique_id: e.entity_id
            for e in er.async_entries_for_config_entry(
                ent_reg, mock_config_entry.entry_id
            )
        }
        prefix = mock_config_entry.entry_id

        assert _get_state(hass, by_uid[f"{prefix}_bin_day"]).state == "WEDNESDAY"
        assert (
            _get_state(hass, by_uid[f"{prefix}_next_bin_collection"]).state
            == "2026-01-07"
        )
        assert (
            _get_state(hass, by_uid[f"{prefix}_next_recycling_collection"]).state
            == "2026-01-07"
        )
        assert (
            _get_state(hass, by_uid[f"{prefix}_next_green_waste_collection"]).state
            == "2026-01-14"
        )
        assert _get_state(hass, by_uid[f"{prefix}_this_week_bins"]).state == "Recycling"
        assert _get_state(hass, by_uid[f"{prefix}_bushfire_warnings"]).state == "1"
        assert (
            _get_state(hass, by_uid[f"{prefix}_bushfire_warnings"]).attributes[
                "highest_level"
            ]
            == "Advice"
        )
        assert (
            _get_state(hass, by_uid[f"{prefix}_nearest_river_level"]).state == "1.766"
        )
        assert (
            _get_state(hass, by_uid[f"{prefix}_nearest_emergency_service"]).state
            == "Logan Central Station"
        )
        assert _get_state(hass, by_uid[f"{prefix}_bom_temperature"]).state == "23.5"
        assert _get_state(hass, by_uid[f"{prefix}_bom_rain_since_9am"]).state == "0.6"
        assert _get_state(hass, by_uid[f"{prefix}_dam_wyaralong"]).state == "101.0"
        assert _get_state(hass, by_uid[f"{prefix}_dam_hinze"]).state == "100.1"
        assert (
            _get_state(hass, by_uid[f"{prefix}_development_applications"]).state == "1"
        )
        assert _get_state(hass, by_uid[f"{prefix}_operational_works"]).state == "1"
        assert (
            _get_state(hass, by_uid[f"{prefix}_decided_da_count_recent"]).state == "12"
        )
        assert (
            _get_state(hass, by_uid[f"{prefix}_building_works_count_recent"]).state
            == "45"
        )
        assert (
            _get_state(hass, by_uid[f"{prefix}_plumbing_apps_count_recent"]).state
            == "9"
        )
        assert (
            _get_state(hass, by_uid[f"{prefix}_nearest_library"]).state
            == "Logan Central Library"
        )
        assert _get_state(hass, by_uid[f"{prefix}_nearest_park"]).state == "Civic Park"
        assert _get_state(hass, by_uid[f"{prefix}_council_division"]).state == "2"
        zone_state = _get_state(hass, by_uid[f"{prefix}_planning_zone"])
        assert zone_state.state == "Low Density Residential"
        assert zone_state.attributes["flood_hazard"] == "Flood planning area 1"
        assert (
            zone_state.attributes["bushfire_hazard"]
            == "Bushfire hazard - High potential"
        )


async def test_binary_sensors_waste_and_holidays(
    hass: HomeAssistant,
    mock_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    # Tuesday evening 2026-01-06 -> Wednesday 2026-01-07 is Week 1 Recycling.
    with patch(
        "custom_components.logan.binary_sensor.dt_util.now",
        return_value=datetime(2026, 1, 6, 18, 0, tzinfo=QLD_TZ),
    ):
        await _setup_integration(hass, mock_config_entry, mock_client)
        ent_reg = er.async_get(hass)
        by_uid = {
            e.unique_id: e.entity_id
            for e in er.async_entries_for_config_entry(
                ent_reg, mock_config_entry.entry_id
            )
        }
        prefix = mock_config_entry.entry_id
        assert (
            _get_state(hass, by_uid[f"{prefix}_bushfire_warning_nearby"]).state == "on"
        )
        assert _get_state(hass, by_uid[f"{prefix}_put_bins_out_tonight"]).state == "on"
        assert _get_state(hass, by_uid[f"{prefix}_recycling_out_tonight"]).state == "on"
        assert (
            _get_state(hass, by_uid[f"{prefix}_green_waste_out_tonight"]).state == "off"
        )
        assert _get_state(hass, by_uid[f"{prefix}_qld_public_holiday"]).state == "off"
        assert _get_state(hass, by_uid[f"{prefix}_qld_school_holidays"]).state == "off"


async def test_binary_sensor_public_and_school_holidays_active(
    hass: HomeAssistant,
    mock_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    # 2026-12-25 is both Christmas Day and inside 2026-12-14..2027-01-23 school hols.
    with patch(
        "custom_components.logan.binary_sensor.dt_util.now",
        return_value=datetime(2026, 12, 25, 10, 0, tzinfo=QLD_TZ),
    ):
        await _setup_integration(hass, mock_config_entry, mock_client)
        ent_reg = er.async_get(hass)
        by_uid = {
            e.unique_id: e.entity_id
            for e in er.async_entries_for_config_entry(
                ent_reg, mock_config_entry.entry_id
            )
        }
        prefix = mock_config_entry.entry_id
        pub = _get_state(hass, by_uid[f"{prefix}_qld_public_holiday"])
        sch = _get_state(hass, by_uid[f"{prefix}_qld_school_holidays"])
        assert pub.state == "on"
        assert pub.attributes["holiday_name"] == "Christmas Day"
        assert pub.attributes["next_holiday"] == "New Year's Day"
        assert sch.state == "on"
        assert sch.attributes["current_period"] == "School Holidays"


async def test_calendars_local_timezone_and_exclusive_dtend(
    hass: HomeAssistant,
    mock_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    from custom_components.logan.calendar import (
        LoganHolidaysCalendar,
        LoganWasteCalendar,
    )

    await _setup_integration(hass, mock_config_entry, mock_client)
    runtime = mock_config_entry.runtime_data
    waste_cal = LoganWasteCalendar(runtime.community, mock_config_entry.entry_id)
    hol_cal = LoganHolidaysCalendar(runtime.community, mock_config_entry.entry_id)

    # UTC 2026-12-24T20:00Z is 2026-12-25 06:00 AEST (Christmas Day in Brisbane).
    utc_start = datetime(2026, 12, 24, 20, 0, tzinfo=ZoneInfo("UTC"))
    utc_end = datetime(2026, 12, 25, 12, 0, tzinfo=ZoneInfo("UTC"))
    hol_events = await hol_cal.async_get_events(hass, utc_start, utc_end)
    assert any(ev.summary == "Christmas Day" for ev in hol_events)
    christmas = next(ev for ev in hol_events if ev.summary == "Christmas Day")
    assert christmas.start == date(2026, 12, 25)
    assert christmas.end == date(2026, 12, 26)
    assert christmas.end > christmas.start

    school = next(ev for ev in hol_events if ev.summary == "School Holidays")
    assert school.end == date(2027, 1, 23)

    waste_events = await waste_cal.async_get_events(
        hass,
        datetime(2026, 1, 5, 0, 0, tzinfo=QLD_TZ),
        datetime(2026, 1, 20, 0, 0, tzinfo=QLD_TZ),
    )
    assert len(waste_events) == 2
    assert waste_events[0].start == date(2026, 1, 7)
    assert waste_events[0].end == date(2026, 1, 8)
    assert waste_events[1].start == date(2026, 1, 14)
    assert waste_events[1].end == date(2026, 1, 15)


async def test_calendar_event_property_returns_upcoming_and_empty_when_missing(
    hass: HomeAssistant,
    mock_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    from custom_components.logan.calendar import LoganWasteCalendar

    mock_client.fetch_waste_property.return_value = None
    mock_client.fetch_waste_for_point.return_value = None
    await _setup_integration(hass, mock_config_entry, mock_client)
    waste_cal = LoganWasteCalendar(
        mock_config_entry.runtime_data.community, mock_config_entry.entry_id
    )
    assert waste_cal.event is None
    runtime_data = make_community_data(waste=make_waste_property())
    mock_config_entry.runtime_data.community.data = runtime_data
    with patch(
        "custom_components.logan.calendar.dt_util.now",
        return_value=datetime(2026, 1, 5, 8, 0, tzinfo=QLD_TZ),
    ):
        next_ev = waste_cal.event
        assert next_ev is not None
        assert next_ev.start == date(2026, 1, 7)
        assert next_ev.end == next_ev.start + timedelta(days=1)


async def test_geo_location_adds_updates_and_removes_stale_warnings(
    hass: HomeAssistant,
    mock_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    await _setup_integration(hass, mock_config_entry, mock_client)
    ent_reg = er.async_get(hass)
    geo_entries = [
        e
        for e in er.async_entries_for_config_entry(ent_reg, mock_config_entry.entry_id)
        if e.domain == "geo_location"
    ]
    assert len(geo_entries) == 1
    first_eid = geo_entries[0].entity_id
    assert _get_state(hass, first_eid).attributes["warning_id"] == "WARN-9001"

    # Update warning in place and add a second warning; invalid coords are skipped.
    coordinator = mock_config_entry.runtime_data.emergency
    updated = make_emergency_data(
        bushfire_warnings=(
            BushfireWarning(
                unique_id="WARN-9001",
                title="WATCH AND ACT - Logan Reserve",
                level="Watch and Act",
                call_to_action="Prepare to leave",
                text="Updated",
                latitude=-27.655,
                longitude=153.125,
                distance_km=2.0,
            ),
            BushfireWarning(
                unique_id="WARN-BAD",
                title="Invalid",
                level="Advice",
                call_to_action=None,
                text=None,
                latitude=float("nan"),
                longitude=153.1,
                distance_km=1.0,
            ),
        )
    )
    coordinator.async_set_updated_data(updated)
    await hass.async_block_till_done()
    assert _get_state(hass, first_eid).attributes["level"] == "Watch and Act"
    geo_entries = [
        e
        for e in er.async_entries_for_config_entry(ent_reg, mock_config_entry.entry_id)
        if e.domain == "geo_location"
    ]
    assert len(geo_entries) == 1

    # Clear all warnings -> entity removed from state machine and registry.
    coordinator.async_set_updated_data(make_emergency_data(bushfire_warnings=()))
    await hass.async_block_till_done()
    assert hass.states.get(first_eid) is None
    assert ent_reg.async_get(first_eid) is None


async def test_diagnostics_redacts_all_pii_fields(
    hass: HomeAssistant,
    mock_zone: None,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    await _setup_integration(hass, mock_config_entry, mock_client)
    diag = await async_get_config_entry_diagnostics(hass, mock_config_entry)
    blob = str(diag)
    assert SAMPLE_ADDRESS not in blob
    assert "SAMPLE STREET" not in blob
    assert "900001" not in blob
    assert "1RP999999" not in blob
    assert "100-102" not in blob
    assert "(07) 3412 4100" not in blob
    assert "-27.6389" not in blob
    assert "153.1095" not in blob
    assert diag["entry"]["data"]["address"] == "**REDACTED**"
    assert diag["coordinators"]["community"]["data"]["waste"]["address"] == (
        "**REDACTED**"
    )
    assert (
        diag["coordinators"]["community"]["data"]["property_profile"]["lot_plan"]
        == "**REDACTED**"
    )
    assert diag["coordinators"]["emergency"]["last_update_success"] is True
    assert diag["coordinators"]["environment"]["last_update_success"] is True
    assert diag["coordinators"]["community"]["last_update_success"] is True
