"""Build the dated local indicators snapshot from the official files in docs/indicators.md."""

import csv
import gzip
import hashlib
import io
import json
import sys
import zipfile
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

import build
import facts
import openpyxl
import shapefile
from places import HERE

source = Path(sys.argv[1])
source_files = json.loads(Path(__file__).with_name("indicator-sources.json").read_text())
build.RAW = source
city = HERE.code


def sheet(pattern, title):
    book = openpyxl.load_workbook(
        source / next(name for name in source_files if Path(name).match(pattern)), read_only=True, data_only=True
    )
    try:
        yield from book[title].values
    finally:
        book.close()


def housing():
    rent = next(r for r in sheet("priceindex*.xlsx", "Table 1") if r[1] == city and str(r[0]).startswith("2026-11-"))
    purchase = next(r[-1] for r in sheet("housingpurchase*.xlsx", "1") if r[2] == city)
    share = next(r[-1] for r in sheet("privaterental*.xlsx", "Table 4") if r[0] == city)
    incomes = {r[0]: [r[6], r[8], r[7]] for r in sheet("datasetfinal.xlsx", "Net income after housing costs") if r[2] == city}
    return {
        "rent": [rent[i] for i in (7, 11, 15, 19, 23)],
        "purchase": purchase,
        "share": round(share * 100, 1),
        "income": incomes,
    }


def read(stream):
    return csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig"))


def education(local):
    schools = {s["urn"]: {} for s in local["schools"] + local["otherSchools"]}

    def add(urn, key, value):
        if urn in schools and value.rstrip("%").replace(".", "", 1).isdigit():
            if key in schools[urn]:
                raise ValueError("duplicate school result")
            schools[urn][key] = round(float(value.rstrip("%")), 1)

    with zipfile.ZipFile(source / "ks2.zip") as z:
        for r in read(z.open("202526_england_ks2_revised.csv")):
            add(r["URN"], "ks2", r["PTRWM_EXP"])
    with gzip.open(source / "ks4.csv.gz") as stream:
        for r in read(stream):
            if r["time_period"] == "202526" and r["breakdown"] == "Total" and r["breakdown_topic"] == "Total":
                add(r["school_urn"], "ks4", r["attainment8_average"])
    with zipfile.ZipFile(source / "abs.zip") as z:
        for r in read(z.open("data/Absence_2term_school.csv")):
            if r["time_period"] == "202526":
                add(r["school_urn"], "absence", r["sess_overall_percent"])
    return schools


def background(name):
    with zipfile.ZipFile(source / name) as z:
        with shapefile.Reader(dbf=z.open(next(f for f in z.namelist() if f.endswith(".dbf")))) as reader:
            return {
                (r.CENTER_X // 1000, r.CENTER_Y // 1000): r.BAND_1
                for r in reader.iterRecords()
                if 320000 < r.CENTER_X < 365000 and 370000 < r.CENTER_Y < 430000
            }


def departures():
    with (source / "stops.csv").open(encoding="utf-8-sig") as f:
        stops = {
            r["ATCOCode"]: (int(r["Easting"]), int(r["Northing"]))
            for r in csv.DictReader(f)
            if r["Status"] == "active" and r["StopType"] in ("BCT", "BCS")
        }
    days = {"20270105": "tuesday", "20270109": "saturday", "20270110": "sunday"}
    with zipfile.ZipFile(source / "bus.zip") as z:

        def rows(name):
            return read(z.open(name + ".txt"))

        routes = {r["route_id"] for r in rows("routes") if r["route_type"] == "3"}
        active = defaultdict(set)
        for r in rows("calendar"):
            for day, label in days.items():
                if r["start_date"] <= day <= r["end_date"] and r[label] == "1":
                    active[r["service_id"]].add(day)
        for r in rows("calendar_dates"):
            if r["date"] in days:
                service = active[r["service_id"]]
                if r["exception_type"] == "1":
                    service.add(r["date"])
                else:
                    service.discard(r["date"])
        trips = {
            r["trip_id"]: active[r["service_id"]] for r in rows("trips") if r["route_id"] in routes and active[r["service_id"]]
        }
        calls = defaultdict(lambda: defaultdict(set))
        for r in rows("stop_times"):
            stop = r["stop_id"]
            if stop in stops and r["pickup_type"] in ("", "0") and r["departure_time"]:
                for day in trips.get(r["trip_id"], ()):
                    calls[stop][day].add(r["trip_id"])
    # Index by 400 m squares. A trip passing several nearby stops counts once.
    grid = defaultdict(list)
    for stop, by_day in calls.items():
        x, y = stops[stop]
        grid[x // 400, y // 400].append((x, y, by_day))
    if not grid:
        raise ValueError("No boarding stops")

    def at(x, y):
        nearby = [
            c
            for i in range(x // 400 - 1, x // 400 + 2)
            for j in range(y // 400 - 1, y // 400 + 2)
            for sx, sy, c in grid[i, j]
            if (x - sx) ** 2 + (y - sy) ** 2 <= 400**2
        ]
        return [len(set().union(*(c.get(day, ()) for c in nearby))) for day in days]

    return at


def main():
    for name, receipt in source_files.items():
        with (source / name).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != receipt["sha256"]:
                raise ValueError(f"Review changed source and reporting periods before rebuilding: {name}")
    local = facts.built("facts")
    result = housing()
    result["schools"] = education(local)
    print(
        HERE.name,
        result["rent"],
        len(result["income"]),
        [sum(k in s for s in result["schools"].values()) for k in ("ks2", "ks4", "absence")],
        flush=True,
    )
    gases = [background(f) for f in ("nitrogen.zip", "pm.zip")]
    buses = departures()
    pcs = build.postcode_points()
    areas = defaultdict(list)
    for entry in facts.built("search")["postcodes"].split():
        pc, index, *_ = entry.split(":")
        x, y = pcs[pc]
        areas[int(index)].append([*(g[x // 1000, y // 1000] for g in gases), *buses(x, y)])
    result["areas"] = {}
    for i, a in enumerate(facts.built("core")["areas"]):
        no2, pm, tue, sat, sun = zip(*areas[i])
        result["areas"][a["c"]] = [round(mean(no2), 1), round(mean(pm), 1), median(tue), median(sat), median(sun)]
    build.write(HERE.path + "indicators", result)


if __name__ == "__main__":
    main()
