"""Ethiopian ↔ Gregorian conversion tests (rule 16 / architecture §7)."""

from datetime import date, timedelta

import pytest

from apps.common.ethiopian_date import (
    ethiopian_to_gregorian,
    format_dual_date,
    format_ethiopian_date,
    format_gregorian_date,
    gregorian_to_ethiopian,
)


@pytest.mark.parametrize(
    ("gregorian", "ethiopian"),
    [
        (date(2023, 9, 12), (2016, 1, 1)),  # 1 Meskerem 2016
        (date(2024, 9, 11), (2017, 1, 1)),
        (date(2025, 9, 11), (2018, 1, 1)),
        (date(2026, 9, 11), (2019, 1, 1)),
        (date(2026, 12, 27), (2019, 4, 18)),  # 18 Tahsas 2019
        (date(2027, 9, 12), (2020, 1, 1)),
    ],
)
def test_known_reference_pairs(gregorian, ethiopian):
    assert gregorian_to_ethiopian(gregorian) == ethiopian
    assert ethiopian_to_gregorian(*ethiopian) == gregorian


def test_roundtrip_over_forty_years():
    current = date(2000, 1, 1)
    end = date(2040, 12, 31)
    while current <= end:
        year, month, day = gregorian_to_ethiopian(current)
        assert ethiopian_to_gregorian(year, month, day) == current
        current += timedelta(days=1)


def test_pagume_length_reflects_ethiopian_leap_year():
    # 2015 E.C. is an Ethiopian leap year (2015 % 4 == 3) -> Pagume has 6 days.
    assert ethiopian_to_gregorian(2015, 13, 6) == date(2023, 9, 11)
    with pytest.raises(ValueError):
        ethiopian_to_gregorian(2015, 13, 7)
    # 2016 E.C. is not a leap year -> Pagume has 5 days.
    assert ethiopian_to_gregorian(2016, 13, 5) == date(2024, 9, 10)
    with pytest.raises(ValueError):
        ethiopian_to_gregorian(2016, 13, 6)


@pytest.mark.parametrize(
    ("args",),
    [
        ((0, 1, 1),),
        ((2019, 0, 1),),
        ((2019, 14, 1),),
        ((2019, 1, 0),),
        ((2019, 1, 31),),
    ],
)
def test_invalid_ethiopian_dates_raise(args):
    with pytest.raises(ValueError):
        ethiopian_to_gregorian(*args)


def test_formatting_helpers():
    value = date(2026, 12, 27)
    assert format_gregorian_date(value) == "27 December 2026 G.C."
    assert format_ethiopian_date(value) == "18 Tahsas 2019 E.C."
    assert format_dual_date(value) == "27 December 2026 G.C. (18 Tahsas 2019 E.C.)"
