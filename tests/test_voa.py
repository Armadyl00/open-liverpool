"""VOA CTSOP 1.1, 31 March 2026, England LSOAs."""

import hashlib
import json

import pytest
from test_data import data


def test_voa_bands():
    # Independently extracted ecode -> [band_a through band_h, all_properties],
    # mapping only [c] to null. The total is separately rounded.
    rows = {}
    for prefix in ("", "sefton/"):
        facts = data(prefix + "facts")
        bills = facts["city"]["bills"]
        for area, row in zip(data(prefix + "core")["areas"], facts["areas"], strict=True):
            counts = row["bandCounts"]
            rows[area["c"]] = [counts, row["bandTotal"]]
            known = [(n, rate) for n, rate in zip(counts, bills, strict=True) if n is not None]
            assert row["bill"] == pytest.approx(sum(n * rate for n, rate in known) / sum(n for n, rate in known))
    assert rows["E01006512"] == [[640, 100, None, 50, None, 0, 0, None], 790]
    assert len(rows) == 493
    assert hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest() == (
        "e857653df539580885e3abfef296a6cb64d323da53ee996d965e6feae0efffc9"
    )


def test_voa_counts():
    from build import voa_count

    assert [voa_count(v) for v in ("[c]", "0", "20")] == [None, 0, 20]
    for v in ("", "[z]", "-1"):
        with pytest.raises(ValueError):
            voa_count(v)


def test_voa_ages():
    areas = {a["c"]: a["age"] for prefix in ("", "sefton/") for a in data(prefix + "core")["areas"]}
    # Regrouped independently by the start year in each CTSOP 4.1 column.
    rows = {code: [a["counts"], a["suppressed"], a["unknown"], a["total"]] for code, a in areas.items()}
    assert hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest() == (
        "373b56efcad636c31e2129969799b3d297b71592a8a5cf12dd5d98c4bb441afb"
    )
    gate = areas["E01006514"]
    assert (gate["counts"][0], gate["known"], gate["unknown"], gate["total"]) == (700, 1180, 70, 1250)
    assert gate["shares"][0] == pytest.approx(100 * 700 / 1180)
    assert sum(any(a["suppressed"]) for a in areas.values()) == 458
    assert sum(a["shares"][0] is None for a in areas.values()) == 51
    wards = [w for prefix in ("", "sefton/") for w in data(prefix + "facts")["wards"]]
    assert sum(w["ageCoverage"]["pre1900Suppressed"] for w in wards) == 39
    assert sum(0 < w["old"] < 0.5 for w in wards if w["old"] is not None) == 5


def test_age_coverage():
    import build

    row = dict.fromkeys([key for era in build.ERAS for key in era], "0")
    row.update(dict.fromkeys((f"bp_{year}" for year in range(2009, 2027)), "0"))
    row.update(bp_2000_2008="10", bp_unkw="0", all_properties="10")
    assert build.age_profile(row)["shares"] == [0, 0, 0, 0, 100]
    row.update(bp_2000_2008="[c]", bp_unkw="10")
    profile = build.age_profile(row)
    assert profile["shares"] == [None] * 5
    assert profile["counts"] == [0, 0, 0, 0, 0]
    assert profile["suppressed"] == [0, 0, 0, 0, 1]
    del row["bp_2026"]
    with pytest.raises(ValueError, match="building periods"):
        build.age_profile(row)
    assert profile["unknown"] == 10
