import json
import re
import sys
from types import SimpleNamespace

import pytest
from test_data import ROOT

sys.path.insert(0, str(ROOT / "pipeline"))
updates = pytest.importorskip("updates")
periods = pytest.importorskip("periods")


def test_months_cross_the_year():
    assert updates.add("2026-11", 3) == "2027-02" and updates.add("2027-01", -1) == "2026-12"
    assert [updates.quarter_end(m) for m in ("2026-09", "2026-10", "2026-12", "2027-02")] == [
        "2026-09",
        "2026-09",
        "2026-12",
        "2026-12",
    ]


def test_stop_and_search_waits_for_merseyside():
    dates = [{"date": "2026-11", "stop-and-search": ["kent"]}, {"date": "2026-10", "stop-and-search": ["merseyside"]}]
    assert updates.police(dates) == "2026-11" and updates.police(dates, stops=True) == "2026-10"


def test_an_unreachable_source_is_never_called_up_to_date(monkeypatch, capsys):
    def broken():
        raise OSError("no answer")

    monkeypatch.setattr(updates, "CHECKS", {"A": lambda: ("1", "1"), "B": lambda: ("1", "2"), "C": broken})
    assert updates.check() == 1
    lines = capsys.readouterr().out.splitlines()
    assert [line.split("  ")[0] for line in lines] == ["UP TO DATE", "NEWER", "NOT CHECKED"]


def test_changes_mark_large_moves_and_missing_figures():
    found = list(updates.changes({"a": 100, "b": [5, 6], "c": 1}, {"a": 103, "b": [5, 9], "d": 2}))
    assert found == ["a: 100 -> 103", "b[1]: 6 -> 9  LOOK AT THIS", "c: 1 -> None  LOOK AT THIS", "d: None -> 2  LOOK AT THIS"]


def test_the_site_states_each_date_the_check_reads():
    for pattern in (
        r"patients on 1 (\w+ \d{4})",
        r"Ofcom, (\w+ \d{4})",
        r"Department for Education, (\w+ \d{4})",
        r"Full (20\d\d)/\d\d bills",
    ):
        assert updates.stated(pattern)


def test_station_refresh_reads_both_published_years(monkeypatch):
    monkeypatch.setattr(updates.fetch, "get", lambda url: SimpleNamespace(text="April 2027 to March 2028"))
    published = {p.path + "facts": updates.load(p.path + "facts") for p in updates.PLACES.values()}
    current = published["facts"]["city"]["stationYears"][-1][0]
    assert updates.trains() == (f"March {int(current[:4]) + 1}", "March 2028")
    monkeypatch.setattr(updates, "load", published.__getitem__)
    for item in published.values():
        item["city"]["stationYears"] = [["2026/27", 100]]
    assert updates.trains() == ("March 2027", "March 2028")
    published["sefton/facts"]["city"]["stationYears"] = [["2025/26", 100]]
    with pytest.raises(ValueError, match="station years"):
        updates.trains()


def test_dates_on_the_site_come_from_the_periods():
    made = json.loads((ROOT / "site/js/dates.js").read_text(encoding="utf-8").split("const WHEN = ")[1].rstrip(";\n"))
    assert made == periods.for_site()


def test_periods_move_together(monkeypatch):
    assert periods.three_years("2026-09") == ("2023-10-01", "2026-10-01")
    assert periods.year_to("2026-04")[::11] == ["2025-05", "2026-04"]
    monkeypatch.setattr(periods, "SALES_YEAR", 2026)
    monkeypatch.setattr(periods, "SALES", periods.three_years("2026-12"))
    monkeypatch.setattr(periods, "SALES_BEFORE", periods.three_years("2016-12"))
    monkeypatch.setattr(periods, "NOW", periods.NOW | {"sales": "2026-12"})
    words = periods.for_site()
    assert (words["sales"], words["salesYearLabel"], words["salesYearNote"]) == ("January 2024 to December 2026", "2026", "")


