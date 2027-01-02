"""Stage a sale-only refresh at the committed reporting cutoff from complete official annual files.

The existing published postcode, street, food and VOA bill data are the baseline.
Never install a partial borough, change a reporting period, or recreate unrelated facts.
"""

import argparse
import csv
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from email.utils import parsedate_to_datetime
from pathlib import Path

import about
import build
import facts
import fetch
import periods
import sales_provenance
import updates
from places import HERE, PLACES

SOURCE = "sales-source-receipt.json"
INPUTS = ("sales.csv", SOURCE)
FIELDS = ("price", "date", "postcode", "type", "category", "new", "number", "flat", "street", "council")
OUTPUTS = ("core", "facts", "onstreet", "about", "streetshared")
BASE_FILES = tuple(
    p.path + f"{name}.js" for p in PLACES.values() for name in ("core", "facts", "onstreet", "about", "search", "food")
)
SHARED_FILES = tuple(p.path + "streetshared.js" for p in PLACES.values())
CITY_FIELDS = {"btl", "btlYears", "twice", "newBuild", "newTypes", "tax"}
AREA_FIELDS = {"btl", "sales", "btlSales", "newBuild", "newTypes", "years", "tax"}
WARD_FIELDS = {"btl", "sales", "btlSales", "newBuild", "newTypes", "twice"}
HISTORY_FIELD = "yearTypes"
PUBLICATION_FIELD = "salesPublication"
CPI_PUBLICATION_FIELD = "repeatCpiPublication"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def validate(raw):
    """Verify full-source receipt coverage, the exact CSV fingerprint and borough-month totals."""
    receipt = json.loads((raw / SOURCE).read_text())
    sales = raw / "sales.csv"
    csv_receipt = receipt.get("sales.csv", {})
    if (
        csv_receipt.get("sha256") != digest(sales)
        or csv_receipt.get("bytes") != sales.stat().st_size
        or tuple(csv_receipt.get("columns", ())) != FIELDS
    ):
        raise ValueError("Sales CSV differs from its official source receipt")
    vintage = datetime.date.fromisoformat(receipt["publication_date"]).isoformat()
    if not receipt.get("fetched"):
        raise ValueError("Missing official source retrieval date")
    annual = receipt["annual"]
    years = {str(year) for year in fetch.PRICE_YEARS}
    if set(annual) != years:
        raise ValueError("Expected every official annual extract used by the current reporting cutoff")
    councils = {p.name for p in PLACES.values()}
    for year, source in annual.items():
        if (
            source.get("url") != fetch.PRICES.format(year)
            or not fetch.strong_etag({"ETag": source.get("etag") or ""})
            or not source.get("last_modified")
            or parsedate_to_datetime(source["last_modified"]).date().isoformat() != vintage
            or not re.fullmatch(r"[0-9a-f]{64}", source.get("sha256", ""))
            or type(source.get("bytes")) is not int
            or source["bytes"] <= 0
            or type(source.get("national_rows")) is not int
            or set(source.get("rows_by_borough", {})) != councils
            or any(type(v) is not int or v <= 0 for v in source["rows_by_borough"].values())
            or source["national_rows"] < sum(source["rows_by_borough"].values())
            or set(source.get("months_by_borough", {})) != councils
        ):
            raise ValueError(f"Invalid official annual receipt for {year}")
    counts, months = Counter(), Counter()
    with sales.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError("Unexpected sales CSV fields")
        for row in reader:
            date = datetime.date.fromisoformat(row["date"])
            year = str(date.year)
            if (
                None in row
                or year not in years
                or row["council"] not in councils
                or row["type"] not in {"D", "S", "T", "F", "O"}
                or row["category"] not in {"A", "B"}
                or row["new"] not in {"Y", "N"}
                or int(row["price"]) <= 0
            ):
                raise ValueError("Unexpected or invalid official sale row")
            counts[year, row["council"]] += 1
            months[year, row["council"], date.isoformat()[:7]] += 1
    expected_counts = Counter({(y, c): n for y, source in annual.items() for c, n in source["rows_by_borough"].items()})
    expected_months = Counter(
        {
            (y, c, m): n
            for y, source in annual.items()
            for c, values in source["months_by_borough"].items()
            for m, n in values.items()
        }
    )
    if counts != expected_counts or months != expected_months or sum(counts.values()) != csv_receipt.get("rows"):
        raise ValueError("Local CSV counts differ from annual source receipts")
    errors = updates.missing_months(raw, "sales.csv", updates.sales_months(periods.NOW["sales"]))
    if errors:
        raise ValueError("; ".join(errors))
    return receipt


repeat_lengths = sales_provenance.repeat_lengths


