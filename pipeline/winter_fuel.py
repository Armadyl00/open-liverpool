"""Reproduce published winter fuel payment counts and exact source hashes; stdlib only."""

import argparse
import hashlib
import json
import xml.etree.ElementTree as E
import zipfile
from pathlib import Path

T = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
NAMES = {"Liverpool": "E08000012", "Sefton": "E08000014"}
SOURCES = {
    "2023-24": {
        "publication": "2024-09-24",
        "url": "https://assets.publishing.service.gov.uk/media/66ec0d166d1800802a31e7a6/winter-fuel-payments-caseload-2023-to-2024.ods",
        "sha256": "104339e751046d943be5cb3f99407d23daacd11a54bcb080d2e1dfaf338c1503",
        "tables": {
            "2_Local_Authority": ["Local Authority", "Total"],
            "5_LA_Amount": ["Local Authority", "AllTotal", "£250", "£300", "£350", "£500", "£600"],
        },
    },
    "2024-25": {
        "publication": "2025-09-16",
        "url": "https://assets.publishing.service.gov.uk/media/68c42545d65a1a2a5172aa7b/winter-fuel-payment-england-and-wales-winter-2024-to-2025.ods",
        "sha256": "edd22f8e76616c4883390faf77d9bb42c5d6aca384ec3ec01d0ea47a6993be8b",
        "tables": {
            "2_Local_Authority": ["Local Authority", "Total"],
            "5_LA_Amount": ["Local Authority", "AllTotal", "£200", "£300"],
            "8_LA_(Ben)_": ["Region", "Total beneficiaries", "% pensioner population aged 66 and over"],
        },
    },
    "2025-26": {
        "publication": "2026-09-15",
        "url": "https://assets.publishing.service.gov.uk/media/6aa293b362ec7fe7bedf5321/Winter_Fuel_Payment_statistics_final.ods",
        "sha256": "d9ac5f8fa1dd9f392546477076375c394ecf7ec668ce0942be467d82180e4b0a",
        "tables": {
            "2_Local_Authority": ["Local Authority", "Total recipients", "£100", "£150", "£200", "£300", "Total beneficiaries"]
        },
    },
}


def cells(row):
    values = []
    for c in row:
        if c.tag not in (T + "table-cell", T + "covered-table-cell"):
            continue
        repeat = int(c.get(T + "number-columns-repeated", 1))
        value = "".join(c.itertext()).strip()
        if len(values) < 100:
            values.extend([value] * min(100 - len(values), repeat))
    return values


def number(text):
    if text in ("[low]", "[x]", "[k]"):
        return None
    if text.endswith("%"):
        return float(text[:-1])
    return int(text.replace(",", ""))


def read(path, source):
    if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
        raise ValueError(f"Unexpected Winter Fuel Payment workbook checksum: {path.name}")
    with zipfile.ZipFile(path) as z:
        root = E.fromstring(z.read("content.xml"))
    result = {}
    for t in root.iter(T + "table"):
        name = t.get(T + "name")
        if name not in source["tables"]:
            continue
        cols = source["tables"][name]
        extracted = {}
        header = False
        for i, row in enumerate(t.findall(T + "table-row"), 1):
            v = cells(row)
            if v[: len(cols)] == cols:
                if header:
                    raise ValueError(f"Duplicate source header: {name}")
                header = True
                header_row = i
                continue
            if header and v and v[0] in NAMES:
                if v[0] in extracted:
                    raise ValueError(f"Duplicate borough row: {name}, {v[0]}")
                extracted[v[0]] = {"rowOneIndexed": i, **{k: number(x) for k, x in zip(cols[1:], v[1 : len(cols)], strict=True)}}
        if not header or set(extracted) != set(NAMES) or name in result:
            raise ValueError(f"Missing or duplicate source table/borough rows: {name}")
        result[name] = {"headerRowOneIndexed": header_row, "rows": extracted}
    if set(result) != set(source["tables"]):
        raise ValueError(f"Missing expected source tables: {path.name}")
    return result


def read_receipt(directory):
    """Rebuild the independently extracted source receipt from the three pinned workbooks."""
    result = {"checked": "2027-01-01", "boroughCodes": NAMES, "sources": SOURCES, "data": {}}
    for winter, source in SOURCES.items():
        result["data"][winter] = read(directory / f"wfp-{winter}.ods", source)
    for winter in ("2023-24", "2024-25"):
        for borough in NAMES:
            d = result["data"][winter]
            if d["2_Local_Authority"]["rows"][borough]["Total"] != d["5_LA_Amount"]["rows"][borough]["AllTotal"]:
                raise ValueError(f"Published total differs between source tables: {borough}, {winter}")
    return result


def build(receipt):
    """Keep direct published counts. Do not force payment bands to match published totals."""
    if receipt["sources"] != SOURCES or receipt["boroughCodes"] != NAMES:
        raise ValueError("Wrong Winter Fuel Payment source or geography")
    rows = receipt["data"]
    winters = list(SOURCES)
    amounts = [100, 150, 200, 300]
    boroughs = {}
    for borough in NAMES:
        old, previous, latest = (rows[w]["2_Local_Authority"]["rows"][borough] for w in winters)
        boroughs[borough] = {
            "code": NAMES[borough],
            "recipients": [old["Total"], previous["Total"], latest["Total recipients"]],
            "beneficiaries": [
                None,
                rows[winters[1]]["8_LA_(Ben)_"]["rows"][borough]["Total beneficiaries"],
                latest["Total beneficiaries"],
            ],
            "latestPaymentCounts": [latest[f"£{amount}"] for amount in amounts],
        }
        if any(
            type(n) is not int or n < 0
            for n in boroughs[borough]["recipients"]
            + boroughs[borough]["latestPaymentCounts"]
            + boroughs[borough]["beneficiaries"][1:]
        ):
            raise ValueError(f"Missing or invalid published count: {borough}")
        if any(b < r for b, r in zip(boroughs[borough]["beneficiaries"][1:], boroughs[borough]["recipients"][1:], strict=True)):
            raise ValueError(f"Beneficiaries cannot be fewer than recipients: {borough}")
    return {
        "winters": winters,
        "latestWinter": winters[-1],
        "amounts": amounts,
        "boroughs": boroughs,
        "sources": [
            {"winter": winter, "publication": source["publication"], "url": source["url"], "sha256": source["sha256"]}
            for winter, source in SOURCES.items()
        ],
        "publicationUrl": "https://www.gov.uk/government/statistics/winter-fuel-payment-statistics-for-winter-2025-to-2026",
        "eligibilityUrl": "https://www.gov.uk/winter-fuel-payment",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=Path("raw"), help="Directory of the three exact source workbooks")
    parser.add_argument("--out", type=Path, default=Path("site/data/winter-fuel.js"))
    args = parser.parse_args()
    result = build(read_receipt(args.raw))
    args.out.write_text(
        'OL.data("winter-fuel",' + json.dumps(result, separators=(",", ":"), ensure_ascii=False) + ");\n", encoding="utf-8"
    )
