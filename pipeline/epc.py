"""Import official aggregate EPC medians and C-or-better percentages (not individual certificates)."""

import argparse
import hashlib
import json
from decimal import Decimal
from pathlib import Path

from fetch import sheet_rows

ROOT = Path(__file__).resolve().parent.parent
BOROUGHS = {"": ("E08000012", "Liverpool"), "sefton/": ("E08000014", "Sefton")}
REGIONS = {code: name for code, name in [*BOROUGHS.values(), ("E92000001", "England")]}
SOURCE = {
    "publicationDate": "2026-10-29",
    "start": "2016-04-01",
    "end": "2026-03-31",
    "period": "April 2016 to March 2026",
    "url": (
        "https://www.gov.uk/government/statistical-data-sets/"
        "live-tables-on-energy-performance-of-new-and-existing-dwellings-in-england-and-wales-annual"
    ),
    "technicalNotes": (
        "https://www.gov.uk/government/publications/"
        "energy-performance-of-new-and-existing-dwellings-in-england-and-wales-annual-technical-notes"
    ),
}
WORKBOOKS = {
    "median": "https://assets.publishing.service.gov.uk/media/6ae0bf43779378370fd80a3f/LT_1_Median_energy_efficiency_rating_2026.ods",
    "cPlus": "https://assets.publishing.service.gov.uk/media/6ae0bf63ee0b648ce360623d/LT_2_Band_C_or_above_energy_efficiency_rating_2026.ods",
}
REGION_HEAD = ["Country, Region and Local authority code", "Country, Region and Local authority name", "All Dwellings"]
AREA_HEAD = [
    "Lower layer super outputs area (LSOA) code",
    "Lower layer super outputs area (LSOA) name",
    "Local authority code",
    "Local authority name",
    "All dwellings",
]


def area_geographies(site):
    areas = {}
    for prefix, (district, name) in BOROUGHS.items():
        text = (site / f"{prefix}core.js").read_text(encoding="utf-8")
        for row in json.loads(text[text.index(",") + 1 : text.rindex(")")])["areas"]:
            code = row["c"]
            if code in areas:
                raise ValueError(f"Duplicate site area {code}")
            areas[code] = (district, name)
    return areas


def integer_figure(value, scale):
    parsed = Decimal(value) * scale
    if not parsed.is_finite() or parsed != parsed.to_integral_value():
        raise ValueError(f"Unexpected EPC figure {value!r}")
    if scale == 1 and parsed < 1:
        raise ValueError(f"Nonpositive median EPC score {value!r}")
    if scale == 100 and not 0 <= parsed <= 10000:
        raise ValueError(f"Invalid EPC percentage {value!r}")
    return int(parsed)


def read_rows(path, title, header):
    rows = iter(sheet_rows(path, title))
    first = next(rows)
    if "financial year ending 2026" not in first[0]:
        raise ValueError(f"Unexpected reference period in {title}")
    for row in rows:
        if row[: len(header)] == header:
            return rows
    raise ValueError(f"Unexpected header in {title}")


def workbook(path, number, expected):
    scale = 1 if number == 1 else 100
    regional, areas = {}, {}
    for row in read_rows(path, f"LT_{number}_1", REGION_HEAD):
        code = row[0]
        if code in REGIONS:
            if code in regional or row[1] != REGIONS[code]:
                raise ValueError(f"Duplicate or mislabelled EPC geography {code}")
            regional[code] = integer_figure(row[2], scale)
    for row in read_rows(path, f"LT_{number}_2", AREA_HEAD):
        code, name, district, district_name, value = row[:5]
        if district in REGIONS:
            if code in areas or expected.get(code) != (district, district_name):
                raise ValueError(f"Unexpected, duplicate or mislabelled EPC LSOA {code}")
            areas[code] = (name, integer_figure(value, scale))
    if regional.keys() != REGIONS.keys() or areas.keys() != expected.keys():
        raise ValueError(f"Missing EPC geographies in {path.name}")
    return regional, areas


def build(site, median, c_plus):
    expected = area_geographies(site)
    med_boroughs, med_areas = workbook(median, 1, expected)
    c_boroughs, c_areas = workbook(c_plus, 2, expected)
    if any(med_areas[code][0] != c_areas[code][0] for code in expected):
        raise ValueError("LSOA names differ between EPC workbooks")
    return {
        "areas": {code: [med_areas[code][1], c_areas[code][1]] for code in sorted(expected)},
        "boroughs": {REGIONS[code]: [med_boroughs[code], c_boroughs[code]] for code in REGIONS},
        "source": {
            **SOURCE,
            "workbooks": {
                key: {"url": WORKBOOKS[key], "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                for key, path in zip(WORKBOOKS, (median, c_plus), strict=True)
            },
            "localSampleCountsPublished": False,
            "coverageEnglandPercent": 52,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--median", type=Path, default=ROOT / "raw/epc-lt1.ods")
    parser.add_argument("--c-plus", type=Path, default=ROOT / "raw/epc-lt2.ods")
    parser.add_argument("--output", type=Path, default=ROOT / "site/data/epc.js")
    args = parser.parse_args()
    result = build(ROOT / "site/data", args.median, args.c_plus)
    args.output.write_text(f'OL.data("epc",{json.dumps(result, separators=(",", ":"))});\n', encoding="utf-8")


if __name__ == "__main__":
    main()
