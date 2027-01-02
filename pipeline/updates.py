"""Say which sources have newer figures than the site, take in the ones that move during the year, and show what changed.

python pipeline/updates.py                  which sources have something newer. Changes nothing
python pipeline/updates.py --apply          take in the newest of the figures that move during the year
python pipeline/updates.py --compare main   the boroughs' figures now against another commit. Changes nothing

Census and boundary files are fixed, and map files change daily, so neither is checked.
"""

import argparse
import csv
import datetime
import hashlib
import io
import json
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

import build
import fetch
import periods
import releases
import school_register
import shapely
import source_revisions
from periods import add
from places import PLACES

ROOT = Path(__file__).resolve().parent.parent
GOV_UK = "https://www.gov.uk/api/content/government/statistics/"
GOV_UK_SETS = "https://www.gov.uk/api/content/government/statistical-data-sets/"
NHS = "https://digital.nhs.uk/data-and-information/publications/statistical/"
RAIL = "https://dataportal.orr.gov.uk/statistics/usage/estimates-of-station-usage"
COVERAGE = "https://www.ofcom.org.uk/phones-and-broadband/coverage-and-speeds/infrastructure-research"
SPILLS = "https://www.data.gov.uk/api/action/package_show?id=19f6064d-7356-466f-844e-d20ea10ae9fd"
LATEST_SALES = fetch.PRICES.format("monthly-update-new-version")
CPI = fetch.CPI

read = lambda name: (ROOT / name).read_text(encoding="utf-8")
date = lambda text: datetime.datetime.strptime(text, "%d %B %Y").date()
month_name = periods.words


def quarter_end(month):
    """The last month of the latest quarter that has finished by the end of this month."""
    return add(month, -(int(month[5:7]) % 3))


def police(dates, stops=False):
    return max(x["date"] for x in dates if not stops or "merseyside" in x["stop-and-search"])


def stated(pattern):
    """A date the site gives for a source, so the check and the page can't disagree."""
    found = set(re.findall(pattern, read("site/js/measures.js")))
    assert len(found) == 1, f"expected one date for {pattern}"
    return found.pop()


def latest_sales():
    text = fetch.get(LATEST_SALES).text
    # A few sales carry a wrong or very recent date, so a month counts once it has a good number of them.
    months = re.findall(r'^"[^"]*","\d+","(\d{4}-\d\d)', text, re.M)
    newest = max(m for m in set(months) if months.count(m) >= 5000)
    return quarter_end(add(newest, -1))


def latest_police(stops=False):
    return police(fetch.get("https://data.police.uk/api/crimes-street-dates").json(), stops)


def prices():
    return month_name(periods.NOW["sales"]), month_name(latest_sales())


def crimes():
    return month_name(periods.NOW["crimes"]), month_name(latest_police())


def searches():
    return month_name(periods.NOW["stops"]), month_name(latest_police(stops=True))


def latest_claims():
    asked = dict(date="latest", geography=fetch.CLAIM_WARDS[0], gender=0, age=0, measure=1, measures=20100)
    return next(csv.DictReader(fetch.get(fetch.CLAIMANTS, params=asked).text.splitlines()))["DATE"]


def claims():
    return month_name(periods.NOW["claims"]), month_name(latest_claims())


def food():
    found = fetch.get(fetch.FOOD, headers={"x-api-version": "2", "accept": "application/json"}).json()["authorities"]
    newest = {a["Name"]: a["LastPublishedDate"][:10] for a in found}
    used = [load(p.path + "facts")["city"]["foodDate"] for p in PLACES.values()]
    return " and ".join(used), " and ".join(newest[p.name] for p in PLACES.values())


def betting():
    used = datetime.date.fromisoformat(periods.NOW["betting"])
    # The register changes daily, so a new copy is only worth taking every three months.
    due = datetime.date.today() - used > datetime.timedelta(90)
    return f"{used}", f"{datetime.date.today()}" if due else f"{used}"


def archive_revision(name, url, period):
    response = fetch.get(url)
    if response.status_code != 200 or not zipfile.is_zipfile(io.BytesIO(response.content)):
        raise ValueError("Expected a complete archive response")
    if hashlib.sha256(response.content).hexdigest() != releases.SHA256[name]:
        return period, f"{period} (archive changed)"
    return period, period


