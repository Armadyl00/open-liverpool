"""Check aggregation against original points and ONS assignments, independently of the builders."""

import csv
import io
import json
import zipfile
from collections import Counter

import build
import numpy as np
import periods
import pytest
import shapely
from test_data import ROOT, core, facts

RAW = ROOT / "raw"


def source(name):
    if not (RAW / name).exists():
        pytest.skip("run pipeline/fetch.py first")
    return RAW / name


def test_every_ward_tally_matches_the_police_points():
    # Query each polygon separately, independent of the spatial index and deduplication in facts.py.
    features = json.loads(source("wards.json").read_text())["features"]
    outlines = {f["properties"]["WD25CD"]: shapely.geometry.shape(f["geometry"]).buffer(0) for f in features}
    with source("crime.csv").open(encoding="utf-8") as f:
        records = list(csv.DictReader(f))
    end = periods.NOW["crimes"]
    assert sorted({r["month"] for r in records}) == [periods.add(end, n) for n in range(-17, 1)]
    lon, lat = (np.array([float(r[k] or "nan") for r in records]) for k in ("longitude", "latitude"))
    recent = np.array([r["month"] >= periods.add(end, -11) for r in records])
    older = np.array([r["month"] <= periods.add(end, -6) for r in records])
    asb = np.array([r["type"] == "Anti-social behaviour" for r in records])
    closed = np.array(["no suspect identified" in r["outcome"] for r in records])
    in_court = np.array(["court" in r["outcome"].lower() for r in records])
    used = np.zeros(len(records), dtype=bool)

    def check(built, inside):
        assert built["crimes"] == np.count_nonzero(inside & recent & ~asb)
        assert built["antisocial"] == np.count_nonzero(inside & recent & asb)
        cases = inside & older & ~asb
        n = np.count_nonzero(cases)
        assert built["outcomeCrimes"] == n
        for result, mask in (("crime", closed), ("court", in_court)):
            expected = round(100 * np.count_nonzero(cases & mask) / n) if n >= 50 else None
            assert built[result] == expected

    for ward, built in zip(core["wards"], facts["wards"], strict=True):
        inside = shapely.contains_xy(outlines[ward["c"]], lon, lat)
        assert not (inside & used).any()
        used |= inside
        check(built, inside)
    check(facts["city"], np.ones(len(records), dtype=bool))
    assert facts["city"]["crimesOutsideWards"] == np.count_nonzero(~used & recent & ~asb)


def test_ward_population_tenure_and_broadband_use_census_output_areas():
    with source("oa_wards.csv").open() as f:
        links = list(csv.DictReader(f))
    wards = {r["oa"]: r["ward"] for r in links}
    assert len(wards) == len(links) == 1624
    assert set(wards.values()) == {w["c"] for w in core["wards"]}

    def sum_column(name, *terms):
        totals = [Counter() for _ in terms]
        with zipfile.ZipFile(source(name + ".zip")) as z, z.open("census2021-" + name + "-oa.csv") as f:
            reader = csv.reader(io.TextIOWrapper(f, "utf-8-sig"))
            columns = [word.split(";")[0] for word in next(reader)]
            indices = [columns.index(k) for k in terms]
            index = columns.index("geography code")
            for row in reader:
                if ward := wards.get(row[index]):
                    for counts, col in zip(totals, indices, strict=True):
                        counts[ward] += int(row[col])
        return totals

    (people,) = sum_column("ts001", "Residence type: Total")
    homes, social = sum_column("ts054", "Tenure of household: Total: All households", "Tenure of household: Social rented")
    addresses = Counter()
    with source("broadband.csv").open() as f:
        for r in csv.DictReader(f):
            if r["lsoa"]:
                addresses[wards[r["output_area"]]] += int(r["homes"])
    for ward, extra in zip(core["wards"], facts["wards"], strict=True):
        code = ward["c"]
        assert ward["v"][0] == people[code]
        assert ward["v"][4] == round(100 * social[code] / homes[code], 1)
        assert extra["online"][0] == addresses[code]


