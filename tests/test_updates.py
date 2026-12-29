import sys

import pytest
from test_data import ROOT

sys.path.insert(0, str(ROOT / "pipeline"))
updates = pytest.importorskip("updates")


def test_months_cross_the_year():
    assert updates.add("2026-11", 3) == "2027-02" and updates.add("2027-01", -1) == "2026-12"
    assert [updates.quarter_end(m) for m in ("2026-09", "2026-10", "2026-12", "2027-02")] == [
        "2026-09",
        "2026-09",
        "2026-12",
        "2026-12",
    ]


def test_stop_and_search_waits_for_merseyside():
    dates = [{"date": "2026-11", "stop-and-search": ["kent"]}, {"date": "2026-10", "stop-and-search": ["merseyside"]}]
    assert updates.police(dates) == "2026-11" and updates.police(dates, stops=True) == "2026-10"


def test_an_unreachable_source_is_never_called_up_to_date(monkeypatch, capsys):
    def broken():
        raise OSError("no answer")

    monkeypatch.setattr(updates, "CHECKS", {"A": lambda: ("1", "1"), "B": lambda: ("1", "2"), "C": broken})
    assert updates.check() == 1
    lines = capsys.readouterr().out.splitlines()
    assert [line.split("  ")[0] for line in lines] == ["UP TO DATE", "NEWER", "NOT CHECKED"]


def test_changes_mark_large_moves_and_missing_figures():
    found = list(updates.changes({"a": 100, "b": [5, 6], "c": 1}, {"a": 103, "b": [5, 9], "d": 2}))
    assert found == ["a: 100 -> 103", "b[1]: 6 -> 9  LOOK AT THIS", "c: 1 -> None  LOOK AT THIS", "d: None -> 2  LOOK AT THIS"]


def test_the_site_states_each_date_the_check_reads():
    for pattern in (
        r"premises register, (\d+ \w+ \d{4})",
        r"patients on 1 (\w+ \d{4})",
        r"Department for Education, (\w+ \d{4})",
        r"ticket sales, April 20\d\d to March (20\d\d)",
        r"Full (20\d\d)/\d\d bills",
    ):
        assert updates.stated(pattern)
