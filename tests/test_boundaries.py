"""Check aggregation against original points and ONS assignments, independently of the builders."""

import csv
import io
import json
import zipfile
from collections import Counter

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