@pytest.mark.parametrize("failure", ["fetch.py", "facts.py", "council.py", None])
def test_refresh_is_all_or_nothing(monkeypatch, tmp_path, failure):
    for directory in ("raw", "site/data", "site/js", "pipeline"):
        (tmp_path / directory).mkdir(parents=True)
    for name in ("sales.csv", "crime.csv", "stations.csv", "food_Liverpool.xml", "manifest.json"):
        (tmp_path / "raw" / name).write_text("old")
    (tmp_path / "site/js/dates.js").write_text("old")
    dates = tmp_path / "pipeline/periods.json"
    dates.write_text(json.dumps(periods.NOW))
    (tmp_path / "site/data/core.js").write_text("old")

    def snapshot():
        return {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}

    before = snapshot()

    def run(command, cwd, **_):
        if command[0] == "git":
            return type("Done", (), {"stdout": b""})
        step = command[1].split("/")[-1]
        if step == "fetch.py":
            for name in ("stations.csv", "schools.csv", "manifest.json", "sales.csv"):
                (cwd / "raw" / name).write_text("new")
            (cwd / "raw/food_Liverpool.xml").unlink(missing_ok=True)
        if step == "build.py":
            (cwd / "site/data/core.js").write_text("new")
            (cwd / "site/data/new.js").write_text("new")
        if step == failure:
            raise RuntimeError(step)

    monkeypatch.setattr(updates, "ROOT", tmp_path)
    monkeypatch.setattr(periods, "FILE", dates)
    monkeypatch.setattr(updates.subprocess, "run", run)
    monkeypatch.setattr(updates, "check_whole", lambda *args: None)
    monkeypatch.setattr(updates, "latest_sales", lambda: "2099-12")
    monkeypatch.setattr(updates, "latest_police", lambda stops=False: "2099-12")
    monkeypatch.setattr(updates, "latest_claims", lambda: "2099-12")
    monkeypatch.setattr(updates, "inflation", lambda sales: [1, 2, 3])
    if failure:
        with pytest.raises(RuntimeError, match=failure):
            updates.apply()
        assert snapshot() == before
    else:
        updates.apply()
        assert json.loads(dates.read_text())["sales"] == "2099-12"
        for name in ("raw/stations.csv", "raw/schools.csv", "raw/manifest.json", "site/data/core.js", "site/data/new.js"):
            assert (tmp_path / name).read_text() == "new"


def test_publication_failure_restores_earlier_replacements(tmp_path, monkeypatch):
    from pathlib import Path

    monkeypatch.setattr(updates, "ROOT", tmp_path)
    stage = tmp_path / "stage"
    paths = ("raw/manifest.json", "site/data/core.js", "site/js/dates.js", "pipeline/periods.json")
    for root, value in ((stage, "new"), (tmp_path, "old")):
        for name in paths:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(value)
    replace = Path.replace

    def fail_last(path, target):
        if path == stage / "pipeline/periods.json":
            raise OSError("final rename failed")
        return replace(path, target)

    monkeypatch.setattr(Path, "replace", fail_last)
    with pytest.raises(OSError, match="final rename"):
        updates.publish(stage)
    assert all((tmp_path / name).read_text() == "old" for name in paths)
    assert not list(tmp_path.glob("previous-*"))


def test_low_nonzero_volume_is_flagged_for_review():
    months = periods.year_to("2026-12")
    counts = dict.fromkeys(months, 10)
    assert updates.thin(counts, months) == []
    counts["2026-12"] = 4
    assert updates.thin(counts, months) == ["2026-12"]