def nhs(name):
    patients = name == "patients"
    url = fetch.PATIENTS if patients else fetch.GPS
    used = releases.NHS[name]
    base = NHS + ("patients-registered-at-a-gp-practice/" if patients else "general-and-personal-medical-services/")

    def page(day):
        return base + day.strftime("%B-%Y" if patients else "%d-%B-%Y").lower()

    if url not in fetch.get(page(used)).text:
        return str(used), f"{used} (publication link changed)"
    result = archive_revision(name, url, str(used))
    if result[0] != result[1]:
        return result
    newest = used
    for offset in range(1, 13):
        month = add(used.strftime("%Y-%m"), offset if patients else offset + 1)
        day = datetime.date.fromisoformat(month + "-01")
        if not patients:
            day -= datetime.timedelta(days=1)
        response = fetch.requests.get(page(day), timeout=60, headers=fetch.HEADERS)
        if response.status_code == 404:
            break
        response.raise_for_status()
        if ("gp-reg-pat-prac-all" if patients else "GPWPracticeCSV") not in response.text:
            break
        newest = day
    return str(used), str(newest)


def stock(name):
    year = releases.STOCK.year
    title = "council-tax-stock-of-properties-"
    before, after = yearly(title + str(year), title + str(year + 1), name)()
    if before != after:
        return before, after
    return archive_revision(name, fetch.SOURCES[name][0], str(releases.STOCK))


def checked_register(path):
    with path.open(encoding="utf-8") as source:
        records = list(csv.DictReader(source))
    latest = school_register.signature(records)
    published = [load(p.path + "facts")["city"] for p in PLACES.values()]
    if len({(c["schoolRegister"], c["schoolDate"]) for c in published}) != 1:
        raise ValueError("Boroughs were built from different school registers")
    used = published[0]
    if records[0]["register_date"] < used["schoolDate"]:
        raise ValueError("GIAS returned an older school register")
    return records, used, latest


def schools():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "schools.csv"
        fetch.schools(path)
        records, used, latest = checked_register(path)
    newest = max(datetime.datetime.strptime(r["CensusDate"], "%d-%m-%Y") for r in records if r["CensusDate"])
    return (stated(r"Department for Education, (\w+ \d{4})"), used["schoolRegister"]), (f"{newest:%B %Y}", latest)


def inspections():
    return load("facts")["city"]["ofstedDate"], fetch.latest_inspections()[0]


def residents():
    """The year of the newest ONS population estimates."""
    newest = fetch.get(fetch.POPULATION, params=dict(date="latest", geography="E08000012", gender=0, c_age=200, measures=20100))
    found = next(build.csv.DictReader(newest.text.splitlines()))["DATE_NAME"]
    return f"mid-{load('facts')['city']['residentsYear']}", f"mid-{found}"


def broadband():
    """Ofcom's yearly report has figures for July, and its spring update has them for January."""
    page = fetch.get(COVERAGE).text
    found = [f"{y}-07" for y in re.findall(r"/connected-nations-(20\d\d)\b", page)]
    found += [f"{y}-01" for y in re.findall(r"/connected-nations-update-spring-(20\d\d)\b", page)]
    return stated(r"Ofcom, (\w+ \d{4})"), month_name(max(found))


def flood_summary(postcodes):
    """Hash the risk bands alongside the postcode. A missing record is different from three zero counts."""
    totals = [sum(value[i] for value in postcodes.values() if value is not None) for i in range(3)]
    listed = sum(value is not None for value in postcodes.values())
    digest = hashlib.sha256(json.dumps(postcodes, sort_keys=True).encode()).hexdigest()
    return totals, listed, digest


