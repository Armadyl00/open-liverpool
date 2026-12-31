"""Checks on the summaries written by pipeline/about.py."""

import csv
import sys

import pytest
from test_data import ROOT, core, data, facts

sys.path.insert(0, str(ROOT / "pipeline"))
import about as step  # noqa: E402

about = data("about")
wards = core["wards"]


def test_summaries_match_the_figures():
    """Fails when facts.js or core.js was rebuilt without running about.py again."""
    assert about["wards"] == [step.about(w, more, core, facts) for w, more in zip(wards, facts["wards"])]


@pytest.mark.parametrize(("ward_price", "borough_price"), [(188_000, 226_000), (187_500, 176_500)])
def test_mixed_price_never_becomes_a_verdict(ward_price, borough_price):
    ward = wards[0] | {"sold": [ward_price, 652]}
    borough = core | {"citySold": [borough_price, 7000]}
    summary = step.about(ward, facts["wards"][0], borough, facts)["say"][0]
    assert "median sold price" in summary and "mix of property types" in summary
    assert f"{step.pounds(ward_price)} from 652 sales" in summary
    assert f"{step.pounds(borough_price)} from 7,000 sales" in summary
    assert all(verdict not in summary for verdict in ("cheaper", "cost more", "cost about the same"))


def test_named_place_keeps_prices_with_one_or_few_sales():
    parts = [
        wards[0] | {"n": "First ward", "sold": [100_000, 1]},
        wards[1] | {"n": "Second ward", "sold": [200_000, 3]},
        wards[2] | {"n": "Third ward", "sold": [None, 0]},
    ]
    summary = step.named("Example", "", parts, "wards", [0] * 3, [None] * 3, core, facts)["say"][1]
    assert "First ward it was £100,000 from 1 sale" in summary
    assert "Second ward it was £200,000 from 3 sales" in summary
    assert "No standard sales in Third ward" in summary


def rate(places):
    return int(1000 * sum(x["crimes"] for x in places) / sum(x["residents"] for x in places) + 0.5)


def test_every_place_has_a_crime_rate_from_the_latest_population():
    city = facts["city"]
    label = f"residents in mid-{city['residentsYear']}"
    assert about["city"] == rate([city])
    for x, summary in zip(facts["wards"], about["wards"], strict=True):
        assert summary["rate"] == rate([x])
        assert summary["say"][-1].startswith(f"Police recorded {x['crimes']:,} crimes")
        assert f"{summary['rate']:,} per 1,000 {label}" in summary["say"][-1]
        assert ("visitors" in summary["say"][-1]) == (summary["rate"] > 1.5 * about["city"])
    for name in about["names"]:
        kind = "wards" if "wards" in name else "areas"
        inside = [facts[kind][i] for i in name[kind]]
        assert name["rates"] == [rate([x]) for x in inside]
        assert f"Police recorded {sum(x['crimes'] for x in inside):,} crimes" in name["say"][-1]
        assert label in name["say"][-1]
        assert ("visitors" in name["say"][-1]) == (max(name["rates"]) > 1.5 * about["city"])
    assert f"Crimes {step.periods.for_site()['crimes']}." in about["dates"]


def test_populations_add_up_and_match_the_source():
    for kind in ("areas", "wards"):
        assert sum(x["residents"] for x in facts[kind]) == facts["city"]["residents"]
    path = ROOT / "raw" / "population.csv"
    if not path.exists():
        pytest.skip("raw/population.csv isn't here")
    with path.open(encoding="utf-8") as f:
        found = {r["code"]: (int(r["year"]), int(r["people"])) for r in csv.DictReader(f)}
    year = facts["city"]["residentsYear"]
    assert found["E08000012"] == (year, facts["city"]["residents"])
    for kind in ("areas", "wards"):
        for place, x in zip(core[kind], facts[kind], strict=True):
            assert found[place["c"]] == (year, x["residents"]), place["n"]


def test_every_ward_that_carries_a_split_name_is_included():
    for name in (x for x in about["names"] if "wards" in x):
        carry = {i for i, w in enumerate(wards) if name["n"].removeprefix("Liverpool ").lower() in w["n"].lower()}
        assert carry == set(name["wards"]), name["n"]


def test_no_summary_gives_a_verdict():
    said = " ".join(line for x in about["wards"] + about["names"] for line in x["say"]).lower()
    assert not any(word in said for word in ("rough", "safe", "dangerous", "nice"))
