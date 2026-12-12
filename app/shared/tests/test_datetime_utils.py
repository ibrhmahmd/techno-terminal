from datetime import date, datetime, timezone

from unittest.mock import patch

from app.shared.datetime_utils import age_in_years, cairo_day_bounds, cairo_today


def test_cairo_day_bounds_start_is_previous_day_2100_utc_in_summer():
    start, end = cairo_day_bounds(date(2026, 10, 14))
    assert start == datetime(2026, 10, 13, 21, 0, tzinfo=timezone.utc)
    assert end == datetime(2026, 10, 14, 21, 0, tzinfo=timezone.utc)


def test_cairo_today_returns_a_date():
    value = cairo_today()
    assert isinstance(value, date) and not isinstance(value, datetime)


def test_age_in_years_counts_birthday_only_once_reached():
    with patch("app.shared.datetime_utils.cairo_today", return_value=date(2026, 6, 1)):
        assert age_in_years(date(2014, 6, 1)) == 12
        assert age_in_years(date(2014, 6, 2)) == 11
        assert age_in_years(datetime(2014, 5, 31, 12, 0)) == 12
        assert age_in_years(None) is None
