"""Ethiopian (Amete Mihret) ↔ Gregorian date conversion for official documents.

All database dates are Gregorian (rule 16). Official letters and certificates display
both calendars, so documents call `format_dual_date`. The conversion is pure arithmetic
(no database access) and is unit-tested against known reference pairs.
"""

from __future__ import annotations

from datetime import date

ETHIOPIAN_MONTHS = (
    "Meskerem",
    "Tikimt",
    "Hidar",
    "Tahsas",
    "Tir",
    "Yekatit",
    "Megabit",
    "Miazia",
    "Ginbot",
    "Sene",
    "Hamle",
    "Nehase",
    "Pagume",
)

GREGORIAN_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)

# JDN of 1 Meskerem 2016 E.C. = 12 September 2023 G.C.
_JDN_MESKEREM_1_2016 = 2460200
_EPOCH_JDN = _JDN_MESKEREM_1_2016 - (365 * 2015 + 2016 // 4)


def _gregorian_to_jdn(value: date) -> int:
    a = (14 - value.month) // 12
    y = value.year + 4800 - a
    m = value.month + 12 * a - 3
    return (
        value.day
        + (153 * m + 2) // 5
        + 365 * y
        + y // 4
        - y // 100
        + y // 400
        - 32045
    )


def _jdn_to_gregorian(jdn: int) -> date:
    a = jdn + 32044
    b = (4 * a + 3) // 146097
    c = a - (146097 * b) // 4
    d = (4 * c + 3) // 1461
    e = c - (1461 * d) // 4
    m = (5 * e + 2) // 153
    day = e - (153 * m + 2) // 5 + 1
    month = m + 3 - 12 * (m // 10)
    year = 100 * b + d - 4800 + m // 10
    return date(year, month, day)


def _is_ethiopian_leap_year(year: int) -> bool:
    """Ethiopian leap years have a 6th Pagume day; they satisfy year % 4 == 3."""
    return year % 4 == 3


def _days_before_ethiopian_year(year: int) -> int:
    """Days from 1 Meskerem 1 E.C. to 1 Meskerem of `year`."""
    return 365 * (year - 1) + year // 4


def ethiopian_to_gregorian(year: int, month: int, day: int) -> date:
    """Convert an Ethiopian (Amete Mihret) date to a Gregorian `date`."""
    if year < 1:
        raise ValueError("Ethiopian year must be at least 1.")
    if not 1 <= month <= 13:
        raise ValueError("Ethiopian month must be between 1 and 13.")
    max_day = 30
    if month == 13:
        max_day = 6 if _is_ethiopian_leap_year(year) else 5
    if not 1 <= day <= max_day:
        raise ValueError(f"Ethiopian day must be between 1 and {max_day} for this month.")
    offset_in_year = (month - 1) * 30 + (day - 1) if month <= 12 else 360 + (day - 1)
    jdn = _EPOCH_JDN + _days_before_ethiopian_year(year) + offset_in_year
    return _jdn_to_gregorian(jdn)


def gregorian_to_ethiopian(value: date) -> tuple[int, int, int]:
    """Convert a Gregorian `date` to (year, month, day) in the Ethiopian calendar."""
    if not isinstance(value, date):
        raise TypeError("gregorian_to_ethiopian expects a datetime.date.")
    days = _gregorian_to_jdn(value) - _EPOCH_JDN
    # Approximate year then adjust to the exact range.
    year = max(1, days // 365 + 1)
    while _days_before_ethiopian_year(year) > days:
        year -= 1
    while _days_before_ethiopian_year(year + 1) <= days:
        year += 1
    day_of_year = days - _days_before_ethiopian_year(year)
    if day_of_year < 360:
        month = day_of_year // 30 + 1
        day = day_of_year % 30 + 1
    else:
        month = 13
        day = day_of_year - 360 + 1
    return year, month, day


def format_gregorian_date(value: date) -> str:
    return f"{value.day} {GREGORIAN_MONTHS[value.month - 1]} {value.year} G.C."


def format_ethiopian_date(value: date) -> str:
    year, month, day = gregorian_to_ethiopian(value)
    return f"{day} {ETHIOPIAN_MONTHS[month - 1]} {year} E.C."


def format_dual_date(value: date) -> str:
    """Format a Gregorian date with its Ethiopian equivalent for official documents."""
    return f"{format_gregorian_date(value)} ({format_ethiopian_date(value)})"
