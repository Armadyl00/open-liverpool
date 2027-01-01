"""Check aggregation against original points and ONS assignments, independently of the builders."""

import csv
import io
import json
import re
import zipfile
from collections import Counter, defaultdict

import build
import numpy as np
import periods
import pytest
import shapely
from test_data import ROOT, data

RAW = ROOT / "raw"
BOROUGHS = {"Liverpool": "", "Sefton": "sefton/"}


@pytest.fixture(params=BOROUGHS)
def borough(request):
    """The name of a borough, and its core.js and facts.js."""
    path = BOROUGHS[request.param]
    return request.param, data(path + "core"), data(path + "facts")


def source(name):
    if not (RAW / name).exists():
        pytest.skip("run pipeline/fetch.py first")
    return RAW / name


def test_every_ward_tally_matches_the_police_points(borough):
    name, core, facts = borough
    # Query each polygon separately, independent of the spatial index and deduplication in facts.py.
    features = json.loads(source("wards.json").read_text())["features"]
    outlines = {f["properties"]["WD26CD"]: shapely.geometry.shape(f["geometry"]).buffer(0) for f in features}
    with source("crime.csv").open(encoding="utf-8") as f:
        areas = {a["c"] for a in core["areas"]}
        records = list(csv.DictReader(f))
    ours = np.array([r["lsoa"] in areas for r in records])
    end = periods.NOW["crimes"]
    assert sorted({r["month"] for r in records}) == [periods.add(end, n) for n in range(-35, 1)]
    lon, lat = (np.array([float(r[k] or "nan") for r in records]) for k in ("longitude", "latitude"))
    recent = np.array([r["month"] >= periods.add(end, -11) for r in records])
    older = np.array([periods.add(end, -17) <= r["month"] <= periods.add(end, -6) for r in records])
    asb = np.array([r["type"] == "Anti-social behaviour" for r in records])
    closed = np.array(["no suspect identified" in r["outcome"] for r in records])
    in_court = np.array([r["outcome"] in ("Awaiting court outcome", "Court result unavailable") for r in records])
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
    check(facts["city"], ours)
    for place, rows in (("OutsideWards", ours & ~used), ("FromNextDoor", used & ~ours)):
        assert facts["city"]["crimes" + place] == np.count_nonzero(rows & recent & ~asb)
        assert facts["city"]["antisocial" + place] == np.count_nonzero(rows & recent & asb)
        assert facts["city"]["outcomeCrimes" + place] == np.count_nonzero(rows & older & ~asb)


def test_ward_population_tenure_and_broadband_use_census_output_areas(borough):
    name, core, facts = borough
    with source("oa_wards.csv").open() as f:
        codes = {w["c"] for w in core["wards"]}
        links = [r for r in csv.DictReader(f) if r["ward"] in codes]
    wards = {r["oa"]: r["ward"] for r in links}
    assert len(wards) == len(links) == {"Liverpool": 1624, "Sefton": 942}[name]
    assert set(wards.values()) == codes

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
            if r["output_area"] in wards:
                addresses[wards[r["output_area"]]] += int(r["homes"])
    for ward, extra in zip(core["wards"], facts["wards"], strict=True):
        code = ward["c"]
        assert ward["v"][0] == people[code]
        assert ward["v"][4] == round(100 * social[code] / homes[code], 1)
        assert extra["online"][0] == addresses[code]


def test_ethnic_groups_match_the_census_under_the_right_names(borough):
    name, core, facts = borough
    page = (ROOT / "site/js/pages/parts.js").read_text()
    shown = re.findall(r'"(.+?)"', re.search(r"const ETHNIC_GROUPS = \[(.+?)\];", page, re.S)[1])
    mains = ["White", "Asian, Asian British or Asian Welsh", "Black, Black British, Black Welsh, Caribbean or African"]
    mains += ["Mixed or Multiple ethnic groups", "Other ethnic group"]
    with source("oa_wards.csv").open() as f:
        ward_of = {r["oa"]: r["ward"] for r in csv.DictReader(f)}

    def counts(level, code_of=lambda code: code):
        """People in each place by the Census's own group names, such as ("White", "Irish")."""
        found = defaultdict(Counter)
        with zipfile.ZipFile(source("ts021.zip")) as z, z.open(f"census2021-ts021-{level}.csv") as f:
            for r in csv.DictReader(io.TextIOWrapper(f, "utf-8-sig")):
                if code := code_of(r["geography code"]):
                    for k, v in r.items():
                        if k.startswith("Ethnic group: "):
                            found[code][tuple(k.split(": ")[1:])] += int(v)
        return found

    def check(x, census):
        detailed = {
            k[1].replace("Other Mixed or Multiple ethnic groups", "Other Mixed"): n for k, n in census.items() if len(k) == 2
        }
        detailed.pop("All usual residents", None)
        assert dict(zip(shown, x["ethnicity"], strict=True)) == detailed
        main = [census[(k,)] for k in mains]
        assert x["ethnic"] == main

    small, wards = counts("lsoa"), counts("oa", ward_of.get)
    for a, x in zip(core["areas"], facts["areas"], strict=True):
        check(x, small[a["c"]])
    for w, x in zip(core["wards"], facts["wards"], strict=True):
        check(x, wards[w["c"]])
    check(facts["city"], counts("ltla")[{"Liverpool": "E08000012", "Sefton": "E08000014"}[name]])


