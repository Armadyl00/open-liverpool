"""Build a small, separate Local Housing Allowance asset from three public sources.

The rates are the DWP monthly Universal Credit rates, not weekly Housing Benefit
rates multiplied by 52/12. No other generated figures are changed.
"""

import argparse
import csv
import hashlib
import io
import json
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

import shapely
from shapely.geometry import Polygon
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parent.parent
START_YEAR = 2026
PERIOD = f"April {START_YEAR} to March {START_YEAR + 1}"
SOURCES = {
    "rates": "https://assets.publishing.service.gov.uk/media/69d654a2e1430e837a86f64a/england-rates-2026-to-2027.csv",
    "boundaries": "https://assets.publishing.service.gov.uk/media/6aeda2a77114b585be7435a0/brma_boundary_data_for_england.zip",
    "postcodes": "https://api.os.uk/downloads/v1/products/CodePointOpen/downloads?area=GB&format=CSV&redirect=",
}
BOROUGHS = {"": "E08000012", "sefton/": "E08000014"}
NS = {"f": "http://www.safe.com/gml/fme", "g": "http://www.opengis.net/gml"}


def read_data(site, name):
    text = (site / f"{name}.js").read_text(encoding="utf-8")
    return json.loads(text[text.index(",") + 1 : text.rindex(")")])


def site_links(site):
    """Use the current published area and ward links (including ward overrides)."""
    links = {}
    for prefix, district in BOROUGHS.items():
        core, search = (read_data(site, prefix + file) for file in ("core", "search"))
        for entry in search["postcodes"].split():
            postcode, area_idx, *override = entry.split(":")
            area = core["areas"][int(area_idx)]
            ward = core["wards"][int(override[0]) if override else area["w"]]
            if postcode in links:
                raise ValueError(f"Duplicate published postcode: {postcode}")
            links[postcode] = district, area["c"], ward["c"]
    return links


def postcode_positions(blob, links):
    points = {}
    with zipfile.ZipFile(io.BytesIO(blob)) as source:
        for file in ("l", "pr"):
            for row in csv.reader(io.TextIOWrapper(source.open(f"Data/CSV/{file}.csv"), "utf-8")):
                if row[8] not in BOROUGHS.values() or row[1] == "90":
                    continue
                code = row[0].replace(" ", "")
                if code in points:
                    raise ValueError(f"Duplicate source postcode: {code}")
                if code not in links or (row[8], row[9]) != (links[code][0], links[code][2]):
                    raise ValueError(f"Code-Point geography differs from the published postcode index: {code}")
                points[code] = int(row[2]), int(row[3])
    if points.keys() != links.keys():
        raise ValueError("Code-Point does not cover exactly the published postcode index")
    return points


def read_rates(blob):
    # DWP's CSV has a British pound sign encoded in Windows-1252.
    try:
        text = blob.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = blob.decode("cp1252")
    rows = csv.reader(io.StringIO(text))
    years = f"{START_YEAR} to {START_YEAR + 1}"
    header = ["BRMA", f"Monthly UC LHA rates {years} - SAR"] + [f"{bed} Bed {years}" for bed in range(1, 5)]
    if next(rows) != header:
        raise ValueError("Wrong rate period or unexpected DWP CSV headings")
    result = {}
    for row in rows:
        if not row or not any(row):
            continue
        name, *values = row
        if len(values) != 5 or name in result:
            raise ValueError(f"Unexpected or duplicate rates for {name}")
        pence = [Decimal(value.removeprefix("£").replace(",", "")) * 100 for value in values]
        if any(value != int(value) or value <= 0 for value in pence):
            raise ValueError(f"Invalid monthly rates for {name}")
        result[name] = [int(value) for value in pence]
    return result


def read_boundaries(blob):
    # The current GOV.UK archive contains OGC GML in the British National Grid.
    with zipfile.ZipFile(io.BytesIO(blob)) as source:
        xml = ET.fromstring(source.read(f"BRMA_England_{START_YEAR}0401.gml"))
    if xml.find("g:boundedBy/g:Envelope", NS).get("srsName") != "EPSG:27700":
        raise ValueError("BRMA geometry is not in the British National Grid")
    ids, names, polygons = [], {}, []
    for feature in xml.findall("g:featureMember/*", NS):
        brma = int(feature.findtext("f:Local_ID", namespaces=NS))
        name = feature.findtext("f:Name", namespaces=NS)
        if not name or names.get(brma, name) != name:
            raise ValueError(f"Missing or inconsistent name for BRMA {brma}")
        names[brma] = name

        def ring(element):
            pos = element.findtext("g:LinearRing/g:posList", namespaces=NS)
            numbers = [float(value) for value in pos.split()]
            return list(zip(numbers[::2], numbers[1::2], strict=True))

        for patch in feature.findall(".//g:PolygonPatch", NS):
            exterior = ring(patch.find("g:exterior", NS))
            holes = [ring(hole) for hole in patch.findall("g:interior", NS)]
            polygon = Polygon(exterior, holes)
            if polygon.is_empty:
                raise ValueError(f"Empty BRMA polygon for {name}")
            ids.append(brma)
            polygons.append(polygon)
    if not polygons:
        raise ValueError("Missing BRMA polygons")
    return ids, names, polygons


