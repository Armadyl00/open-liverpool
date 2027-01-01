"""The dates of the sources that move on during the year. updates.py --apply changes periods.json; nothing else should.

sales, crimes, stops and claims are the last month used. betting is the day the register was copied. prices is the average
Consumer Prices Index (ONS, D7BT) in each of the three repeat sale periods, RESOLD below.
"""

import datetime
import json
import math
from pathlib import Path

FILE = Path(__file__).with_name("periods.json")
NOW = json.loads(FILE.read_text(encoding="utf-8"))


def parse_cpi(series, required_months=None):
    """Validate an ONS D7BT monthly CPI payload and return {YYYY-MM: float}."""
    if series.get("description", {}).get("cdid") != "D7BT":
        raise ValueError("Expected ONS CPI series D7BT")
    raw = {}
    for row in series["months"]:
        month = datetime.datetime.strptime(row["date"], "%Y %b").strftime("%Y-%m")
        if month in raw:
            raise ValueError(f"Duplicate CPI for {row['date']} ({month})")
        raw[month] = row.get("value")

    def validate(month):
        label = datetime.datetime.strptime(month, "%Y-%m").strftime("%Y %b")
        if month not in raw:
            raise ValueError(f"Missing CPI for {label} ({month})")
        observation = raw[month]
        try:
            value = float(observation)
        except (TypeError, ValueError) as error:
            raise ValueError(f"Invalid CPI for {label} ({month})") from error
        if isinstance(observation, bool) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"Invalid CPI for {label} ({month})")
        return value

    months = sorted(raw) if required_months is None else list(dict.fromkeys(required_months))
    return {month: validate(month) for month in months}


def repeat_cpi_months(sales):
    """All months in the exact three matching windows, not only months with a pair."""
    year = int(sales[:4])
    windows = (("2005-01", "2007-12"), (f"{year - 12}-01", f"{year - 10}-12"), (f"{year - 2}-01", sales))
    for first, last in windows:
        month = first
        while month <= last:
            yield month
            month = add(month, 1)


def load_cpi(path, required_months=None):
    """Load validated monthly CPI values from a saved ONS D7BT JSON file."""
    return parse_cpi(json.loads(Path(path).read_text(encoding="utf-8")), required_months=required_months)


def add(month, n):
    """2026-11 and 3 gives 2027-02."""
    years, months = divmod(int(month[:4]) * 12 + int(month[5:7]) - 1 + n, 12)
    return f"{years}-{months + 1:02}"


def year_to(month):
    """The twelve months that end with this one."""
    return [add(month, n) for n in range(-11, 1)]


OUTCOME_LAG = 6  # Allow time for cases to progress. This lag applies only to outcomes.


def outcome_year(month):
    return year_to(add(month, -OUTCOME_LAG))


def police_months(month):
    """Three years of counts. The year of outcomes is among them."""
    return [add(month, n) for n in range(-35, 1)]


def claim_months(month):
    """The same month in each year from 2019, when Universal Credit had replaced the older benefits for new claims."""
    return [f"{year}{month[4:]}" for year in range(2019, int(month[:4]) + 1)]


def three_years(month):
    """The first day of the three years that end with this month, and the first day after them."""
    return f"{add(month, -35)}-01", f"{add(month, 1)}-01"


SALES = three_years(NOW["sales"])
SALES_BEFORE = three_years(add(NOW["sales"], -120))
SALES_YEAR = int(NOW["sales"][:4])  # the latest year with sales, which may be unfinished
# Repeat sales compare three-year groups, as few homes sell in two exact years. The first group is fixed, because the
# downloads start in 2005. The other two move on together, ten years apart.
RESOLD = [(2005, 2007), (SALES_YEAR - 12, SALES_YEAR - 10), (SALES_YEAR - 2, SALES_YEAR)]
SPANS = {"decade": (1, 2), "before": (0, 1), "whole": (0, 2)}  # which two groups each comparison uses


