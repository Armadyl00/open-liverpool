"""The ward calculation is a household-weighted estimate, not a mean of LSOA percentages."""

import json
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

import build
import facts
import fuel_poverty as fuel
import pytest
from playwright.sync_api import expect

pytest_plugins = ["test_site"]
ROOT = Path(__file__).resolve().parent.parent


def row(code, poor, homes):
    return {"LSOA Code": code, fuel.POOR: str(poor), fuel.HOUSEHOLDS: str(homes)}


def household(oa, homes):
    return {"geography code": oa, fuel.CENSUS_HOUSEHOLDS: str(homes)}


def test_weighted_denominator_not_a_mean():
    counts = fuel.counts([row("a", 10, 100), row("b", 900, 1000)], "LSOA Code", {"a", "b"})
    mapping = {"oa1": ("a", "w", "borough"), "oa2": ("b", "w", "borough")}
    estimate = fuel.ward_estimates(counts, mapping, [household("oa1", 50), household("oa2", 1000)], "borough", ["w"])["w"]
    assert estimate == {"poor": 910, "households": 1100, "splitHouseholds": 0}
    assert Fraction(100 * estimate["poor"], estimate["households"]) == Fraction(9100, 110)


def test_split_allocates_both_counts_and_conserves_exact_fractions():
    counts = {"a": (10, 100), "b": (900, 1000)}
    mapping = {"oa1": ("a", "w", "borough"), "oa2": ("a", "z", "borough"), "oa3": ("b", "w", "borough")}
    census = [household("oa1", 1), household("oa2", 2), household("oa3", 20)]
    estimates = fuel.ward_estimates(counts, mapping, census, "borough", ["w", "z"])
    assert estimates["w"] == {
        "poor": 900 + Fraction(10, 3),
        "households": 1000 + Fraction(100, 3),
        "splitHouseholds": Fraction(100, 3),
    }
    assert estimates["z"] == {"poor": Fraction(20, 3), "households": Fraction(200, 3), "splitHouseholds": Fraction(200, 3)}
    assert sum(x["poor"] for x in estimates.values()) == 910
    assert sum(x["households"] for x in estimates.values()) == 1100


@pytest.mark.parametrize(
    "bad",
    [
        [row("a", 10, 100), row("a", 11, 100)],
        [],
        [row("a", -1, 100)],
        [row("a", 101, 100)],
        [row("a", 0, 0)],
        [row("a", "", 100)],
    ],
)
def test_bad_fuel_source_counts_are_rejected(bad):
    with pytest.raises(ValueError, match="fuel poverty"):
        fuel.counts(bad, "LSOA Code", {"a"})


def test_true_zero_numerator_remains_zero():
    counts = fuel.counts([row("a", 0, 100)], "LSOA Code", {"a"})
    assert fuel.ward_estimates(counts, {"oa1": ("a", "w", "borough")}, [household("oa1", 50)], "borough", ["w"])["w"] == {
        "poor": 0,
        "households": 100,
        "splitHouseholds": 0,
    }


@pytest.mark.parametrize(
    "defect",
    [
        "missing_oa",
        "duplicate_oa",
        "missing_geography",
        "wrong_borough",
        "unknown_ward",
        "missing_households",
        "zero_weight",
        "negative_households",
    ],
)
def test_incomplete_or_invalid_household_weights_rejected(defect):
    counts = {"a": (20, 100), "b": (30, 100)}
    mapping = {"oa1": ("a", "w", "borough"), "oa2": ("b", "z", "borough")}
    census = [household("oa1", 50), household("oa2", 50)]
    if defect == "missing_oa":
        census.pop()
    elif defect == "duplicate_oa":
        census.append(household("oa2", 51))
    elif defect == "missing_geography":
        del mapping["oa2"]
    elif defect == "wrong_borough":
        mapping["oa2"] = ("b", "z", "other")
    elif defect == "unknown_ward":
        mapping["oa2"] = ("b", "unknown", "borough")
    elif defect == "missing_households":
        del census[1][fuel.CENSUS_HOUSEHOLDS]
    elif defect == "zero_weight":
        census[1] = household("oa2", 0)
    else:
        census[1] = household("oa2", -1)
    with pytest.raises(ValueError):
        fuel.ward_estimates(counts, mapping, census, "borough", ["w", "z"])