def validate_cpi(raw, *, required):
    """A sale-only refresh must not drop an already published real-price series."""
    path = raw / "cpi.json"
    if not path.is_file():
        if required:
            raise ValueError("Published real repeat-sale figures require the original or refreshed official CPI cache")
        return None
    manifest = json.loads((raw / "manifest.json").read_text())
    fetch.verify_cache(path, manifest)
    entry = manifest[path.name]
    if entry.get("url") != fetch.CPI:
        raise ValueError("CPI cache source differs from official ONS D7BT")
    payload = json.loads(path.read_text(encoding="utf-8"))
    periods.parse_cpi(payload, required_months=periods.repeat_cpi_months(periods.NOW["sales"]))
    publication = datetime.datetime.fromisoformat(payload["description"]["releaseDate"].replace("Z", "+00:00")).date().isoformat()
    return entry | {"publication_date": publication}


def merge_facts(old, new, *, type_history):
    """Accept only sale-derived fields, preserving everything else and positional alignment."""
    expected = {
        "city": CITY_FIELDS,
        "areas": AREA_FIELDS | ({HISTORY_FIELD} if type_history else set()),
        "wards": WARD_FIELDS,
    }
    top = {"city", "areas", "wards", "years", PUBLICATION_FIELD} | ({HISTORY_FIELD} if type_history else set())
    if CPI_PUBLICATION_FIELD in new:
        top.add(CPI_PUBLICATION_FIELD)
    if set(new) != top or set(new["city"]) != expected["city"]:
        raise ValueError("Unexpected city or top-level sales field")
    if 4 in repeat_lengths(old) and (
        3 in repeat_lengths(new) or CPI_PUBLICATION_FIELD in old and CPI_PUBLICATION_FIELD not in new
    ):
        raise ValueError("Published real repeat-sale figures must be refreshed with the sales snapshot")
    if not type_history and (HISTORY_FIELD in old or any(HISTORY_FIELD in a for a in old["areas"])):
        raise ValueError("Existing type histories must be refreshed with the sales snapshot")
    for level in ("areas", "wards"):
        for before, after in zip(old[level], new[level], strict=True):
            if set(after) != expected[level] or not (expected[level] - {HISTORY_FIELD}) <= set(before):
                raise ValueError(f"Unexpected {level} sales field")
            before.update(after)
    if not CITY_FIELDS <= set(old["city"]) or "years" not in old:
        raise ValueError("Missing published baseline sales fields")
    old["city"].update(new["city"])
    old["years"] = new["years"]
    old[PUBLICATION_FIELD] = new[PUBLICATION_FIELD]
    if CPI_PUBLICATION_FIELD in new:
        old[CPI_PUBLICATION_FIELD] = new[CPI_PUBLICATION_FIELD]
    if type_history:
        old[HISTORY_FIELD] = new[HISTORY_FIELD]
    return old


def update_core(core, city, sales):
    """Apply the same standard D/S/T/F cohort and geographic assignment as build.main."""
    core["citySold"] = build.typical(sales)
    area_sales, ward_sales = {}, {}
    for sale in sales:
        area_sales.setdefault(sale[0], []).append(sale)
        ward_sales.setdefault(sale[4], []).append(sale)
    for i, area in enumerate(core["areas"]):
        area["sold"] = build.typical(area_sales.get(i, []))
    for ward in core["wards"]:
        ward["sold"] = build.typical(ward_sales.get(ward["c"], []))
    city.areas, city.wards, city.price = core["areas"], core["wards"], core["citySold"][0]


def tax_share(bill, price):
    return 100 * bill / price if price and bill is not None else None


def check_sale_counts(core, new):
    """Current property cohorts, new and existing counts must agree throughout the snapshot."""
    groups = [(core["citySold"], new["city"])]
    for level in ("areas", "wards"):
        groups += [(row["sold"], more) for row, more in zip(core[level], new[level], strict=True)]
    for sold, more in groups:
        made, total = more["newBuild"]
        types = more["newTypes"]
        if (
            total != sold[1]
            or sum(types[k][1] for k in types) != made
            or sum(types[k][1] + types[k][3] for k in types) != total
            or any(types[k][1] + types[k][3] != sold[4][k][1] for k in types)
        ):
            raise ValueError("Sale counts disagree across the generated cohorts")


