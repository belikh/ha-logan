"""Pure kerbside waste, recycling, and green waste schedule calculations.

Logan City Council collects general waste (red lid) weekly, yellow-lid
recycling fortnightly (``Week 1`` or ``Week 2``), and optional lime-green-lid
green waste fortnightly as explicitly reported by ``Green_Waste_Week``.
"""

from __future__ import annotations

from datetime import date, timedelta

from .models import WasteEvent

EPOCH = date(2026, 1, 5)  # Monday, anchor for WEEK 1

RECYCLE_WEEK_1 = "WEEK 1"
RECYCLE_WEEK_2 = "WEEK 2"

BIN_GENERAL = "General Waste"
BIN_RECYCLING = "Recycling"
BIN_GREEN_WASTE = "Green Waste"

_WEEKDAY_NAMES: dict[str, int] = {
    "MONDAY": 0,
    "TUESDAY": 1,
    "WEDNESDAY": 2,
    "THURSDAY": 3,
    "FRIDAY": 4,
    "SATURDAY": 5,
    "SUNDAY": 6,
    "MON": 0,
    "TUE": 1,
    "WED": 2,
    "THU": 3,
    "FRI": 4,
    "SAT": 5,
    "SUN": 6,
}

_CANONICAL_WEEKDAY: dict[int, str] = {
    0: "MONDAY",
    1: "TUESDAY",
    2: "WEDNESDAY",
    3: "THURSDAY",
    4: "FRIDAY",
    5: "SATURDAY",
    6: "SUNDAY",
}


def normalise_weekday(bin_day: str | None) -> str | None:
    """Return the canonical upper-case weekday name, or None if unknown."""
    value = (bin_day or "").strip().upper()
    if value not in _WEEKDAY_NAMES:
        return None
    return _CANONICAL_WEEKDAY[_WEEKDAY_NAMES[value]]


def normalise_week(week_value: str | None) -> str | None:
    """Return ``'WEEK 1'`` or ``'WEEK 2'``, or None if unset/invalid."""
    value = " ".join((week_value or "").strip().upper().split())
    if value in (RECYCLE_WEEK_1, RECYCLE_WEEK_2):
        return value
    return None


def _date_is_week(week_value: str | None, on_date: date, epoch: date) -> bool:
    """Return True if *on_date* falls on *week_value* relative to *epoch*."""
    normalised = normalise_week(week_value)
    if normalised is None:
        return False
    weeks = (on_date - epoch).days // 7
    in_week_1 = weeks % 2 == 0
    return in_week_1 == (normalised == RECYCLE_WEEK_1)


def next_collection_date(
    bin_day: str | None,
    today: date,
) -> date | None:
    """Return the next date whose weekday matches *bin_day*.

    If today already matches, today is returned (collection today).
    """
    weekday = normalise_weekday(bin_day)
    if weekday is None:
        return None
    target = _WEEKDAY_NAMES[weekday]
    delta = (target - today.weekday()) % 7
    return today + timedelta(days=delta)


def is_recycle_week(
    recycle_week: str | None,
    on_date: date,
    epoch: date = EPOCH,
) -> bool:
    """Return True if *on_date* falls on the property's recycling fortnight."""
    return _date_is_week(recycle_week, on_date, epoch)


def is_green_waste_week(
    green_waste_week: str | None,
    on_date: date,
    epoch: date = EPOCH,
) -> bool:
    """Return True if *on_date* falls on the property's green waste fortnight.

    Green waste is opt-in in Logan City Council. If *green_waste_week* is
    unset or invalid, returns False rather than assuming it alternates with
    recycling.
    """
    return _date_is_week(green_waste_week, on_date, epoch)


def next_recycle_date(
    bin_day: str | None,
    recycle_week: str | None,
    today: date,
    epoch: date = EPOCH,
) -> date | None:
    """Return the next recycling collection date, or None if unset/invalid."""
    if normalise_week(recycle_week) is None:
        return None
    nxt = next_collection_date(bin_day, today)
    if nxt is None:
        return None
    if is_recycle_week(recycle_week, nxt, epoch):
        return nxt
    return nxt + timedelta(days=7)


