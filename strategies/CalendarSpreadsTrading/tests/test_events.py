from datetime import date

from calscan.events import is_trading_day, load_events


def test_events_yaml_loads_and_filters_window() -> None:
    calendar = load_events()
    assert len(calendar.events) > 20

    window = calendar.in_window(date(2026, 9, 1), date(2026, 9, 30), categories=["fomc"])
    assert [e.date for e in window] == [date(2026, 9, 16)]


def test_2027_dates_are_consistent() -> None:
    calendar = load_events()
    year = (date(2027, 1, 1), date(2027, 12, 31))

    def dates(category: str) -> list[date]:
        return [e.date for e in calendar.in_window(*year, [category])]

    assert [len(dates(c)) for c in ("fomc", "cpi", "nfp", "monthly_opex")] == [7, 12, 12, 12]
    assert date(2027, 11, 17) in dates("fomc")  # the Fed's Nov 2026 revision dropped December
    assert set(dates("quad_witching")) <= set(dates("monthly_opex"))
    for category in ("fomc", "cpi", "nfp", "monthly_opex", "spy_ex_dividend", "early_closes"):
        assert all(is_trading_day(d, calendar) for d in dates(category)), category
