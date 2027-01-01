"""Generate annual standard-sale histories from the exact existing sales input.

A type is not a new sample: the four type counts partition the all-sale count.
The final year uses the same exclusive transaction-date cutoff as the headline.
"""

import argparse
import csv
import hashlib
import json
import statistics
from collections import defaultdict
from pathlib import Path

import periods

KINDS = "DSTF"
ROOT = Path(__file__).resolve().parent.parent


def summary(prices):
    return [round(statistics.median(prices)) if prices else None, len(prices)]


def histories(rows, postcodes, areas, end, last_year):
    """Return the existing pooled medians, and new type histories, without changing their cohort."""
    pooled, typed = defaultdict(list), defaultdict(list)
    for row in rows:
        if row["category"] != "A" or row["type"] not in KINDS or not "2013" <= row["date"] < end:
            continue
        year, price = int(row["date"][:4]), int(row["price"])
        area = postcodes.get((row["postcode"] or "").replace(" ", ""))
        for place in (None, area) if area is not None else (None,):
            pooled[place, year].append(price)
            typed[place, year, row["type"]].append(price)
    span = range(2013, last_year + 1)

    def types(place):
        return {kind: [summary(typed[place, year, kind]) for year in span] for kind in KINDS}

    return (
        [[year, *summary(pooled[None, year])] for year in span],
        [[summary(pooled[area, year]) for year in span] for area in range(areas)],
        types(None),
        [types(area) for area in range(areas)],
    )


def add_types(facts, computed):
    """Do not add histories from a new snapshot to older headline figures."""
    city, areas, city_types, area_types = computed
    if city != facts["years"] or areas != [a["years"] for a in facts["areas"]]:
        raise ValueError(
            "Historical sale medians/counts differ from the committed snapshot; refresh all sale-derived data together"
        )
    return facts | {
        "yearTypes": city_types,
        "areas": [area | {"yearTypes": types} for area, types in zip(facts["areas"], area_types, strict=True)],
    }


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def unpack(path):
    data = path.read_text(encoding="utf-8")
    return json.loads(data[data.index(",") + 1 : data.rindex(")")])


def staged(raw, data, out, original_sha256):
    """Only accept the independently retained, exact sales input from the released build.

    The matching aggregates guard catches obvious drift, but alone cannot prove that the
    underlying distribution is unchanged. Require the original input hash as well as the cache manifest.
    """
    sales = raw / "sales.csv"
    sha = digest(sales)
    receipt = json.loads((raw / "manifest.json").read_text())[sales.name]
    if (
        sha != original_sha256
        or receipt.get("sha256") != sha
        or receipt.get("bytes") != sales.stat().st_size
        or not receipt.get("fetched")
    ):
        raise ValueError("Sales input does not match the original released source receipt")
    patches = {}
    for council, folder in (("Liverpool", Path()), ("Sefton", Path("sefton"))):
        path = data / folder / "facts.js"
        facts = unpack(path)
        search = unpack(data / folder / "search.js")
        pcs = {p.split(":")[0]: int(p.split(":")[1]) for p in search["postcodes"].split()}
        with sales.open(encoding="utf-8", newline="") as f:
            rows = (r for r in csv.DictReader(f) if r["council"] == council)
            computed = histories(rows, pcs, len(facts["areas"]), periods.SALES[1], periods.SALES_YEAR)
        patches[folder / "facts.js"] = add_types(facts, computed)
    if digest(sales) != sha:
        raise ValueError("Sales source changed during build")
    # No output files appear until BOTH boroughs reconcile; the normal release copies both together.
    out.mkdir(parents=True, exist_ok=False)
    for path, facts in patches.items():
        destination = out / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        body = json.dumps(facts, ensure_ascii=False, separators=(",", ":"))
        destination.write_text(f'OL.data("{path.with_suffix("").as_posix()}",{body});\n', encoding="utf-8")
    return {"source": receipt, "outputs": {str(p): digest(out / p) for p in patches}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=ROOT / "raw")
    parser.add_argument("--data", type=Path, default=ROOT / "site/data")
    parser.add_argument("--output", type=Path, required=True, help="new empty staging directory, never live data")
    parser.add_argument(
        "--original-sales-sha256", required=True, help="retained original released build source hash, not a newly downloaded file"
    )
    args = parser.parse_args()
    print(json.dumps(staged(args.raw, args.data, args.output, args.original_sales_sha256), indent=2))


if __name__ == "__main__":
    main()