def assign(points, boundary_blob):
    ids, names, polygons = read_boundaries(boundary_blob)
    codes = list(points)
    locations = shapely.points(list(points.values()))
    hits = defaultdict(set)
    for i, j in STRtree(polygons).query(locations, predicate="covered_by").T:
        hits[codes[i]].add(ids[j])
    ambiguous = [code for code in codes if len(hits[code]) != 1]
    if ambiguous:
        raise ValueError(f"{len(ambiguous)} postcodes have no unique BRMA (first: {ambiguous[0]})")
    values = {code: next(iter(hits[code])) for code in codes}
    return values, names


def compact(links, assigned, names, rates):
    if assigned.keys() != links.keys():
        raise ValueError("BRMA assignments must cover exactly the published postcode index")
    areas, wards = defaultdict(set), defaultdict(set)
    by_area = defaultdict(dict)
    for postcode, (_, area, ward) in links.items():
        code = assigned[postcode]
        areas[area].add(code)
        wards[ward].add(code)
        by_area[area][postcode] = code
    used = sorted(set(assigned.values()), key=names.__getitem__)
    rate_table = {str(code): {"name": names[code], "monthlyPence": rates[names[code]]} for code in used}
    if not rate_table:
        raise ValueError("No assigned BRMAs")
    order = lambda values: sorted(values, key=names.__getitem__)
    # Only areas spanning BRMAs need individual postcode overrides. In a
    # one-BRMA area every published postcode has the same checked assignment.
    return {
        "rates": rate_table,
        "areas": {key: order(value) for key, value in sorted(areas.items())},
        "wards": {key: order(value) for key, value in sorted(wards.items())},
        "mixedPostcodes": {
            postcode: code for area in sorted(by_area) if len(areas[area]) > 1 for postcode, code in sorted(by_area[area].items())
        },
    }


def build(site, rate_blob, boundary_blob, postcode_blob):
    links = site_links(site)
    points = postcode_positions(postcode_blob, links)
    assignment, names = assign(points, boundary_blob)
    output = compact(links, assignment, names, read_rates(rate_blob))
    output["period"] = PERIOD
    output["source"] = {
        kind: {"url": SOURCES[kind], "sha256": hashlib.sha256(blob).hexdigest()}
        for kind, blob in zip(SOURCES, (rate_blob, boundary_blob, postcode_blob), strict=True)
    }
    output["source"]["rates"]["period"] = PERIOD
    output["source"]["boundaries"]["effective"] = f"{START_YEAR}-04-01"
    with zipfile.ZipFile(io.BytesIO(postcode_blob)) as source:
        metadata = dict(
            line.split(": ", 1) for line in source.read("Doc/metadata.txt").decode("ascii").splitlines() if ": " in line
        )
    output["source"]["postcodes"]["datasetVersion"] = metadata["DATASET VERSION NUMBER"]
    output["source"]["postcodes"]["copyrightDate"] = metadata["COPYRIGHT DATE"]
    output["source"]["postcodes"]["royalMailUpdateDate"] = metadata["RM UPDATE DATE"]
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rates", type=Path, default=ROOT / "raw/lha-uc.csv")
    parser.add_argument("--boundaries", type=Path, default=ROOT / "raw/lha-brma.zip")
    parser.add_argument("--postcodes", type=Path, default=ROOT / "raw/codepo.zip")
    parser.add_argument("--output", type=Path, default=ROOT / "site/data/lha.js")
    args = parser.parse_args()
    dataset = build(ROOT / "site/data", *(file.read_bytes() for file in (args.rates, args.boundaries, args.postcodes)))
    args.output.write_text(f'OL.data("lha",{json.dumps(dataset, separators=(",", ":"))});\n', encoding="utf-8")


if __name__ == "__main__":
    main()
