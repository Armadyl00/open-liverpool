"""The new-build share and premium reconcile with raw/sales.csv for both boroughs."""

import csv
import json
from pathlib import Path

import pytest
from periods import SALES

ROOT = Path(__file__).resolve().parent.parent
PLACES = [("", "Liverpool"), ("sefton/", "Sefton")]


def data(place, name):
    text = (ROOT / "site/data" / place / f"{name}.js").read_text(encoding="utf-8")
    return json.loads(text[text.index(",") + 1 : text.rindex(")")])


def postcodes_of(search):
    return {p.split(":")[0]: [int(x) for x in p.split(":")[1:]] for p in search["postcodes"].split()}


@pytest.mark.parametrize("place,council", PLACES)
def test_new_build_totals_reconcile(place, council):
    path = ROOT / "raw/sales.csv"
    if not path.exists():
        pytest.skip("run pipeline/fetch.py first")
    core, facts, search = data(place, "core"), data(place, "facts"), data(place, "search")
    postcodes = postcodes_of(search)
    ward_new, ward_total = [0] * len(core["wards"]), [0] * len(core["wards"])
    city_new = city_total = 0
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if not (
                r["council"] == council and r["category"] == "A" and r["type"] in "DSTF" and SALES[0] <= r["date"] < SALES[1]
            ):
                continue
            city_total += 1
            if r["new"] == "Y":
                city_new += 1
            location = postcodes.get(r["postcode"].replace(" ", ""))
            if location:
                ward = location[1] if len(location) == 2 else core["areas"][location[0]]["w"]
                ward_total[ward] += 1
                if r["new"] == "Y":
                    ward_new[ward] += 1
    assert facts["city"]["newBuild"] == [city_new, city_total]
    for i, x in enumerate(facts["wards"]):
        assert x["newBuild"] == [ward_new[i], ward_total[i]], core["wards"][i]["n"]


@pytest.mark.parametrize("place,council", PLACES)
def test_new_build_types_are_consistent(place, council):
    facts = data(place, "facts")
    for x in [facts["city"], *facts["areas"], *facts["wards"]]:
        new, total = x["newBuild"]
        new_count = existing_count = 0
        for kind in "TSDF":
            made_median, made_used, old_median, old_used = x["newTypes"][kind]
            assert (made_median is None) == (made_used == 0)
            assert (old_median is None) == (old_used == 0)
            new_count += made_used
            existing_count += old_used
        assert new == new_count
        assert total == new + existing_count
