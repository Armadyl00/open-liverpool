"""Say which sources have newer figures than the site, or how the city's figures have changed. Changes nothing.

python pipeline/updates.py                  which sources have something newer
python pipeline/updates.py --compare main   the city's figures now against another commit

Census and boundary files are fixed, and map files change daily, so neither is checked.
"""

import argparse
import datetime
import json
import re
import subprocess
import tempfile
from pathlib import Path

import build
import fetch

ROOT = Path(__file__).resolve().parent.parent
GOV_UK = "https://www.gov.uk/api/content/government/statistics/"
NHS = "https://digital.nhs.uk/data-and-information/publications/statistical/patients-registered-at-a-gp-practice/"
RAIL = "https://dataportal.orr.gov.uk/statistics/usage/estimates-of-station-usage"
SPILLS = "https://www.data.gov.uk/api/action/package_show?id=19f6064d-7356-466f-844e-d20ea10ae9fd"
LATEST_SALES = fetch.PRICES.format("monthly-update-new-version")
SETTLE = 6  # The crime year stops six months short of the newest file, so cases have had time to get a result.

read = lambda name: (ROOT / name).read_text(encoding="utf-8")
date = lambda text: datetime.datetime.strptime(text, "%d %B %Y").date()
month_name = lambda month: f"{datetime.date.fromisoformat(month + '-01'):%B %Y}"


def add(month, n):
    """2026-11 and 3 gives 2027-02."""
    years, months = divmod(int(month[:4]) * 12 + int(month[5:7]) - 1 + n, 12)
    return f"{years}-{months + 1:02}"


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


def prices():
    used = add(build.NOW[1][:7], -1)
    text = fetch.get(LATEST_SALES).text
    # A few sales carry a wrong or very recent date, so a month counts once it has a good number of them.
    months = re.findall(r'^"[^"]*","\d+","(\d{4}-\d\d)', text, re.M)
    newest = max(m for m in set(months) if months.count(m) >= 5000)
    return month_name(used), month_name(quarter_end(add(newest, -1)))


def crimes():
    newest = police(fetch.get("https://data.police.uk/api/crimes-street-dates").json())
    return month_name(fetch.MONTHS[-1]), month_name(add(newest, -SETTLE))


def searches():
    newest = police(fetch.get("https://data.police.uk/api/crimes-street-dates").json(), stops=True)
    return month_name(fetch.STOP_MONTHS[-1]), month_name(newest)


def food():
    found = fetch.get(fetch.FOOD, headers={"x-api-version": "2", "accept": "application/json"}).json()["authorities"]
    return load("facts")["city"]["foodDate"], next(a["LastPublishedDate"] for a in found if a["Name"] == "Liverpool")[:10]


def betting():
    used = date(stated(r"premises register, (\d+ \w+ \d{4})"))
    # The register changes daily, so a new copy is only worth taking every three months.
    due = datetime.date.today() - used > datetime.timedelta(90)
    return f"{used}", f"{datetime.date.today()}" if due else f"{used}"


def patients():
    used = f"{date('1 ' + stated(r'patients on 1 (\w+ \d{4})')):%Y-%m}"
    newest = used
    for n in range(1, 13):
        month = add(used, n)
        r = fetch.requests.get(NHS + month_name(month).lower().replace(" ", "-"), timeout=60, headers=fetch.HEADERS)
        if r.status_code != 404:
            r.raise_for_status()
        if "gp-reg-pat-prac-all" not in r.text:  # a page with no file is only an announcement
            break
        newest = month
    return month_name(used), month_name(newest)


def schools():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "schools.csv"
        fetch.schools(path)
        dates = [r["CensusDate"] for r in build.csv.DictReader(path.open(encoding="utf-8")) if r["CensusDate"]]
    newest = max(datetime.datetime.strptime(d, "%d-%m-%Y") for d in dates)
    return stated(r"Department for Education, (\w+ \d{4})"), f"{newest:%B %Y}"


def spills():
    years = re.findall(r"EDM_(20\d\d)_Storm_Overflow_Annual_Return", fetch.get(SPILLS).text)
    return re.search(r"EDM_(20\d\d)", str(fetch.SOURCES["overflows.zip"]))[1], max(years)


def trains():
    years = re.findall(r"April 20\d\d to March (20\d\d)", fetch.get(RAIL).text)
    return "March " + stated(r"ticket sales, April 20\d\d to March (20\d\d)"), "March " + max(years)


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


def bills():
    used = stated(r"Full (20\d\d)/\d\d bills")
    today = datetime.date.today()
    return f"{used}/{int(used[2:]) + 1}", (lambda y: f"{y}/{y % 100 + 1}")(today.year - (today.month < 4))


CHECKS = {
    "Sold prices": prices,
    "Crimes": crimes,
    "Stop and search": searches,
    "Food hygiene": food,
    "Betting shops": betting,
    "Patients per GP": patients,
    "Schools": schools,
    "Storm overflows": spills,
    "Train stations": trains,
    "Outdoor fires": fires,
    "Fuel poverty": yearly(
        "sub-regional-fuel-poverty-data-2026-2024-data", "sub-regional-fuel-poverty-data-2027-2025-data", "fuel.xlsx"
    ),
    "Council tax bands": yearly("council-tax-stock-of-properties-2026", "council-tax-stock-of-properties-2027", "bands.zip"),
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
    """Every city figure that differs, with a mark on those that moved by a fifth or more."""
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
    options.add_argument("--compare", metavar="COMMIT", help="show how the city's figures differ from this commit")
    commit = options.parse_args().compare
    if not commit:
        raise SystemExit(1 if check() else 0)
    found = list(changes(load("facts", commit)["city"], load("facts")["city"]))
    found += changes({"prices": load("core", commit)["citySold"]}, {"prices": load("core")["citySold"]})
    print("\n".join(found) or "No city figure has changed.")


if __name__ == "__main__":
    main()