def flood():
    """Compare the published postcode records with the undated Environment Agency extract."""
    latest = {}
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "flood.csv"
        fetch.flood(path)
        with path.open(encoding="utf-8") as source:
            for row in csv.DictReader(source):
                code = "".join(row["Postcode"].split()).upper()
                if not code or code in latest:
                    raise ValueError(f"Missing or duplicate flood postcode: {code}")
                counts = [int(row[k]) for k in ("HIGH_CNT", "MED_CNT", "LOW_CNT")]
                if min(counts) < 0:
                    raise ValueError(f"Negative flood count for {code}")
                latest[code] = counts
    old, new = {}, {}
    for p in PLACES.values():
        codes = [item.split(":")[0].upper() for item in load(p.path + "search")["postcodes"].split()]
        if len(set(codes)) != len(codes):
            raise ValueError(f"Duplicate search postcode in {p.name}")
        risks = load(p.path + "floodrisk")
        current = {code: [0, 0, 0] if risk == 0 else risk for code, risk in zip(codes, risks, strict=True)}
        old[p.name] = flood_summary(current)
        if old[p.name][0] != load(p.path + "facts")["city"]["risk"]:
            raise ValueError(f"{p.name} flood totals disagree with published postcode counts")
        new[p.name] = flood_summary({code: latest.get(code) for code in codes})
        if not new[p.name][1]:
            raise ValueError(f"No flood records for {p.name}")
    return old, new


def shops():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "shops.csv"
        fetch.shops(path)
        newest = next(csv.DictReader(path.open(encoding="utf-8")))["as_at"]
    return load("facts")["city"]["marketDate"], month_name(newest)


def roads():
    page = fetch.get("https://www.gov.uk/api/content/government/statistical-data-sets/road-safety-open-data").text
    newest = re.search(r"most recently published full year of data \((20\d\d)\)", page)
    return f"{fetch.ROAD_YEARS[-1]}", newest[1]


def banks():
    newest = max(r["DATE_NAME"] for r in fetch.workplaces(geography="E92000001", time="latest"))
    return f"March {load('facts')['city']['banks'][-1][0]}", f"March {newest}"


def post_offices():
    newest = re.search(r"/(20\d\d)-(\w+)-network-numbers", fetch.get(fetch.POST_OFFICES).text)
    month = datetime.datetime.strptime(f"{newest[2][:3]} {newest[1]}", "%b %Y")
    return load("facts")["city"]["postDate"], f"{month:%B %Y}"


def pharmacies():
    return load("facts")["city"]["pharmacyDate"], month_name(fetch.quarter_end(fetch.newest_file(*fetch.OPEN_PHARMACIES)[0]))


def spills():
    years = re.findall(r"EDM_(20\d\d)_Storm_Overflow_Annual_Return", fetch.get(SPILLS).text)
    return re.search(r"EDM_(20\d\d)", str(fetch.SOURCES["overflows.zip"]))[1], max(years)


def trains():
    years = re.findall(r"April 20\d\d to March (20\d\d)", fetch.get(RAIL).text)
    published = {load(p.path + "facts")["city"]["stationYears"][-1][0] for p in PLACES.values()}
    if len(published) != 1:
        raise ValueError("Published station years differ between boroughs")
    start, end = published.pop().split("/")
    if end != str(int(start) + 1)[-2:]:
        raise ValueError("Invalid station year")
    return f"March {int(start) + 1}", "March " + max(years)


def fires():
    page = fetch.get(GOV_UK + "fire-statistics-incident-level-datasets").json()
    return "the file we use", "the file we use" if fetch.FIRES in json.dumps(page) else "a newer file"


def yearly(page, next_page, file):
    """A gov.uk release with a page for each year. Files can also be corrected during the year."""

    def look():
        r = fetch.requests.get(GOV_UK + next_page, timeout=60, headers=fetch.HEADERS)
        if r.ok:
            return page, next_page
        if r.status_code != 404:
            r.raise_for_status()
        same = fetch.SOURCES[file][0] in fetch.get(GOV_UK + page).text
        return page, page if same else f"{page} (corrected)"

    return look


def energy(page, file, where=GOV_UK):
    """A gov.uk page that keeps its address and swaps its files."""

    def look():
        found = fetch.SOURCES[file][0] in json.dumps(fetch.get(where + page).json())
        return "the file we use", "the file we use" if found else "a newer file"

    return look


