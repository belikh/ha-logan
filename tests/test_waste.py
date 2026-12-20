"""Tests for Logan City Council kerbside waste schedule calculations."""

from datetime import date

import pytest

from custom_components.logan.waste import (
    BIN_GENERAL,
    BIN_GREEN_WASTE,
    BIN_RECYCLING,
    EPOCH,
    bins_for_date,
    collection_type,
    green_waste_out_tonight,
    is_green_waste_week,
    is_recycle_week,
    next_collection_date,
    next_green_waste_date,
    next_recycle_date,
    normalise_week,
    normalise_weekday,
    put_bins_out_tonight,
    put_out_tonight,
    recycling_out_tonight,
    this_week_bins,
    upcoming_events,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("MON", "MONDAY"),
        ("tue", "TUESDAY"),
        (" Wednesday ", "WEDNESDAY"),
        ("thu", "THURSDAY"),
        ("FRI", "FRIDAY"),
        ("sat", "SATURDAY"),
        ("sun", "SUNDAY"),
        ("", None),
        (None, None),
        ("FUNDY", None),
    ],
)
def test_normalise_weekday(raw: str | None, expected: str | None) -> None:
    assert normalise_weekday(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Week 1", "WEEK 1"),
        ("  week   2 ", "WEEK 2"),
        ("WEEK 3", None),
        ("", None),
        (None, None),
    ],
)
def test_normalise_week(raw: str | None, expected: str | None) -> None:
    assert normalise_week(raw) == expected


def test_next_collection_date() -> None:
    assert next_collection_date("MON", date(2026, 11, 7)) == date(2026, 11, 9)
    assert next_collection_date("saturday", date(2026, 11, 7)) == date(2026, 11, 7)
    assert next_collection_date("BOGUS", date(2026, 11, 7)) is None
    assert next_collection_date(None, date(2026, 11, 7)) is None


def test_fortnight_rotation_from_epoch() -> None:
    assert is_recycle_week("Week 1", EPOCH) is True
    assert is_recycle_week("Week 2", EPOCH) is False
    assert is_recycle_week("Week 1", date(2026, 1, 12)) is False
    assert is_recycle_week("Week 2", date(2026, 1, 12)) is True
    assert is_recycle_week("Week 1", date(2026, 1, 19)) is True
    assert is_recycle_week(None, EPOCH) is False


def test_green_waste_is_opt_in_not_assumed() -> None:
    assert is_green_waste_week(None, date(2026, 1, 12)) is False
    assert is_green_waste_week("Week 2", date(2026, 1, 12)) is True
    assert next_green_waste_date("MON", None, EPOCH) is None
    assert next_green_waste_date("MON", "Week 2", EPOCH) == date(2026, 1, 12)
    assert next_green_waste_date("MON", "Week 1", EPOCH) == EPOCH


def test_next_recycle_date() -> None:
    assert next_recycle_date("WED", "Week 1", date(2026, 1, 5)) == date(2026, 1, 7)
    assert next_recycle_date("WED", "Week 2", date(2026, 1, 5)) == date(2026, 1, 14)
    assert next_recycle_date("WED", None, date(2026, 1, 5)) is None
    assert next_recycle_date("BOGUS", "Week 1", date(2026, 1, 5)) is None


def test_bins_for_date_handles_general_only_and_same_week_both() -> None:
    assert bins_for_date("MON", "Week 1", None, date(2026, 1, 6)) == ()
    assert bins_for_date("MON", "Week 1", None, EPOCH) == (BIN_GENERAL, BIN_RECYCLING)
    assert bins_for_date("MON", "Week 1", None, date(2026, 1, 12)) == (BIN_GENERAL,)
    assert bins_for_date("MON", "Week 1", "Week 2", date(2026, 1, 12)) == (
        BIN_GENERAL,
        BIN_GREEN_WASTE,
    )
    assert bins_for_date("MON", "Week 1", "Week 1", EPOCH) == (
        BIN_GENERAL,
        BIN_RECYCLING,
        BIN_GREEN_WASTE,
    )


def test_this_week_bins_and_collection_type() -> None:
    assert this_week_bins("MON", "Week 1", "Week 2", date(2026, 1, 5)) == (
        BIN_GENERAL,
        BIN_RECYCLING,
    )
    assert collection_type("MON", "Week 1", "Week 2", date(2026, 1, 5)) == "Recycling"
    assert collection_type("MON", "Week 1", "Week 2", date(2026, 1, 6)) == "Green Waste"
    assert (
        collection_type("MON", "Week 1", None, date(2026, 1, 6)) == "General Waste only"
    )
    assert collection_type("INVALID", "Week 1", None, date(2026, 1, 6)) == "Unknown"


def test_tonight_helpers() -> None:
    sunday_before_w1 = date(2026, 1, 4)
    sunday_before_w2 = date(2026, 1, 11)
    assert put_bins_out_tonight("MON", sunday_before_w1) is True
    assert put_out_tonight("MON", sunday_before_w1) is True
    assert put_bins_out_tonight("TUE", sunday_before_w1) is False
    assert recycling_out_tonight("MON", "Week 1", sunday_before_w1) is True
    assert recycling_out_tonight("MON", "Week 1", sunday_before_w2) is False
    assert green_waste_out_tonight("MON", "Week 2", sunday_before_w1) is False
    assert green_waste_out_tonight("MON", "Week 2", sunday_before_w2) is True
    assert green_waste_out_tonight("MON", None, sunday_before_w2) is False


def test_upcoming_events_range_and_exclusive_end() -> None:
    events = upcoming_events("MON", "Week 1", "Week 2", EPOCH, date(2026, 1, 19))
    assert len(events) == 3
    assert events[0].start_date == date(2026, 1, 5)
    assert events[0].end_date == date(2026, 1, 6)
    assert events[0].summary == "General Waste & Recycling"
    assert events[1].start_date == date(2026, 1, 12)
    assert events[1].summary == "General Waste & Green Waste"
    assert upcoming_events("MON", "Week 1", None, date(2026, 2, 1), EPOCH) == []
    assert upcoming_events("BAD", "Week 1", None, EPOCH, date(2026, 2, 1)) == []
