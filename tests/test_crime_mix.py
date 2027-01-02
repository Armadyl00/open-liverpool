"""Merseyside Police, May 2025 to April 2026, grouped by police LSOA excluding ASB."""

from fractions import Fraction

import pytest
from playwright.sync_api import expect
from test_data import data

pytest_plugins = ["test_site"]


@pytest.mark.parametrize("prefix,code,percent", [("", "E01006523", 37), ("sefton/", "E01006960", 27)])
def test_crime_mix_rounds_once(visit, prefix, code, percent):
    page = visit(f"#/{prefix}area/{code}?show=crime")
    expect(page.locator(".detail")).to_contain_text(f"would give {percent}%.")

    # Rebuild borough rates independently from neighbourhood counts, without using city percentages.
    areas = data(prefix + "facts")["areas"]
    totals = {}
    for area in areas:
        for kind, count, none in area["outcomeTypes"]:
            total, closed = totals.get(kind, (0, 0))
            totals[kind] = total + count, closed + none
    rates = {kind: Fraction(closed, total) for kind, (total, closed) in totals.items()}
    expected = []
    for area in areas:
        weighted = sum(count * rates[kind] for kind, count, _ in area["outcomeTypes"])
        expected.append(int(100 * weighted / area["outcomeCrimes"] + Fraction(1, 2)))
    assert page.evaluate("facts.areas.map(usualCrime)") == expected
    assert page.evaluate("usualCrime({outcomeTypes: [], outcomeCrimes: 0})") is None
    cases = page.evaluate("""() => {
        const city = facts.city;
        const [kind, total] = city.outcomeTypes[0];
        const local = {outcomeTypes: [[0, 1, 0]], outcomeCrimes: 1};
        city.outcomeCounts[kind] = {"Local resolution": total};
        const zero = usualCrime(local);
        city.outcomeTypes[0][1] = 0;
        const empty = usualCrime(local);
        city.outcomeTypes[0][1] = total;
        delete city.outcomeCounts[kind];
        return [zero, empty, usualCrime(local)];
    }""")
    assert cases == [0, None, None]