def bills():
    used = stated(r"Full (20\d\d)/\d\d bills")
    today = datetime.date.today()
    return f"{used}/{int(used[2:]) + 1}", (lambda y: f"{y}/{y % 100 + 1}")(today.year - (today.month < 4))


CHECKS = {
    "Sold prices": prices,
    "Crimes": crimes,
    "Stop and search": searches,
    "Residents": residents,
    "Benefit claimants": claims,
    "Food hygiene": food,
    "Betting shops": betting,
    "GP registered patients": lambda: nhs("patients"),
    "GP workforce": lambda: nhs("workforce"),
    "Schools": schools,
    "Ofsted": inspections,
    "Broadband": broadband,
    "Flood risk": flood,
    "Supermarkets": shops,
    "Road injuries": roads,
    "Bank branches": banks,
    "Post Offices": post_offices,
    "Pharmacies": pharmacies,
    "Storm overflows": spills,
    "Train stations": trains,
    "Outdoor fires": fires,
    "Fuel poverty": yearly(
        "sub-regional-fuel-poverty-data-2026-2024-data", "sub-regional-fuel-poverty-data-2027-2025-data", "fuel.xlsx"
    ),
    "Electricity use": energy("lower-and-middle-super-output-areas-electricity-consumption", "electricity_areas.xlsx"),
    "Electricity use (councils)": energy(
        "regional-and-local-authority-electricity-consumption-statistics", "electricity_councils.xlsx"
    ),
    "Gas use": energy("lower-and-middle-super-output-areas-gas-consumption", "gas_areas.xlsx"),
    "Gas use (councils)": energy("regional-and-local-authority-gas-consumption-statistics", "gas_councils.xlsx"),
    "Electricity bills": energy("annual-domestic-energy-price-statistics", "electricity_bills.xlsx", GOV_UK_SETS),
    "Gas bills": energy("annual-domestic-energy-price-statistics", "gas_bills.xlsx", GOV_UK_SETS),
    "Council tax bands": lambda: stock("bands.zip"),
    "Housing age": lambda: stock("built.zip"),
    "Council tax bills": bills,
}


def check():
    """One line for each source. A source that can't be reached is reported, never taken as up to date."""
    failed = 0
    for name, look in CHECKS.items():
        try:
            used, newest = look()
            print(f"{'UP TO DATE' if used == newest else 'NEWER'}  {name}: {used}" + ("" if used == newest else f" -> {newest}"))
        except Exception as e:
            failed += 1
            print(f"NOT CHECKED  {name}: {type(e).__name__}: {str(e)[:150]}")
    return failed


def inflation(sales):
    """The average Consumer Prices Index in each repeat sale period, up to the last month of sales."""
    series = fetch.get(CPI).json()
    year = int(sales[:4])
    windows = (("2005-01", "2007-12"), (f"{year - 12}-01", f"{year - 10}-12"), (f"{year - 2}-01", sales))

    def span_months(first, last):
        months = []
        month = first
        while month <= last:
            months.append(month)
            month = add(month, 1)
        return months

    required = [m for first, last in windows for m in span_months(first, last)]
    index = periods.parse_cpi(series, required_months=required)
    return [statistics.mean(index[m] for m in span_months(first, last)) for first, last in windows]


def thin(count, months):
    """Report unusually low volume separately from evidence of a missing borough."""
    usual = statistics.median(count[m] for m in months)
    return [m for m in months if 0 < count[m] * 2 < usual]


def sales_months(last):
    """All annual Land Registry extracts used for current sales and historical comparisons."""
    years = sorted({*fetch.PRICE_YEARS, *range(periods.SALES_YEAR, int(last[:4]) + 1)})
    return [m for y in years for m in periods.year_to(f"{y}-12") if m <= last]


