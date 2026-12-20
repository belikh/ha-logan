"""Diagnostics support for Logan City Council."""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from datetime import date, datetime
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import LoganConfigEntry

TO_REDACT: set[str] = {
    "address",
    "formatted_property_address",
    "house_no",
    "latitude",
    "longitude",
    "lot_plan",
    "phone",
    "property_key",
    "road",
    "street",
    "unit_no",
}


def _serialise(value: Any) -> Any:
    """Recursively convert dataclasses, dates, and tuples into JSON-safe values."""
    if is_dataclass(value) and not isinstance(value, type):
        return _serialise(asdict(value))
    if isinstance(value, dict):
        return {str(k): _serialise(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_serialise(item) for item in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: LoganConfigEntry,
) -> dict[str, Any]:
    """Return redacted diagnostics for a Logan City Council config entry."""
    runtime = entry.runtime_data
    payload: dict[str, Any] = {
        "entry": {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "data": dict(entry.data),
            "options": dict(entry.options),
        },
        "coordinators": {
            "emergency": {
                "last_update_success": runtime.emergency.last_update_success,
                "data": _serialise(runtime.emergency.data),
            },
            "environment": {
                "last_update_success": runtime.environment.last_update_success,
                "data": _serialise(runtime.environment.data),
            },
            "community": {
                "last_update_success": runtime.community.last_update_success,
                "data": _serialise(runtime.community.data),
            },
        },
    }
    return async_redact_data(payload, TO_REDACT)