def test_no_page_types_in_a_date_that_moves():
    """These come from dates.js, so that one update changes them everywhere."""
    words = periods.for_site()
    moving = [v for k, v in words.items() if k not in ("resales", "salesYear", "electricityYear", "bettingMonth", "claims") and v]
    moving += [span[k] for name, span in words["resales"].items() for k in ("label", "from", "to") if span[k] != "2005–07"]
    for path in (ROOT / "site/js").rglob("*.js"):
        # The flood file is refreshed by hand, so its date can match one of these by chance.
        text = re.sub("const FLOOD_DATE = .*", "", path.read_text(encoding="utf-8"))
        found = [] if path.name == "dates.js" else [v for v in moving if str(v) in text]
        assert found == [], path.name


def test_an_update_rewrites_the_ward_summaries_last():
    steps = re.search(r"steps = \((.*)\)", (ROOT / "pipeline/updates.py").read_text(encoding="utf-8"))[1]
    assert steps.index("build.py") < steps.index("facts.py") < steps.index("about.py")


def test_only_the_outcome_window_waits_six_months():
    assert periods.year_to("2027-01")[::11] == ["2026-02", "2027-01"]
    assert periods.outcome_year("2027-01")[::11] == ["2025-08", "2026-07"]
    assert len(periods.police_months("2027-01")) == 36


def test_empty_months_fail_even_if_the_median_is_zero(tmp_path):
    (tmp_path / "sales.csv").write_text("date,council\n")
    assert len(updates.missing_months(tmp_path, "sales.csv", periods.police_months("2026-10"))) == 72


@pytest.mark.parametrize("fault", ["duplicate", "empty", "unknown ward"])
def test_partial_lookup_cannot_replace_a_good_copy(tmp_path, monkeypatch, fault):
    fetch = updates.fetch
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    (tmp_path / "wards.json").write_text(json.dumps({"features": [{"properties": {"WD26CD": "A"}}]}))
    existing = tmp_path / "oa_wards.csv"
    existing.write_text("previous lookup")

    class Response:
        def __init__(self, params):
            self.params = params

        def json(self):
            if "returnCountOnly" in self.params:
                return {"count": 2}
            after = self.params["resultOffset"]
            if after and fault == "empty":
                return {"features": []}
            attrs = {"OA21CD": "1" if not after or fault == "duplicate" else "2", "WD26CD": "B" if after else "A"}
            return {"features": [{"attributes": attrs}]}

    monkeypatch.setattr(fetch, "get", lambda url, params: Response(params))
    with pytest.raises(ValueError, match="ONS"):
        fetch.census_wards(existing)
    assert existing.read_text() == "previous lookup"


def test_police_caches_without_points_or_neighbours_are_replaced(tmp_path, monkeypatch):
    monkeypatch.setattr(updates.fetch, "shapes", lambda name: [{"LSOA21CD": "ours"}])
    monkeypatch.setattr(periods, "police_months", lambda month: ["2026-10"])
    path = tmp_path / "crime.csv"
    for text, old in (
        ("month,lsoa\n2026-10,next door\n", True),
        ("month,lsoa,longitude\n2026-10,ours\n2026-10,\n", True),
        ("month,lsoa,longitude\n2026-09,ours\n2026-10,next door\n", True),
        ("month,lsoa,longitude\n2026-10,ours\n2026-10,next door\n", False),
    ):
        path.write_text(text)
        assert updates.fetch.old_crime(path) == old


def test_interrupted_police_download_keeps_the_existing_cache(tmp_path):
    path = tmp_path / "crime.csv"
    path.write_text("last complete download")

    def rows():
        yield ["first"]
        raise OSError("lost connection")

    with pytest.raises(OSError):
        updates.fetch.save(path, ["month"], rows())
    assert path.read_text() == "last complete download"
    assert list(tmp_path.iterdir()) == [path]


def test_repeat_sale_groups_move_on_together(monkeypatch):
    first, middle, last = periods.RESOLD
    assert first == (2005, 2007)
    assert middle == (last[0] - 10, last[1] - 10) and last[1] == periods.SALES_YEAR
    monkeypatch.setattr(periods, "NOW", periods.NOW | {"prices": [80, 100, 150]})
    assert [span["inflation"] for span in periods.resales().values()] == [50, 25, 88]


