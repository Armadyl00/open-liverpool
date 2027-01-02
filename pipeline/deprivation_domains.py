"""Extract the seven official IMD25 domains by 2021 LSOA code from corrected File 7.

Run: python pipeline/deprivation_domains.py /path/to/File_7.csv
Never replace the existing overall IMD rank/decile; verify both against the same source.
"""

import argparse
import csv
import hashlib
import json
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = "https://assets.publishing.service.gov.uk/media/691ded56d140bbbaa59a2a7d/File_7_IoD2025_All_Ranks_Scores_Deciles_Population_Denominators.csv"
SHA256 = "b1b716aa2e476449f987b9de3e08255b4794eabfd270626de5de18b2f5eff3ef"
RANKED = 33755
DOMAINS = (
    "Income",
    "Employment",
    "Education, Skills and Training",
    "Health Deprivation and Disability",
    "Crime",
    "Barriers to Housing and Services",
    "Living Environment",
)
BOROUGHS = (("", "Liverpool", "E08000012", 302), ("sefton/", "Sefton", "E08000014", 191))
RANK = " Rank (where 1 is most deprived)"
DECILE = " Decile (where 1 is most deprived 10% of LSOAs)"
IMD = "Index of Multiple Deprivation (IMD)"


def data(name):
    text = (ROOT / "site/data" / f"{name}.js").read_text(encoding="utf-8")
    return json.loads(text[text.index(",") + 1 : text.rindex(")")])


def exact_row(source, domain):
    rank, decile = int(source[domain + RANK]), int(source[domain + DECILE])
    if not 1 <= rank <= RANKED or not 1 <= decile <= 10:
        raise ValueError(f"Invalid {domain} rank/decile")
    return [rank, decile]


def rate(source, domain):
    # Both source rates have at most three decimal places; store exact tenths of a percentage point.
    value = Decimal(source[domain + " Score (rate)"]) * 1000
    if not 0 <= value <= 1000 or int(value) != value:
        raise ValueError(f"Invalid {domain} deprivation rate")
    return int(value)


def extract(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Source does not match the published corrected File 7 receipt")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    by_code = {r["LSOA code (2021)"]: r for r in rows}
    if len(by_code) != len(rows) or len(rows) != RANKED:
        raise ValueError("Expected a unique row for every national neighbourhood")
    result = {}
    for prefix, borough, lad, count in BOROUGHS:
        areas, facts = data(prefix + "core")["areas"], data(prefix + "facts")
        codes = {a["c"] for a in areas}
        if len(codes) != count or len(areas) != count or facts["ranked"] != RANKED:
            raise ValueError(f"Published coverage does not match {borough}")
        if codes != {code for code, source in by_code.items() if source["Local Authority District code (2024)"] == lad}:
            raise ValueError(f"Official LSOA membership does not match {borough}")
        output = {}
        for area, rank in zip(areas, facts["rank"], strict=True):
            row = by_code[area["c"]]
            overall = exact_row(row, IMD)
            if overall != [rank, area["v"][1]]:
                raise ValueError(f"Overall deprivation mismatch in {area['c']}")
            domains = [exact_row(row, domain) for domain in DOMAINS]
            for i, domain in enumerate(DOMAINS[:2]):
                domains[i].append(rate(row, domain))
            output[area["c"]] = {"overall": overall, "domains": domains}
        result[prefix] = {
            "year": 2025,
            "corrected": "2025-11-17",
            "ranked": RANKED,
            "source": SOURCE,
            "sha256": SHA256,
            "areas": output,
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    for prefix, payload in extract(args.file).items():
        name = prefix + "deprivation-domains"
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        (ROOT / "site/data" / f"{name}.js").write_text(f'OL.data("{name}",{body});\n', encoding="utf-8")


if __name__ == "__main__":
    main()