def test_ward_pages_list_every_area_with_homes_in_the_ward():
    with source("oa_wards.csv").open() as f:
        ward_of = {r["oa"]: r["ward"] for r in csv.DictReader(f)}
    with source("broadband.csv").open() as f:
        pairs = {(r["lsoa"], ward_of[r["output_area"]]) for r in csv.DictReader(f) if r["lsoa"]}
    wards_each = Counter(area for area, _ in pairs)
    assert len(wards_each) == 302 and len(pairs) == 436
    for ward, built in zip(core["wards"], facts["wards"], strict=True):
        expected = {area: int(wards_each[area] > 1) for area, code in pairs if code == ward["c"]}
        assert {core["areas"][i]["c"]: partly for i, partly in built["areas"]} == expected


def test_area_only_figures_match_the_published_files():
    """The ward ranges are read from these, so count them again from the sources with none of the pipeline's code."""
    codes = [a["c"] for a in core["areas"]]
    fires = Counter()
    with source("fires.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            fires[r["lsoa"]] += int(r["fires"]) if r["cause"] == "Deliberate" else 0
    assert [x["fires"] for x in facts["areas"]] == [fires[c] for c in codes]

    def table(name, ending):
        with zipfile.ZipFile(source(name)) as z:
            path = next(n for n in z.namelist() if n.endswith(ending))
            return list(csv.DictReader(io.TextIOWrapper(z.open(path), "utf-8-sig")))

    number = lambda v: int(v) if v.isdigit() else 0
    bills = facts["city"]["bills"]
    homes = {r["ecode"]: [number(r["band_" + b]) for b in "abcdefgh"] for r in table("bands.zip", "2026_03_31.csv")}
    old = {r["ecode"]: r for r in table("built.zip", ".csv") if r["band"] == "All"}
    for area, built in zip(core["areas"], facts["areas"], strict=True):
        bands, ages = homes[area["c"]], old[area["c"]]
        assert abs(built["bill"] - sum(n * b for n, b in zip(bands, bills)) / sum(bands)) <= 0.5
        known = sum(number(v) for k, v in ages.items() if k.startswith("bp_") and k != "bp_unkw")
        assert abs(area["age"][0] - 100 * number(ages["bp_pre_1900"]) / known) < 1

    for name, sheet, key, at in (("imd.xlsx", "IoD2025 IMD", "LSOA code", 1), ("fuel.xlsx", "Table 4", "LSOA Code", 6)):
        found = {next((v for k, v in r.items() if k.startswith(key)), None): r for r in build.table(source(name), sheet, key)}
        for area in core["areas"]:
            row = found[area["c"]]
            if at == 1:
                expected = int(next(v for k, v in row.items() if "Decile" in k))
            else:
                poor, all_homes = (int(row[k]) for k in ("Number of households in fuel poverty", "Number of households"))
                expected = round(100 * poor / all_homes, 1)
            assert area["v"][at] == expected


def test_an_area_belongs_to_the_ward_with_most_of_its_homes():
    with source("oa_wards.csv").open() as f:
        ward_of = {r["oa"]: r["ward"] for r in csv.DictReader(f)}
    with source("broadband.csv").open() as f:
        area_of = {r["output_area"]: r["lsoa"] for r in csv.DictReader(f) if r["lsoa"]}
    homes = Counter()
    with zipfile.ZipFile(source("ts045.zip")) as z, z.open("census2021-ts045-oa.csv") as f:
        for r in csv.DictReader(io.TextIOWrapper(f, "utf-8-sig")):
            if r["geography code"] in area_of:
                total = next(int(v) for k, v in r.items() if k.split(";")[0].endswith("Total: All households"))
                homes[area_of[r["geography code"]], ward_of[r["geography code"]]] += total
    for area in core["areas"]:
        shares = {ward: n for (code, ward), n in homes.items() if code == area["c"]}
        assert shares[core["wards"][area["w"]]["c"]] == max(shares.values()), area["n"]