def test_ward_pages_list_every_area_with_homes_in_the_ward(borough):
    name, core, facts = borough
    with source("oa_wards.csv").open() as f:
        ward_of = {r["oa"]: r["ward"] for r in csv.DictReader(f)}
    with source("broadband.csv").open() as f:
        areas = {a["c"] for a in core["areas"]}
        pairs = {(r["lsoa"], ward_of[r["output_area"]]) for r in csv.DictReader(f) if r["lsoa"] in areas}
    wards_each = Counter(area for area, _ in pairs)
    assert (len(wards_each), len(pairs)) == {"Liverpool": (302, 436), "Sefton": (191, 214)}[name]
    for ward, built in zip(core["wards"], facts["wards"], strict=True):
        expected = {area: int(wards_each[area] > 1) for area, code in pairs if code == ward["c"]}
        assert {core["areas"][i]["c"]: partly for i, partly in built["areas"]} == expected


def test_area_only_figures_match_the_published_files(borough):
    """The ward ranges are read from these, so count them again from the sources with none of the pipeline's code."""
    name, core, facts = borough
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
        expected = None if ages["bp_pre_1900"] == "[c]" else 100 * int(ages["bp_pre_1900"]) / known
        assert area["age"]["shares"][0] == expected

    for file, sheet, key, at in (("imd.xlsx", "IoD2025 IMD", "LSOA code", 1), ("fuel.xlsx", "Table 4", "LSOA Code", 6)):
        found = {next((v for k, v in r.items() if k.startswith(key)), None): r for r in build.table(source(file), sheet, key)}
        for area in core["areas"]:
            row = found[area["c"]]
            if at == 1:
                expected = int(next(v for k, v in row.items() if "Decile" in k))
            else:
                poor, all_homes = (int(row[k]) for k in ("Number of households in fuel poverty", "Number of households"))
                expected = round(100 * poor / all_homes, 1)
            assert area["v"][at] == expected


def test_an_area_belongs_to_the_ward_with_most_of_its_homes(borough):
    name, core, facts = borough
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


def test_ward_housing_age_estimates_split_dwelling_counts_before_dividing(borough):
    _, core, facts = borough
    with source("oa_wards.csv").open() as f:
        ward_of = {r["oa"]: r["ward"] for r in csv.DictReader(f)}
    with zipfile.ZipFile(source("ts045.zip")) as z, z.open("census2021-ts045-oa.csv") as f:
        homes = {
            r["geography code"]: int(r["Number of cars or vans: Total: All households"])
            for r in csv.DictReader(io.TextIOWrapper(f, "utf-8-sig"))
            if r["geography code"] in ward_of
        }
    area_codes = {a["c"] for a in core["areas"]}
    by_area = defaultdict(list)
    with source("broadband.csv").open() as f:
        for r in csv.DictReader(f):
            if r["lsoa"] in area_codes:
                by_area[r["lsoa"]].append(r["output_area"])

    pre1900, known = Counter(), Counter()
    suppressed = set()
    with zipfile.ZipFile(source("built.zip")) as z, z.open("CTSOP_4_1/CTSOP4_1_2026_03_31.csv") as f:
        for r in csv.DictReader(io.TextIOWrapper(f, "utf-8-sig")):
            if r["band"] != "All" or r["ecode"] not in area_codes:
                continue
            older = int(r["bp_pre_1900"]) if r["bp_pre_1900"].isdigit() else 0
            all_ages = sum(int(v) for k, v in r.items() if k.startswith("bp_") and k != "bp_unkw" and v.isdigit())
            output_areas = by_area[r["ecode"]]
            total = sum(homes[oa] for oa in output_areas)
            for oa in output_areas:
                if homes[oa] and r["bp_pre_1900"] == "[c]":
                    suppressed.add(ward_of[oa])
                pre1900[ward_of[oa]] += older * homes[oa] / total
                known[ward_of[oa]] += all_ages * homes[oa] / total

    for ward, x in zip(core["wards"], facts["wards"], strict=True):
        expected = 100 * pre1900[ward["c"]] / known[ward["c"]]
        assert x["ageCoverage"]["known"] == pytest.approx(known[ward["c"]])
        if not expected and ward["c"] in suppressed:
            assert x["old"] is None
        else:
            assert x["old"] == pytest.approx(expected)