def test_borough_counts_must_reconcile(monkeypatch):
    monkeypatch.setattr(facts, "CITY", "borough")
    monkeypatch.setattr(
        build,
        "table",
        lambda path, sheet, key: (
            [row("a", 10, 100)]
            if sheet == "Table 4"
            else [{"Local Authority code [Note 4]": "borough", fuel.POOR: "11", fuel.HOUSEHOLDS: "100"}]
        ),
    )
    city = SimpleNamespace(index={"a": 0})
    with pytest.raises(ValueError, match="reconcile"):
        facts.ward_fuel_poverty(city)


def data(prefix, name):
    text = (ROOT / "site/data" / prefix / f"{name}.js").read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(text, text.index(",") + 1)[0]


@pytest.mark.parametrize("prefix,poor,homes,count", [("", 25820, 217089, 64), ("sefton", 12640, 128619, 22)])
def test_published_ward_estimates_preserve_borough_counts(prefix, poor, homes, count):
    core, data_facts = data(prefix, "core"), data(prefix, "facts")
    estimates = [w["fuelEstimate"] for w in data_facts["wards"]]
    assert len(estimates) == count == len(core["wards"])
    assert sum(x["poor"] for x in estimates) == pytest.approx(poor)
    assert sum(x["households"] for x in estimates) == pytest.approx(homes)
    assert round(100 * poor / homes, 1) == core["city"][6]
    assert all(
        0 <= x["poor"] <= x["households"] and 0 <= x["splitHouseholds"] <= x["households"] and x["households"] > 0
        for x in estimates
    )
    assert all(w["v"][6] is None for w in core["wards"])  # no published ward figure is invented


@pytest.mark.parametrize("prefix,borough", [("", "E08000012"), ("sefton", "E08000014")])
def test_raw_sources_reproduce_every_generated_estimate(prefix, borough, monkeypatch):
    raw = ROOT / "raw"
    if not all((raw / name).exists() for name in ("fuel.xlsx", "ts045.zip", "oa_wards.csv", "oa_lsoa.csv")):
        pytest.skip("requires the official source cache")
    monkeypatch.setattr(build, "RAW", raw)
    monkeypatch.setattr(facts, "RAW", raw)
    monkeypatch.setattr(facts, "CITY", borough)
    core, existing = data(prefix, "core"), data(prefix, "facts")
    city = SimpleNamespace(
        index={a["c"]: i for i, a in enumerate(core["areas"])}, wards=core["wards"], out={"wards": [{} for _ in core["wards"]]}
    )
    facts.ward_fuel_poverty(city)
    for made, old in zip(city.out["wards"], existing["wards"], strict=True):
        assert made["fuelEstimate"] == old["fuelEstimate"]


@pytest.mark.parametrize(
    "code,percent,split,borough",
    [
        ("E05015292", 19, 20, ""),
        ("E05015331", 12, 35, ""),
        ("E05015279", 17, 21, ""),
        ("E05015285", 13, 43, ""),
        ("E05016331", 10, 0, "sefton/"),
        ("E05015332", 7, 100, ""),
    ],
)
def test_ward_fuel_headline_is_weighted_and_keeps_source_range(visit, code, percent, split, borough):
    page = visit(f"#/{borough}ward/{code}?show=fuel", width=390)
    sentence = page.locator(".sentence")
    expect(sentence).to_contain_text(f"About {percent}% of households in fuel poverty")
    expect(sentence).to_contain_text("OpenLiverpool ward estimate, 2024")
    expect(sentence).not_to_contain_text("2021 Census household shares")
    detail = page.locator(".estimate-details")
    expect(detail.locator(".cap")).not_to_be_visible()
    detail.locator("summary").click()
    expect(detail.locator(".cap")).to_be_visible()
    expect(detail).to_contain_text("not official ward data")
    expect(detail).to_contain_text("2021 Census household shares")
    expect(detail.get_by_role("link", name="Sources and definitions")).to_be_visible()
    if split:
        expect(detail).to_contain_text(
            f"About {split}% of the estimated household count comes from small areas assigned to more than one ward"
        )
    else:
        expect(detail).to_contain_text("No contributing small area is split")
    expect(sentence).to_contain_text("Small-area range:")
    table = page.locator(".figures").get_by_role("row", name="Homes in fuel poverty")
    expect(table).to_contain_text("Ward estimate, 2024")
    expect(table).to_contain_text(f"About {percent}%")
    expect(table).to_contain_text("Small-area range:")
    page.locator("#show").select_option("tax")
    expect(detail).not_to_be_visible()
    assert page.locator(".rank li").count() > 0