def borough_records(raw, name):
    """Sales use district, crime uses LSOA, and stops use the point inside a 2026 ward."""
    councils = {p.name: p.code for p in PLACES.values()}
    if name == "crime.csv":
        areas = {}
        for feature in json.loads((raw / "lsoa_wgs84.json").read_text())["features"]:
            p = feature["properties"]
            code = p["LSOA21CD"]
            if not code or code in areas:
                raise ValueError(f"Invalid LSOA identifier {code}")
            areas[code] = councils[p["LSOA21NM"].rsplit(" ", 1)[0]]
    elif name == "stops.csv":
        features = json.loads((raw / "wards.json").read_text())["features"]
        wards = [f["properties"]["LAD26CD"] for f in features]
        tree = shapely.STRtree([build.shape(f["geometry"]).buffer(0) for f in features])
    elif name != "sales.csv":
        raise ValueError(f"Unknown monthly source {name}")

    with (raw / name).open(encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if name == "stops.csv":
            located = [r for r in reader if r["longitude"] and r["latitude"]]
            if located:
                points = shapely.points([(float(r["longitude"]), float(r["latitude"])) for r in located])
                indices, matches = tree.query(points, predicate="within")
                if len(set(indices)) != len(indices):
                    raise ValueError("Stop and search matched overlapping wards")
                for i, w in zip(indices, matches, strict=True):
                    yield located[i]["month"], wards[w]
            return
        for row in reader:
            if name == "sales.csv":
                if row["council"] not in councils:
                    raise ValueError(f"Invalid sales council {row['council']!r}")
                yield row["date"][:7], councils[row["council"]]
            elif row["lsoa"] in areas:
                # Force-wide files also contain unlocated crimes and neighbouring boroughs.
                yield row["month"], areas[row["lsoa"]]


# Key any verified zero to its source, borough and month, with a publication reference.
CONFIRMED_ZERO = {}


def missing_months(raw, name, months, confirmed_zero=None):
    """Reject missing or unusually incomplete borough-months before installation."""
    counts = Counter(borough_records(raw, name))
    evidence = CONFIRMED_ZERO if confirmed_zero is None else confirmed_zero
    errors = []
    for place in PLACES.values():
        local = {m: counts[m, place.code] for m in months}
        for month, n in local.items():
            if not n and not evidence.get((name, place.code, month)):
                errors.append(f"{name}: no records for {place.name} ({place.code}) in {month}")
        # Historical sales can vary sharply over decades. Compare the latest year only.
        recent = months[-12:] if name == "sales.csv" else months
        usual = statistics.median(local[m] for m in recent)
        for month in thin(local, recent):
            errors.append(
                f"{name}: only {local[month]:,} records for {place.name} ({place.code}) in {month}, against a usual {usual:,.0f}"
            )
    return errors


def check_whole(now, root):
    windows = {
        "sales.csv": sales_months(now["sales"]),
        "crime.csv": periods.police_months(now["crimes"]),
        "stops.csv": periods.year_to(now["stops"]),
    }
    found = [error for name, months in windows.items() for error in missing_months(root / "raw", name, months)]
    if found:
        raise ValueError("; ".join(found))
    checked_register(root / "raw/schools.csv")


def publish(stage):
    """Install validated outputs on the same filesystem. Keep backups until every rename succeeds."""
    backup = Path(tempfile.mkdtemp(dir=ROOT, prefix="previous-"))
    moved = []
    try:
        for name in ("raw", "site/data", "site/js/dates.js", "pipeline/periods.json"):
            current, saved = ROOT / name, backup / name
            saved.parent.mkdir(parents=True, exist_ok=True)
            current.replace(saved)
            moved.append(name)
            (stage / name).replace(current)
    except BaseException:
        for name in reversed(moved):
            current = ROOT / name
            if current.exists():
                current.replace(stage / name)
            (backup / name).replace(current)
        # Never discard the recovery copy if rollback itself fails.
        shutil.rmtree(backup)
        raise
    shutil.rmtree(backup)


def apply():
    """Move the dates on, download and rebuild. If anything fails, everything goes back to how it was."""
    if subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, check=True, capture_output=True).stdout:
        raise SystemExit("Commit or undo your changes first, so a failed update can be put back.")
    # Never step back: a source that has withdrawn a month is something to look into.
    newest = {"sales": latest_sales(), "crimes": latest_police(), "stops": latest_police(stops=True), "claims": latest_claims()}
    behind = [k for k, v in newest.items() if v < periods.NOW[k]]
    if behind:
        raise SystemExit(f"Older than the figures already used: {', '.join(behind)}. Nothing was changed.")
    now = periods.NOW | newest | {"betting": str(datetime.date.today()), "prices": inflation(newest["sales"])}
    files = {
        "sales": "sales.csv",
        "crimes": "crime.csv",
        "stops": "stops.csv",
        "claims": "claimants.csv",
        "betting": "gambling.csv",
    }
    # School sites and capacity can change independently of the annual pupil census.
    stale = ["schools.csv", "cpi.json", *(file for k, file in files.items() if now[k] != periods.NOW[k])]
    # The latest quarter may be unchanged even when Land Registry revises past sales.
    # Check original annual GET receipts before touching the staged cache.
    sales_tags = None
    if now["sales"] == periods.NOW["sales"]:
        sales_tags = source_revisions.sales_refresh_tags(ROOT / "raw")
        if sales_tags is not None:
            stale.append("sales.csv")
            print("Annual Land Registry sources changed; rebuilding the complete sales history")
    # Each subprocess resolves its inputs relative to its own pipeline directory.
    # Keep the working snapshot untouched until all six stages have succeeded.
    with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
        stage = Path(temporary)
        for folder in ("raw", "pipeline", "site"):
            shutil.copytree(ROOT / folder, stage / folder)
        for name in stale:
            (stage / "raw" / name).unlink(missing_ok=True)
        if "sales.csv" in stale:
            # A newly fetched cache has its own manifest; an older standalone
            # receipt cannot identify the new bytes, even if local rows coincide.
            (stage / "raw/sales-source-receipt.json").unlink(missing_ok=True)
        (stage / "pipeline/periods.json").write_text(json.dumps(now) + "\n", encoding="utf-8")
        steps = ("fetch.py", "fetch.py --refresh-food", "build.py", "facts.py", "about.py", "council.py")
        for step in steps:
            print(step, flush=True)
            subprocess.run([sys.executable, *f"pipeline/{step}".split()], cwd=stage, check=True)
            if step == "fetch.py":
                if sales_tags is not None:
                    source_revisions.verify_refreshed_sales(stage / "raw", sales_tags)
                check_whole(now, stage)
        publish(stage)
    for k, v in now.items():
        print(f"{k}: {periods.NOW[k]} -> {v}" if v != periods.NOW[k] else f"{k}: {v}, no change")