@pytest.fixture
def cpi(monkeypatch):
    import datetime
    from types import SimpleNamespace

    months = [
        {"date": datetime.date(year, month, 1).strftime("%Y %b"), "value": "100"}
        for year in range(2005, 2027)
        for month in range(1, 13)
    ]
    series = {"description": {"cdid": "D7BT"}, "months": months}
    monkeypatch.setattr(updates.fetch, "get", lambda url: SimpleNamespace(json=lambda: series))
    return series


def test_cpi_windows(cpi):
    months = cpi["months"]
    months[17]["value"] = "200"
    months[108]["value"] = "136"
    months[-4]["value"] = "166"
    months[-3]["value"] = "999"
    assert updates.inflation("2026-09") == [100 + 100 / 36, 101, 102]


@pytest.mark.parametrize("month", ["2006 Jun", "2015 Jan", "2026 Sep"])
def test_cpi_requires_each_month_once(cpi, month):
    months = cpi["months"]
    row = next(m for m in months if m["date"] == month)
    months.remove(row)
    with pytest.raises(ValueError, match="Missing.*" + month):
        updates.inflation("2026-09")
    months.extend([row, row | {"value": "99"}])
    with pytest.raises(ValueError, match="Duplicate.*" + month):
        updates.inflation("2026-09")


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf", "", True, None])
def test_cpi_invalid_observation(cpi, value):
    cpi["months"][17]["value"] = value
    with pytest.raises(ValueError, match="2006 Jun"):
        updates.inflation("2026-09")


def test_cpi_wrong_series(cpi):
    cpi["description"]["cdid"] = "L522"
    with pytest.raises(ValueError, match="D7BT"):
        updates.inflation("2026-09")


ENERGY_CHECKS = (
    ("Electricity use", "electricity_areas.xlsx", updates.GOV_UK + "lower-and-middle-super-output-areas-electricity-consumption"),
    (
        "Electricity use (councils)",
        "electricity_councils.xlsx",
        updates.GOV_UK + "regional-and-local-authority-electricity-consumption-statistics",
    ),
    ("Gas use", "gas_areas.xlsx", updates.GOV_UK + "lower-and-middle-super-output-areas-gas-consumption"),
    ("Gas use (councils)", "gas_councils.xlsx", updates.GOV_UK + "regional-and-local-authority-gas-consumption-statistics"),
    ("Electricity bills", "electricity_bills.xlsx", updates.GOV_UK_SETS + "annual-domestic-energy-price-statistics"),
    ("Gas bills", "gas_bills.xlsx", updates.GOV_UK_SETS + "annual-domestic-energy-price-statistics"),
)


@pytest.mark.parametrize("changed", [name for _, name, _ in ENERGY_CHECKS])
def test_energy_check_detects_each_source_independently(monkeypatch, changed):
    class Response:
        def __init__(self, url):
            self.url = url

        def json(self):
            return {
                "attachments": [
                    updates.fetch.SOURCES[name][0] for _, name, page in ENERGY_CHECKS if page == self.url and name != changed
                ]
            }

    monkeypatch.setattr(updates.fetch, "get", Response)
    for label, name, _ in ENERGY_CHECKS:
        used, newest = updates.CHECKS[label]()
        assert (used != newest) == (name == changed)


