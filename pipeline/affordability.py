"""Build a separate ONS household income and affordability asset.

Never derive wider-neighbourhood affordability from a borough ratio or an LSOA price.
The 2025 purchase series uses the revised source, and the 2023 income estimates use 2021 MSOAs.
"""

import argparse
import hashlib
import json
from decimal import Decimal
from pathlib import Path

from build import sheet, table

ROOT = Path(__file__).resolve().parent.parent
BOROUGHS = {"": ("E08000012", "Liverpool"), "sefton/": ("E08000014", "Sefton")}
SOURCE = {
    "purchase": {
        "url": "https://www.ons.gov.uk/peoplepopulationandcommunity/housing/datasets/housingpurchaseaffordabilitylocalauthorityareasenglandandwales",
        "publicationDate": "2026-12-16",
        "period": "2024/25",
    },
    "rental": {
        "url": "https://www.ons.gov.uk/peoplepopulationandcommunity/housing/datasets/privaterentalaffordabilityengland",
        "publicationDate": "2026-12-16",
        "period": "2024/25",
    },
    "income": {
        "url": "https://www.ons.gov.uk/employmentandlabourmarket/peopleinwork/earningsandworkinghours/datasets/smallareaincomeestimatesformiddlelayersuperoutputareasenglandandwales",
        "publicationDate": "2025-12-10",
        "period": "2022/23",
    },
}
INCOME_SHEETS = {
    "Total annual income": "Total annual income (£)",
    "Net annual income": "Disposable (net) annual income (£)",
    "Net income before housing costs": "Disposable (net) annual income before housing costs (£)",
    "Net income after housing costs": "Disposable (net) annual income after housing costs (£)",
}


def read_data(site, name):
    text = (site / f"{name}.js").read_text(encoding="utf-8")
    return json.loads(text[text.index(",") + 1 : text.rindex(")")])


def wider_areas(site):
    """Join to the existing exact 2021 MSOA relationship used for life expectancy."""
    found = {}
    for prefix, (district, _) in BOROUGHS.items():
        core, facts = (read_data(site, prefix + name) for name in ("core", "facts"))
        for _, area in zip(core["areas"], facts["areas"], strict=True):
            code, name = area["life"]["m"]
            if found.setdefault(code, (name, district)) != (name, district):
                raise ValueError(f"Inconsistent MSOA identity {code}")
    return found


def rows(path, title, key, columns):
    for row in table(path, title, key, required=columns):
        yield {" ".join(k.split()): v for k, v in row.items()}


def scaled_integer(value, scale):
    number = Decimal(value) * scale
    if not number.is_finite() or number <= 0:
        raise ValueError(f"Invalid source figure {value!r}")
    nearest = number.to_integral_value()
    # Excel serialises some published decimals with binary precision residue.
    if abs(number - nearest) > Decimal("0.000001"):
        raise ValueError(f"Unexpected source precision {value!r}")
    return int(nearest)


def ratios(path, title, code_column, name_column, scale, period):
    targets = {code: name for code, name in BOROUGHS.values()}
    found = {}
    for row in rows(path, title, code_column, (code_column, name_column, period)):
        code = row.get(code_column)
        if code not in targets:
            continue
        if code in found or row[name_column] != targets[code]:
            raise ValueError(f"Unexpected or duplicate local authority {code}")
        found[code] = scaled_integer(row[period], scale)
    if found.keys() != targets.keys():
        raise ValueError(f"Missing boroughs in {title}")
    return found


def income_rows(path, expected):
    results = {code: {"name": name, "district": district, "measures": []} for code, (name, district) in expected.items()}
    districts = {district for _, district in expected.values()}
    for title, amount in INCOME_SHEETS.items():
        if "financial year ending March 2023" not in next(sheet(path, title)).get("A", ""):
            raise ValueError(f"Wrong reference period in {title}")
        seen = set()
        columns = (
            "MSOA code",
            "MSOA name",
            "Local authority code",
            amount,
            "Lower confidence limit (£)",
            "Upper confidence limit (£)",
            "Confidence interval (£)",
        )
        for row in rows(path, title, "MSOA code", columns):
            if row.get("Local authority code") not in districts:
                continue
            code = row["MSOA code"]
            if code in seen or expected.get(code) != (row["MSOA name"], row["Local authority code"]):
                raise ValueError(f"Unexpected or duplicate MSOA {code} in {title}")
            n, l, u, width = (scaled_integer(row[k], 1) for k in columns[3:])
            if not l <= n <= u or u - l != width:
                raise ValueError(f"Inconsistent confidence interval {code} in {title}")
            results[code]["measures"].append([n, l, u])
            seen.add(code)
        if seen != expected.keys():
            raise ValueError(f"Incomplete MSOA coverage in {title}")
    return dict(sorted(results.items()))


def build(site, purchase, rental, income):
    purchases = ratios(purchase, "1", "Local authority code", "Local authority name", 100, SOURCE["purchase"]["period"])
    rents = ratios(rental, "Table 4", "LA code", "LA name", 1000, SOURCE["rental"]["period"])
    return {
        "boroughs": {
            name: {"purchaseHundredths": purchases[code], "rentTenthsPercent": rents[code]} for code, name in BOROUGHS.values()
        },
        "income": income_rows(income, wider_areas(site)),
        "source": {
            key: {**SOURCE[key], "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
            for key, path in zip(SOURCE, (purchase, rental, income), strict=True)
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--purchase", type=Path, default=ROOT / "raw/affordability-purchase.xlsx")
    parser.add_argument("--rental", type=Path, default=ROOT / "raw/affordability-rental.xlsx")
    parser.add_argument("--income", type=Path, default=ROOT / "raw/affordability-income.xlsx")
    parser.add_argument("--output", type=Path, default=ROOT / "site/data/affordability.js")
    args = parser.parse_args()
    result = build(ROOT / "site/data", args.purchase, args.rental, args.income)
    args.output.write_text(f'OL.data("affordability",{json.dumps(result, separators=(",", ":"))});\n', encoding="utf-8")


if __name__ == "__main__":
    main()