def borough(raw, stage, *, type_history, publication):
    build.RAW = facts.RAW = raw
    city = facts.City(sales_only=True)
    core, old, street = (facts.built(name) for name in ("core", "facts", "onstreet"))
    cpi_receipt = validate_cpi(raw, required=4 in repeat_lengths(old))
    city.directory = facts.built("food")
    if about.generate(core, old) != facts.built("about"):
        raise ValueError("The existing summary is not reproducible from the published baseline")
    pcs = {code: (area, city.wards[ward]["c"]) for code, (area, ward) in city.postcodes.items()}
    update_core(core, city, build.sold(pcs))
    for step in (facts.buy_to_let, facts.sold_twice, facts.new_builds, facts.sales_years, facts.on_street):
        step(city)
    city.out["city"]["tax"] = tax_share(old["city"]["bill"], city.price)
    for a, before, after in zip(city.areas, old["areas"], city.out["areas"], strict=True):
        after["tax"] = tax_share(before["bill"], a["sold"][0])
    check_sale_counts(core, city.out)
    city.out[PUBLICATION_FIELD] = publication
    if cpi_receipt:
        city.out[CPI_PUBLICATION_FIELD] = cpi_receipt["publication_date"]
    if not type_history:
        city.out.pop(HISTORY_FIELD)
        for area in city.out["areas"]:
            area.pop(HISTORY_FIELD)
    values = merge_facts(old, city.out, type_history=type_history)
    for before, after in zip(street, city.on_street, strict=True):
        if len(before) != 6 or len(after) != 6 or before[2] != after[2]:
            raise ValueError("Street food counts differ from the published baseline")
    for name, value in (
        ("core", core),
        ("facts", values),
        ("onstreet", city.on_street),
        ("about", about.generate(core, values)),
        ("streetshared", facts.street_shared_asset(city, publication)),
    ):
        build.write(HERE.path + name, value, folder=stage)


def stage_sales(raw, output, *, type_history=False):
    raw, output = raw.resolve(), output.resolve()
    if output.exists() or output == build.DATA.resolve() or build.DATA.resolve() in output.parents:
        raise ValueError("Choose a new staging directory outside the live data tree")
    if not output.parent.is_dir():
        raise ValueError("The staging directory's parent must exist")
    required = any(
        4 in repeat_lengths(json.loads((build.DATA / p.path / "facts.js").read_text().split(",", 1)[1].rsplit(")", 1)[0]))
        for p in PLACES.values()
    )
    cpi_receipt = validate_cpi(raw, required=required)
    inputs = (*INPUTS, "cpi.json", "manifest.json") if cpi_receipt else INPUTS
    before = {name: digest(raw / name) for name in inputs}
    shared = tuple(name for name in SHARED_FILES if (build.DATA / name).exists())
    if shared and shared != SHARED_FILES:
        raise ValueError("Incomplete two-borough shared street baseline")
    baseline_files = (*BASE_FILES, *shared)
    baseline = {name: digest(build.DATA / name) for name in baseline_files}
    periods_sha = digest(periods.FILE)
    receipt = validate(raw)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "snapshot"
        stage.mkdir()
        for name in sorted(PLACES):
            command = [sys.executable, __file__, "--raw", str(raw), "--output", str(stage), "--borough"]
            if type_history:
                command.append("--type-history")
            subprocess.run(command, env=os.environ | {"PLACE": name}, check=True)
        if before != {name: digest(raw / name) for name in inputs}:
            raise ValueError("Sales input changed while building")
        if baseline != {name: digest(build.DATA / name) for name in baseline_files} or periods_sha != digest(periods.FILE):
            raise ValueError("Published baseline or periods changed while building")
        outputs = {str(f.relative_to(stage)): digest(f) for f in stage.rglob("*.js")}
        if set(outputs) != {p.path + name + ".js" for p in PLACES.values() for name in OUTPUTS}:
            raise ValueError("Incomplete two-borough sales output")
        (stage / "sales-refresh-receipt.json").write_text(
            json.dumps(
                {
                    "sources": receipt,
                    **({"cpi_source": cpi_receipt} if cpi_receipt else {}),
                    "inputs": before,
                    "baseline": baseline,
                    "periods_sha256": periods_sha,
                    "through": periods.NOW["sales"],
                    "type_history": type_history,
                    "outputs": outputs,
                },
                indent=2,
            )
            + "\n"
        )
        stage.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--type-history", action="store_true", help="include new verified annual property-type histories")
    parser.add_argument("--borough", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.borough:
        target = args.output.resolve()
        if target == build.DATA.resolve() or build.DATA.resolve() in target.parents:
            raise ValueError("The worker must use a staging directory")
        publication = datetime.date.fromisoformat(json.loads((args.raw / SOURCE).read_text())["publication_date"]).isoformat()
        borough(args.raw, target, type_history=args.type_history, publication=publication)
    else:
        stage_sales(args.raw, args.output, type_history=args.type_history)


if __name__ == "__main__":
    main()