def next_green_waste_date(
    bin_day: str | None,
    green_waste_week: str | None,
    today: date,
    epoch: date = EPOCH,
) -> date | None:
    """Return the next green waste collection date, or None if not subscribed."""
    if normalise_week(green_waste_week) is None:
        return None
    nxt = next_collection_date(bin_day, today)
    if nxt is None:
        return None
    if is_green_waste_week(green_waste_week, nxt, epoch):
        return nxt
    return nxt + timedelta(days=7)


def bins_for_date(
    bin_day: str | None,
    recycle_week: str | None,
    green_waste_week: str | None,
    on_date: date,
    epoch: date = EPOCH,
) -> tuple[str, ...]:
    """Return the tuple of bins collected on *on_date* (empty if not bin day)."""
    weekday = normalise_weekday(bin_day)
    if weekday is None or on_date.weekday() != _WEEKDAY_NAMES[weekday]:
        return ()
    bins: list[str] = [BIN_GENERAL]
    if is_recycle_week(recycle_week, on_date, epoch):
        bins.append(BIN_RECYCLING)
    if is_green_waste_week(green_waste_week, on_date, epoch):
        bins.append(BIN_GREEN_WASTE)
    return tuple(bins)


def this_week_bins(
    bin_day: str | None,
    recycle_week: str | None,
    green_waste_week: str | None,
    today: date,
    epoch: date = EPOCH,
) -> tuple[str, ...]:
    """Return the bins due on the next upcoming collection day from *today*."""
    nxt = next_collection_date(bin_day, today)
    if nxt is None:
        return ()
    return bins_for_date(bin_day, recycle_week, green_waste_week, nxt, epoch)


def put_bins_out_tonight(
    bin_day: str | None,
    today: date,
) -> bool:
    """Return True if bins go out tonight for a collection tomorrow."""
    tomorrow = today + timedelta(days=1)
    return next_collection_date(bin_day, tomorrow) == tomorrow


def put_out_tonight(
    bin_day: str | None,
    on_date: date,
) -> bool:
    """Alias for :func:`put_bins_out_tonight`."""
    return put_bins_out_tonight(bin_day, on_date)


def recycling_out_tonight(
    bin_day: str | None,
    recycle_week: str | None,
    today: date,
    epoch: date = EPOCH,
) -> bool:
    """Return True if the yellow-lid recycling bin goes out tonight."""
    tomorrow = today + timedelta(days=1)
    return next_recycle_date(bin_day, recycle_week, tomorrow, epoch) == tomorrow


def green_waste_out_tonight(
    bin_day: str | None,
    green_waste_week: str | None,
    today: date,
    epoch: date = EPOCH,
) -> bool:
    """Return True if the green waste bin goes out tonight."""
    tomorrow = today + timedelta(days=1)
    return next_green_waste_date(bin_day, green_waste_week, tomorrow, epoch) == tomorrow


def collection_type(
    bin_day: str | None,
    recycle_week: str | None,
    green_waste_week: str | None,
    on_date: date,
    epoch: date = EPOCH,
) -> str:
    """Return a concise summary label for the next collection."""
    bins = this_week_bins(bin_day, recycle_week, green_waste_week, on_date, epoch)
    if not bins:
        return "Unknown"
    extras = [item for item in bins if item != BIN_GENERAL]
    if extras:
        return " & ".join(extras)
    return "General Waste only"


def upcoming_events(
    bin_day: str | None,
    recycle_week: str | None,
    green_waste_week: str | None,
    start: date,
    end: date,
    epoch: date = EPOCH,
) -> list[WasteEvent]:
    """Return all waste collection events between *start* and *end* inclusive."""
    if end < start:
        return []
    first = next_collection_date(bin_day, start)
    if first is None:
        return []
    events: list[WasteEvent] = []
    current = first
    while current <= end:
        bins = bins_for_date(bin_day, recycle_week, green_waste_week, current, epoch)
        summary = " & ".join(bins)
        description = f"Logan City Council kerbside collection: {', '.join(bins)}."
        events.append(
            WasteEvent(
                start_date=current,
                end_date=current + timedelta(days=1),
                summary=summary,
                description=description,
                bins=bins,
            )
        )
        current += timedelta(days=7)
    return events