@pytest.mark.parametrize(
    "outcome", ["same", "changed", "standalone", "unknown", "legacy", "race", "failed_fetch", "bad_cache", "weak_head"]
)
def test_apply_same_quarter_sales_revision(monkeypatch, tmp_path, outcome):
    from types import SimpleNamespace

    import fetch

    for directory in ("raw", "site/data", "site/js", "pipeline"):
        (tmp_path / directory).mkdir(parents=True)
    raw = tmp_path / "raw"
    sales = raw / "sales.csv"
    sales.write_text("old complete sales")
    (raw / "crime.csv").write_text("unchanged crime")
    (raw / "cpi.json").write_text("old CPI")
    dates = tmp_path / "pipeline/periods.json"
    dates.write_text(json.dumps(periods.NOW))
    (tmp_path / "site/js/dates.js").write_text("old")
    (tmp_path / "site/data/core.js").write_text("old")
    years = [2013, 2026]
    annual = {str(y): {"url": fetch.PRICES.format(y), "etag": '"old"'} for y in years}
    entry = {"fetched": "2026-12-30", **fetch.fingerprint(sales)}
    if outcome not in {"legacy", "standalone"}:
        entry["annual_sources"] = annual
    (raw / "manifest.json").write_text(json.dumps({"sales.csv": entry}))
    if outcome == "standalone":
        (raw / "sales-source-receipt.json").write_text(
            json.dumps({"fetched": "2026-12-30", "annual": annual, "sales.csv": fetch.fingerprint(sales)})
        )
    if outcome == "bad_cache":
        sales.write_text("damaged sales")

    def snapshot():
        return {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}

    before = snapshot()
    calls = []
    refreshed = outcome in {"changed", "standalone", "race", "failed_fetch", "unknown", "weak_head"}

    def head(url, **kwargs):
        calls.append(url)
        year = next(y for y in years if url == fetch.PRICES.format(y))
        if outcome == "unknown" and year == 2026:
            raise OSError("offline")
        tag = '"new"' if refreshed and year == 2013 else '"old"'
        if outcome == "weak_head" and year == 2026:
            tag = 'W/"weak"'
        return SimpleNamespace(status_code=200, headers={"ETag": tag}, raise_for_status=lambda: None)

    def run(command, cwd, **_):
        if command[0] == "git":
            return SimpleNamespace(stdout=b"")
        step = command[1].split("/")[-1]
        if step == "fetch.py" and len(command) == 2:
            staged = cwd / "raw" / "sales.csv"
            assert not (cwd / "raw" / "cpi.json").exists()
            assert (cwd / "raw" / "crime.csv").read_text() == "unchanged crime"
            assert staged.exists() == (not refreshed)
            if refreshed:
                assert not (cwd / "raw" / "sales-source-receipt.json").exists()
                if outcome == "failed_fetch":
                    raise OSError("failed download")
                staged.write_text("new complete sales")
                tags = {k: dict(v) for k, v in annual.items()}
                tags["2013"]["etag"] = '"raced"' if outcome == "race" else '"new"'
                new_entry = {"fetched": "2027-01-01", **fetch.fingerprint(staged), "annual_sources": tags}
                (cwd / "raw" / "manifest.json").write_text(json.dumps({"sales.csv": new_entry}))

    monkeypatch.setattr(updates, "ROOT", tmp_path)
    monkeypatch.setattr(fetch, "RAW", raw)
    monkeypatch.setattr(fetch, "PRICE_YEARS", years)
    monkeypatch.setattr(fetch.requests, "head", head)
    monkeypatch.setattr(updates.subprocess, "run", run)
    monkeypatch.setattr(updates, "check_whole", lambda *args: None)
    monkeypatch.setattr(updates, "latest_sales", lambda: periods.NOW["sales"])
    monkeypatch.setattr(updates, "latest_police", lambda stops=False: periods.NOW["stops" if stops else "crimes"])
    monkeypatch.setattr(updates, "latest_claims", lambda: periods.NOW["claims"])
    monkeypatch.setattr(updates, "inflation", lambda sales: [1, 2, 3])
    if outcome in {"same", "changed", "standalone"}:
        updates.apply()
        assert sales.read_text() == ("new complete sales" if refreshed else "old complete sales")
        assert len(calls) == 2
        assert json.loads(dates.read_text())["sales"] == periods.NOW["sales"]
    else:
        with pytest.raises((ValueError, OSError)):
            updates.apply()
        assert snapshot() == before