def words(month, short=False):
    return f"{datetime.date.fromisoformat(month + '-01'):{'%b' if short else '%B'} %Y}"


def span(first, last, short=False):
    return f"{words(first, short)} to {words(last, short)}"


def resales():
    """Each comparison of repeat sales in words, with how far prices in general rose."""
    years = [f"{first}–{last % 100:02}" for first, last in RESOLD]
    index = NOW["prices"]
    return {
        name: {
            "label": f"{RESOLD[a][0] + 1} to {RESOLD[b][0] + 1}",
            "first": RESOLD[a][0] + 1,
            "last": RESOLD[b][0] + 1,
            "from": years[a],
            "to": years[b],
            "columns": f"{years[a]}_to_{years[b]}".replace("–", "_"),
            "inflation": round(100 * (index[b] / index[a] - 1)),
        }
        for name, (a, b) in SPANS.items()
    }


def for_site():
    """The same dates in words, for the pages."""
    sales, crimes, stops = NOW["sales"], year_to(NOW["crimes"]), year_to(NOW["stops"])
    outcomes = outcome_year(NOW["crimes"])
    first = SALES[0][:7]
    before = SALES_BEFORE[0][:4], NOW["sales"][:4]
    last = datetime.date.fromisoformat(f"{sales}-01")
    whole = last.month == 12
    day = datetime.date.fromisoformat(NOW["betting"])
    electricity, gas = (NOW["energy"][kind] for kind in ("electricity", "gas"))
    return {
        "salesTo": words(sales),
        "sales": span(first, sales),
        "salesShort": span(first, sales, True),
        "salesFrom": words(first),
        "salesYears": f"{first[:4]} to {sales[:4]}",
        "salesYearsBefore": f"{before[0]} to {int(before[1]) - 10}",
        "salesColumns": f"{first[:4]}_{sales[2:4]}",
        "salesColumnsBefore": f"{before[0]}_{int(before[1]) - 10 - 2000}",
        "salesYear": SALES_YEAR,
        "salesYearLabel": str(SALES_YEAR) if whole else f"Jan–{last:%b %Y}" if last.month > 1 else f"{last:%b %Y}",
        "salesYearNote": "" if whole else f"{SALES_YEAR} covers January {f'to {last:%B}' if last.month > 1 else 'only'}. ",
        "resales": resales(),
        "crimes": span(crimes[0], crimes[-1]),
        "claims": words(NOW["claims"]),
        "claimsColumns": f"{words(NOW['claims'], True)[:3].lower()}{NOW['claims'][2:4]}",
        "outcomes": span(outcomes[0], outcomes[-1]),
        "outcomesColumns": "_".join(f"{words(m, True)[:3].lower()}{m[2:4]}" for m in (outcomes[0], outcomes[-1])),
        "crimesColumns": "_".join(f"{words(m, True)[:3].lower()}{m[2:4]}" for m in (crimes[0], crimes[-1])),
        "stops": span(stops[0], stops[-1]),
        "stopsShort": span(stops[0], stops[-1], True),
        "stopsColumns": "_".join(f"{words(m, True)[:3].lower()}{m[2:4]}" for m in (stops[0], stops[-1])),
        "betting": f"{day.day} {day:%B %Y}",
        "bettingMonth": f"{day:%B %Y}",
        "electricityYear": electricity,
        "gasPeriod": f"mid-May {gas} to mid-May {gas + 1}",
        "gasPeriodEnd": f"mid-May {gas + 1}",
        "gasColumns": f"may{gas % 100:02}_may{(gas + 1) % 100:02}",
    }


def write():
    body = json.dumps(for_site(), ensure_ascii=False, indent=2)
    path = FILE.parent.parent / "site/js/dates.js"
    path.write_text(f"/* Made by pipeline/facts.py from pipeline/periods.json. */\nconst WHEN = {body};\n", encoding="utf-8")
