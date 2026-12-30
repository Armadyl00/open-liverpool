"""Checks on the summaries written by pipeline/about.py."""

import sys

from test_data import ROOT, core, data, facts

sys.path.insert(0, str(ROOT / "pipeline"))
import about as step  # noqa: E402

about = data("about")
wards = core["wards"]


def test_summaries_match_the_figures():
    """Fails when facts.js or core.js was rebuilt without running about.py again."""
    assert about["wards"] == [step.about(w, more, core, facts) for w, more in zip(wards, facts["wards"])]


def test_crime_rate_is_worked_out_from_residents():
    toxteth = next(i for i, w in enumerate(wards) if w["n"] == "Toxteth")
    assert about["wards"][toxteth]["rate"] == int(1000 * facts["wards"][toxteth]["crimes"] / wards[toxteth]["v"][0] + 0.5)
    assert about["city"] == int(1000 * facts["city"]["crimes"] / 486088 + 0.5)
    assert "per 1,000 residents counted in 2021" in about["wards"][toxteth]["say"][-1]


def test_do_not_use_resident_rates_for_visitor_districts():
    for w, x, summary in zip(wards, facts["wards"], about["wards"]):
        central = w["n"] in {"City Centre North", "City Centre South", "Waterfront North", "Waterfront South"}
        assert (summary["rate"] is None) == central
        assert summary["say"][-1].startswith(f"Police recorded {x['crimes']:,} crimes")
        if central:
            assert "visitors" in summary["say"][-1] and "per 1,000" not in summary["say"][-1]
    for name in about["names"]:
        central = name["n"] in {"Liverpool city centre", "Baltic Triangle", "Georgian Quarter", "Ropewalks"}
        assert (name["rates"] is None) == central
        assert ("per 1,000" not in name["say"][-1]) == central
        kind = "wards" if "wards" in name else "areas"
        total = sum(facts[kind][i]["crimes"] for i in name[kind])
        assert f"Police recorded {total:,} crimes" in name["say"][-1]
    assert f"Crimes {step.periods.for_site()['crimes']}." in about["dates"]


def test_every_ward_that_carries_a_split_name_is_included():
    for name in (x for x in about["names"] if "wards" in x):
        carry = {i for i, w in enumerate(wards) if name["n"].removeprefix("Liverpool ").lower() in w["n"].lower()}
        assert carry == set(name["wards"]), name["n"]


def test_no_summary_gives_a_verdict():
    said = " ".join(line for x in about["wards"] + about["names"] for line in x["say"]).lower()
    assert not any(word in said for word in ("rough", "safe", "dangerous", "nice"))