def load(name, commit=None):
    path = f"site/data/{name}.js"
    text = (
        subprocess.run(["git", "show", f"{commit}:{path}"], cwd=ROOT, check=True, capture_output=True, text=True).stdout
        if commit
        else read(path)
    )
    return json.JSONDecoder().raw_decode(text, text.index(",") + 1)[0]


def flat(value, name=""):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from flat(v, f"{name}.{k}" if name else k)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from flat(v, f"{name}[{i}]")
    else:
        yield name, value


def changes(old, new):
    """Every borough-wide figure that differs, with a mark on those that moved by a fifth or more."""
    # "low" lists single food businesses, which change most days.
    old, new = ({k: v for k, v in flat(x) if not k.startswith("low[")} for x in (old, new))
    for name in [*old, *(n for n in new if n not in old)]:
        a, b = old.get(name), new.get(name)
        if a != b:
            numbers = all(isinstance(v, (int, float)) for v in (a, b))
            big = not numbers or abs(b - a) >= 0.2 * abs(a)
            yield f"{name}: {a} -> {b}" + ("  LOOK AT THIS" if big else "")


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--compare", metavar="COMMIT", help="show how the boroughs' figures differ from this commit")
    options.add_argument("--apply", action="store_true", help="take in the newest figures and rebuild")
    chosen = options.parse_args()
    if chosen.apply:
        apply()
    commit = chosen.compare or ("HEAD" if chosen.apply else None)
    if not commit:
        raise SystemExit(1 if check() else 0)
    for p in PLACES.values():
        found = list(changes(load(f"{p.path}facts", commit)["city"], load(f"{p.path}facts")["city"]))
        old, new = ({"prices": load(f"{p.path}core", c)["citySold"]} for c in (commit, None))
        print(f"{p.name}:", "\n".join([*found, *changes(old, new)]) or "no figure for the whole borough has changed.")


if __name__ == "__main__":
    main()
