"""Generate a staged food-only snapshot from validated raw inputs and existing published geography.

Never writes to site/data or raw. Both boroughs must pass before the result directory is installed.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import build
import facts
import fetch
import numpy as np
from places import HERE, PLACES

INPUTS = ("codepo.zip", "lsoa_wgs84.json", "lsoa_bng.json", "food_Liverpool.xml", "food_Sefton.xml", "food_cities.json")
BASE_FILES = tuple(p.path + name + ".js" for p in PLACES.values() for name in ("core", "search", "points", "facts", "onstreet"))
CITY_FIELDS = {"foodDate", "pending", "foodStreets", "take", "takeStreets", "ratings", "ages", "low", "old", "unrated"}
AREA_FIELDS = {"food", "take", "shops"}
WARD_FIELDS = {"food", "take"}


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def checked_postcodes(city):
    """Reject a changed postcode vintage, including movement within the existing geography."""
    if tuple(facts.built("core")["origin"]) != build.ORIGIN:
        raise ValueError("Published map origin differs from the build origin")
    points = build.postcode_points()
    if set(points) != set(city.postcodes):
        raise ValueError(f"{HERE.name}: postcode coverage differs from the published search index")
    xy = np.array([points[c] for c in city.postcodes], dtype=int)
    packed = facts.built("points")
    if len(packed) != 6 * len(xy):
        raise ValueError("Published postcode points don't match the search index")
    old = np.array([int(packed[i : i + 3], 36) for i in range(0, len(packed), 3)]).reshape(-1, 2)
    if not np.array_equal(xy - xy.min(0), old):
        raise ValueError(f"{HERE.name}: postcode positions differ from the published snapshot")
    mapped = build.postcodes(city.shapes)
    expected = {code: (area, city.wards[ward]["c"]) for code, (area, ward) in city.postcodes.items()}
    if mapped != expected:
        raise ValueError(f"{HERE.name}: official postcode area/ward mapping differs from the published snapshot")


def merge_food(old, new):
    """The output of facts.food is the entire allowed replacement, never arbitrary fields."""
    city_fields = CITY_FIELDS | ({"foodBusinesses"} if "foodBusinesses" in old["city"] else set())
    if set(new) != {"city", "areas", "wards"} or set(new["city"]) != city_fields:
        raise ValueError("Unexpected food field")
    if new["city"]["foodDate"] < old["city"]["foodDate"]:
        raise ValueError("Older food extract")
    for level, fields in (("areas", AREA_FIELDS), ("wards", WARD_FIELDS)):
        for before, after in zip(old[level], new[level], strict=True):
            if set(after) != fields or not fields <= set(before):
                raise ValueError(f"Unexpected {level} food field")
            before.update(after)
    if not city_fields <= set(old["city"]):
        raise ValueError("Missing baseline city food fields")
    old["city"].update(new["city"])
    return old


def borough(raw, stage):
    build.RAW = facts.RAW = raw
    city = facts.City(food_only=True)
    checked_postcodes(city)
    # Do not read raw sales or rebuild another dataset to update a directory.
    facts.food(city)
    values = merge_food(facts.built("facts"), city.out)
    street = facts.built("onstreet")
    for row, count in zip(street, facts.food_street_counts(city), strict=True):
        row[2] = count
    for name, value in (("food", city.directory), ("facts", values), ("onstreet", street)):
        build.write(HERE.path + name, value, folder=stage)
    print(f"{HERE.name}: {city.directory['date']}, {len(city.directory['places']):,} public businesses")


def download(raw):
    """Fetch only the six inputs into a new private folder, recording official URLs and checksums."""
    raw = raw.resolve()
    if raw.exists() or not raw.parent.is_dir():
        raise ValueError("Choose a new raw-input directory with an existing parent")
    with tempfile.TemporaryDirectory(dir=raw.parent) as temporary:
        stage = Path(temporary) / "inputs"
        stage.mkdir()
        geographic = {}
        for name in INPUTS[:3]:
            url, params = fetch.SOURCES[name]
            response = fetch.get(url, params=params)
            path = stage / name
            path.write_bytes(response.content)
            fetch.validate_source(path)
            geographic[name] = {"url": url, "params": params, "sha256": digest(path)}
        authorities = {}
        previous_raw = fetch.RAW
        try:
            fetch.RAW = stage
            fetch.food(stage / "food_cities.json", audit=authorities)
        finally:
            fetch.RAW = previous_raw
        receipt = {"geography": geographic, "fsa": authorities}
        (stage / "food-source-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
        stage.rename(raw)


def stage_food(raw, output):
    raw, output = raw.resolve(), output.resolve()
    if output.exists() or output == build.DATA.resolve() or build.DATA.resolve() in output.parents:
        raise ValueError("Choose a new staging directory outside the live data tree")
    if not output.parent.is_dir():
        raise ValueError("The staging directory's parent must exist")
    for name in INPUTS:
        if not (raw / name).is_file():
            raise ValueError(f"Missing food refresh input {name}")
    for name in INPUTS[:3]:
        fetch.validate_source(raw / name)
    names = set(PLACES)
    # All eleven authorities are included in the existing food comparison.
    summary = json.loads((raw / "food_cities.json").read_text())
    if set(summary) != set(fetch.FOOD_COMPARED) or any(
        type(p) is not list
        or len(p) != 4
        or any(type(v) is not int for v in p[:3])
        or not 0 <= p[0] <= p[1]
        or not 0 <= p[2] <= p[1] - p[0]
        or p[1] <= 0
        or not isinstance(p[3], str)
        for p in summary.values()
    ):
        raise ValueError("Incomplete or invalid food authority comparison")
    for place in PLACES.values():
        doc = ET.parse(raw / f"food_{place.name}.xml")
        rows = list(doc.iter("EstablishmentDetail"))
        observed = [
            sum(r.findtext("RatingValue") == "AwaitingInspection" for r in rows),
            len(rows),
            sum(r.findtext("RatingValue") == "Exempt" for r in rows),
            doc.findtext("Header/ExtractDate"),
        ]
        if summary[place.name] != observed:
            raise ValueError(f"{place.name}: food comparison does not match its raw extract")
    before = {name: digest(raw / name) for name in INPUTS}
    baseline = {name: digest(build.DATA / name) for name in BASE_FILES}
    review_hash = digest(facts.ratings.PUBLIC_ADDRESS_REVIEW)
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        stage = Path(temporary) / "snapshot"
        stage.mkdir()
        for name in sorted(names):
            subprocess.run(
                [sys.executable, __file__, "--raw", str(raw), "--output", str(stage), "--borough"],
                env=os.environ | {"PLACE": name},
                check=True,
            )
        if before != {name: digest(raw / name) for name in INPUTS}:
            raise ValueError("The food refresh input changed while building")
        if review_hash != digest(facts.ratings.PUBLIC_ADDRESS_REVIEW):
            raise ValueError("Public food address review changed while building")
        if baseline != {name: digest(build.DATA / name) for name in BASE_FILES}:
            raise ValueError("The published snapshot changed while building")
        output_files = {str(file.relative_to(stage)): digest(file) for file in stage.rglob("*.js")}
        if len(output_files) != 6:
            raise ValueError("Incomplete two-borough food output")
        receipt = {"inputs": before, "baseline": baseline, "public_address_review": review_hash, "outputs": output_files}
        source = raw / "food-source-receipt.json"
        if source.exists():
            published = json.loads(source.read_text())
            for name in INPUTS[:3]:
                if published["geography"][name]["sha256"] != before[name]:
                    raise ValueError("Geometry differs from its source receipt")
            for place in PLACES.values():
                if published["fsa"][place.name]["sha256"] != before[f"food_{place.name}.xml"]:
                    raise ValueError("Food XML differs from its source receipt")
            if set(published["fsa"]) != set(summary) or any(
                [values["waiting"], values["count"], values["exempt"], values["date"]] != summary[name]
                for name, values in published["fsa"].items()
            ):
                raise ValueError("Food comparison differs from its source receipt")
            receipt["sources"] = published
        (stage / "food-refresh-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
        stage.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=build.RAW)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--download", action="store_true", help="download only the required inputs to a new --raw folder")
    parser.add_argument("--borough", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.borough:
        target = args.output.resolve()
        if target == build.DATA.resolve() or build.DATA.resolve() in target.parents:
            raise ValueError("The worker must use a staging directory")
        borough(args.raw, target)
    else:
        if args.download:
            download(args.raw)
        stage_food(args.raw, args.output)


if __name__ == "__main__":
    main()
