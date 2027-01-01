"""October 2026 data.police.uk archive, May 2025 to April 2026, excluding ASB."""

from collections import Counter
from types import SimpleNamespace

import facts
import periods
import pytest
from test_data import data


def test_police_outcomes():
    # Independent counts from the 12 Merseyside street CSVs, grouped by police LSOA.
    expected = {
        "Unable to prosecute suspect": (26404, 10476),
        "Investigation complete; no suspect identified": (20294, 6227),
        "Court result unavailable": (5778, 1860),
        "Local resolution": (4219, 881),
        "Awaiting court outcome": (2502, 802),
        "Status update unavailable": (1908, 595),
        "Further investigation is not in the public interest": (1246, 326),
        "Offender given a caution": (361, 75),
        "Further action is not in the public interest": (343, 146),
        "Action to be taken by another organisation": (233, 240),
        "Formal action is not in the public interest": (14, 7),
        "Suspect charged as part of another case": (9, 1),
    }
    for i, prefix in enumerate(("", "sefton/")):
        city = data(prefix + "facts")["city"]
        totals = Counter()
        for kind, n, none, court in city["outcomeTypes"]:
            outcomes = city["outcomeCounts"][kind]
            assert sum(outcomes.values()) == n
            assert (
                round(100 * (outcomes.get("Awaiting court outcome", 0) + outcomes.get("Court result unavailable", 0)) / n)
                == court
            )
            assert round(100 * outcomes.get("Investigation complete; no suspect identified", 0) / n) == none
            totals.update(outcomes)
        assert totals == {k: v[i] for k, v in expected.items()}
        assert sum(totals.values()) == city["outcomeCrimes"] == (63311, 21636)[i]
        assert city["crimes"] == (61941, 21313)[i]


def test_court_categories():
    assert facts.outcome_group("Court result unavailable") == "court"
    assert facts.outcome_group("Awaiting court outcome") == "court"
    assert facts.outcome_group("Offender sent to prison") == "other"
    with pytest.raises(ValueError, match="Unrecognised police outcome"):
        facts.outcome_group("New court category")


def test_border_records(monkeypatch):
    months = periods.police_months(periods.NOW["crimes"])

    def record(m, area, x):
        return dict(month=m, lsoa=area, longitude=x, latitude="1", type="Burglary", outcome="Local resolution")

    records = [record(m, "here", "in") for m in months for _ in range(4)]
    records.extend([record(months[-1], "here", "out"), record(months[-1], "next", "in"), record(months[-1], "next", "in")])
    monkeypatch.setattr(facts, "rows", lambda _: records)
    monkeypatch.setattr(facts, "police_wards", lambda *_: {("in", "1"): 0})
    borough, ward = {}, {}
    city = SimpleNamespace(index={"here": 0}, out={"city": borough}, everywhere=lambda: [("city", borough), (("ward", 0), ward)])
    facts.crime(city)
    assert (borough["crimes"], ward["crimes"]) == (49, 50)
    assert (borough["crimesOutsideWards"], borough["crimesFromNextDoor"]) == (1, 2)
