"""Build pinned scheduled bus pickups near published postcode points."""

import csv
import hashlib
import io
import json
import math
import zipfile
from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import shape

DATES = (date(2027, 1, 5), date(2027, 1, 9), date(2027, 1, 10))
WEEK = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
AUTHORITIES = ("060", "061", "068", "069", "180", "250", "258", "259", "280")
ACROSS = {"E08000015", "E06000050", "E07000119", "E06000009"}
CITIES = {"Liverpool": "E08000012", "Sefton": "E08000014"}
MARGIN, DAY = 10000, 86400
HASHES = {
    "bods-nw.zip": "252b4262b65f7f936e2c1f2ccabe423a737096fc0cf6e175a7ef1a03d8218e5c",
    "codepo.zip": "2b1718d5f63d4eabb44c61c7b801586908f0cc7cf820844affa97ed2ce4c439a",
    "across-rivers.json": "dd821811bc2dd772348d2c8552447c4a22b8ad785387673e69b2be364b229b54",
    "borough-lsoa-bng.json": "39e2b2cca22be78dc7e536afb3fa0fc648f7cd65e3a32fb9f395eb2238dd2fb5",
    "naptan-060.csv": "270caa6bf271172df6931c9f4f55e6b5c5fa18a8132ae2cbf4b532c2979482cd",
    "naptan-061.csv": "25892a7cdbdd125a0b17785384b9e97cae803e35e736a292a579e3a011db2460",
    "naptan-068.csv": "5bb1ab800ccd698bce263d03a0006e22c226ccd7bfc21d437c41695e5331bfec",
    "naptan-069.csv": "1aaf72a0a2e51411623b0df34d709002f4c30a4b27d1357e6712618872b41832",
    "naptan-180.csv": "6976b18277461e1134abb3be146bca4fa4ec7c4d16a34a16a3dcf02c53ce7d9e",
    "naptan-250.csv": "552713ca696c91d7f9569257d071a1c4619dcd49bfb2f04c1f3486ec34f1ec23",
    "naptan-258.csv": "96ab7fb63ab6bb480dc688d3d99c3cec4d499186f74aca8c6ae4fe15d9e5de74",
    "naptan-259.csv": "1eb802b9e76f7a5c4ed480ad651535d71cae5631ab824984dc66a93068fe4fe7",
    "naptan-280.csv": "3c3d46b2a6a777bfa36dd04945983bcf3a0b0eecbf9fe32c61bf39153b55ffb5",
}
BODS = "https://data.bus-data.dft.gov.uk/timetable/download/gtfs-file/north_west/"
NAPTAN = "https://naptan.api.dft.gov.uk/v1/access-nodes?atcoAreaCodes={}&dataFormat=csv"
CODEPOINT = "https://api.os.uk/downloads/v1/products/CodePointOpen/downloads?area=GB&format=CSV&redirect="
ARC = "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services"
WARD = f"{ARC}/WD_DEC_2026_UK_BFC/FeatureServer/0/query"
LSOA = f"{ARC}/LSOA_2021_EW_BFE_V10_RUC/FeatureServer/3/query"
WARD_QUERY = {
    "where": "LAD26CD IN ('E08000015','E06000050','E07000119','E06000009')",
    "outFields": "WD26CD,LAD26CD",
    "outSR": 27700,
    "f": "geojson",
}
LSOA_QUERY = {
    "where": "LSOA21NM LIKE 'Liverpool %' OR LSOA21NM LIKE 'Sefton %'",
    "outFields": "LSOA21CD,LSOA21NM",
    "outSR": 27700,
    "f": "geojson",
}


def unique(rows, key):
    out = {}
    for row in rows:
        val = row[key]
        if not val or val in out:
            raise ValueError(f"Missing/duplicate {key}: {val}")
        out[val] = row
    return out


def asdate(text):
    return date(int(text[:4]), int(text[4:6]), int(text[6:8]))


def clock(text):
    h, m, s = map(int, text.split(":"))
    if not (0 <= h < 96 and 0 <= m < 60 and 0 <= s < 60):
        raise ValueError(f"Invalid GTFS time {text}")
    return h * 3600 + m * 60 + s


def active_days(calendar, exceptions, targets):
    relevant = {t - timedelta(days=offset) for t in targets for offset in range(4)}
    days = {}
    for sid, row in unique(calendar, "service_id").items():
        first, last = asdate(row["start_date"]), asdate(row["end_date"])
        if first > last or any(row[d] not in ("0", "1") for d in WEEK):
            raise ValueError(f"Invalid calendar {sid}")
        days[sid] = {d for d in relevant if first <= d <= last and row[WEEK[d.weekday()]] == "1"}
    seen = set()
    for row in exceptions:
        sid, d, kind = row["service_id"], asdate(row["date"]), row["exception_type"]
        if (sid, d) in seen or kind not in ("1", "2"):
            raise ValueError(f"Invalid exception {sid} {d}")
        seen.add((sid, d))
        a = days.setdefault(sid, set())
        if d in relevant:
            (a.add if kind == "1" else a.discard)(d)
    return {
        sid: [tuple(i for i, t in enumerate(targets) if t - timedelta(days=o) in a) for o in range(4)] for sid, a in days.items()
    }


def links_and_positions(site, raw):
    def asset(prefix, name):
        s = (site / prefix / f"{name}.js").read_text()
        return json.loads(s[s.index(",") + 1 : s.rindex(")")])

    links = {}
    for prefix, district in [("", CITIES["Liverpool"]), ("sefton", CITIES["Sefton"])]:
        core, search = asset(prefix, "core"), asset(prefix, "search")
        for entry in search["postcodes"].split():
            p, a, *override = entry.split(":")
            area = core["areas"][int(a)]
            ward = core["wards"][int(override[0]) if override else area["w"]]
            assert p not in links
            links[p] = (district, area["c"], ward["c"])
    positions = {}
    with zipfile.ZipFile(raw / "codepo.zip") as z:
        for file in ("l", "pr"):
            for r in csv.reader(io.TextIOWrapper(z.open(f"Data/CSV/{file}.csv"), encoding="utf-8")):
                if r[8] not in CITIES.values() or r[1] == "90":
                    continue
                p = r[0].replace(" ", "")
                if p in positions or p not in links or (r[8], r[9]) != (links[p][0], links[p][2]):
                    raise ValueError(f"Code-Point identity differs {p}")
                positions[p] = [int(r[2]), int(r[3])]
    assert set(positions) == set(links) and len(links) == 17331
    return links, positions


def bbox_inside(p, bounds):
    return all(a <= x <= b for a, x, b in zip(bounds[0], p, bounds[1], strict=True))


def stop_records(raw, bounds, convert):
    records, candidates = {}, {}
    for prefix in AUTHORITIES:
        with (raw / f"naptan-{prefix}.csv").open(encoding="utf-8-sig", newline="") as f:
            rows = unique(csv.DictReader(f), "ATCOCode")
        if not rows or any(not key.startswith(prefix) for key in rows):
            raise ValueError(f"Wrong NaPTAN authority {prefix}")
        for code, row in rows.items():
            code = code.upper()
            if code in records:
                raise ValueError(f"Duplicate NaPTAN code {code}")
            records[code] = row
            if row["Status"] != "active" or row["StopType"] not in ("BCT", "BCS"):
                continue
            xy = [int(row["Easting"]), int(row["Northing"])]
            if not bbox_inside(xy, bounds):
                continue
            if row["GridType"] not in ("UKOS", ""):
                raise ValueError(f"Unexpected grid {code}")
            if not row["GridType"] and math.dist(xy, convert.transform(float(row["Longitude"]), float(row["Latitude"]))) > 20:
                raise ValueError(f"Blank grid type with inconsistent coords {code}")
            candidates[code] = {
                "xy": xy,
                "name": row["CommonName"],
                "indicator": row["Indicator"],
                "locality": row["LocalityName"],
                "bearing": row["Bearing"],
            }
    return records, candidates


def times(feed, candidates, records, bounds, convert, targets):
    def table(name):
        return csv.DictReader(io.TextIOWrapper(feed.open(name + ".txt"), encoding="utf-8-sig", newline=""))

    info = list(table("feed_info"))[0]
    assert info["feed_publisher_name"] == "Bus Open Data Service (BODS)"
    assert asdate(info["feed_start_date"]) <= min(targets) - timedelta(days=3) <= max(targets) <= asdate(info["feed_end_date"])
    agencies = unique(table("agency"), "agency_id")
    routes = unique(table("routes"), "route_id")
    stops = unique(table("stops"), "stop_id")
    trips = unique(table("trips"), "trip_id")
    service = active_days(table("calendar"), table("calendar_dates"), targets)
    nearby = {}
    for sid, stop in stops.items():
        if stop["location_type"] not in ("0", ""):
            continue
        p = convert.transform(float(stop["stop_lon"]), float(stop["stop_lat"]))
        if bbox_inside(p, bounds):
            nearby[sid.upper()] = p
    selected = {}
    for tid, t in trips.items():
        r = routes[t["route_id"]]
        mask = service[t["service_id"]]
        if r["route_type"] != "3" or not any(mask):
            continue
        agency = agencies[r["agency_id"]]
        assert agency["agency_timezone"] == "Europe/London"
        selected[tid] = (
            mask,
            r["route_id"],
            agency["agency_name"],
            r["route_short_name"] or r["route_long_name"],
            t["trip_headsign"],
        )
    counts = defaultdict(lambda: [[0, 0, 0, 0, 0] for _ in targets])
    route_sets = defaultdict(lambda: [set() for _ in targets])
    used_routes = {}
    discrepancies = {k: Counter() for k in ("missing", "inactive", "otherType", "terminal", "coordinate")}
    audit = {
        "afterMidnightPickups": 0,
        "stopTimeRows": 0,
        "maxDepartureSeconds": 0,
        "unorderedTrips": 0,
        "busRoutes": sum(r["route_type"] == "3" for r in routes.values()),
    }

    def consume(row, final):
        tid, stamp, raw_code, _, pickup = row
        if tid not in selected or pickup not in ("", "0"):
            return
        code = raw_code.upper()
        if code not in candidates and code not in nearby:
            return
        time = clock(stamp)
        audit["maxDepartureSeconds"] = max(audit["maxDepartureSeconds"], time)
        offset, local = divmod(time, DAY)
        mask, rid, operator, line, head = selected[tid]
        days = mask[offset]
        if not days:
            return
        if final:
            discrepancies["terminal"][code] += len(days)
            return
        if code not in candidates:
            record = records.get(code)
            if record is None:
                discrepancies["missing"][code] += len(days)
            elif record["Status"] != "active":
                discrepancies["inactive"][code] += len(days)
            elif record["StopType"] not in ("BCT", "BCS"):
                discrepancies["otherType"][code] += len(days)
            else:
                discrepancies["coordinate"][code] += len(days)
            return
        if code not in nearby:
            raise ValueError(f"GTFS/NaPTAN bounding mismatch {code}")
        used_routes[rid] = [operator, line]
        for day in days:
            bucket = counts[code][day]
            bucket[0] += 1
            if 7 * 3600 <= local < 19 * 3600:
                bucket[1] += 1
                bucket[2 if local < 10 * 3600 else 3 if local < 16 * 3600 else 4] += 1
            route_sets[code][day].add((rid, head))
        if offset:
            audit["afterMidnightPickups"] += len(days)

    def finish(group):
        if not group:
            return
        seq = [int(row[3]) for row in group]
        if len(seq) != len(set(seq)):
            raise ValueError(f"Duplicate GTFS sequence {group[0][0]}")
        if seq != sorted(seq):
            audit["unorderedTrips"] += 1
        ordered = sorted(group, key=lambda row: int(row[3]))
        for i, row in enumerate(ordered):
            consume(row, i == len(ordered) - 1)

    reader = csv.reader(io.TextIOWrapper(feed.open("stop_times.txt"), encoding="utf-8-sig", newline=""))
    header = next(reader)
    fields = [header.index(k) for k in ("trip_id", "departure_time", "stop_id", "stop_sequence", "pickup_type")]
    group = []
    seen = set()
    for row in reader:
        current = tuple(row[j] for j in fields)
        audit["stopTimeRows"] += 1
        if current[0] not in trips or current[2] not in stops or current[4] not in ("", "0", "1", "2", "3"):
            raise ValueError(f"Invalid stop_times reference/type {current}")
        if group and group[0][0] != current[0]:
            finish(group)
            seen.add(group[0][0])
            if current[0] in seen:
                raise ValueError("GTFS rows not grouped by trip")
            group = []
        group.append(current)
    finish(group)
    audit["discrepancies"] = {key: dict(val) for key, val in discrepancies.items()}
    audit["coordinateDifferencesOver50m"] = {
        code: round(math.dist(candidates[code]["xy"], nearby[code]))
        for code in counts
        if math.dist(candidates[code]["xy"], nearby[code]) > 50
    }
    audit["feed"] = info
    return counts, route_sets, used_routes, audit


def nearest(points, candidates, counts, days):
    codes = sorted(candidates)
    xy = np.array([candidates[k]["xy"] for k in codes], dtype=np.int64)
    out = np.full((len(points), days, 4), -1, dtype=np.int64)
    dist = np.empty((len(points), days), dtype=float)
    for day in range(days):
        served = np.array([i for i, k in enumerate(codes) if k in counts and counts[k][day][0] > 0])
        assert len(served) > 0
        daytime = np.array([counts[codes[i]][day][1] for i in served])
        freq = np.flatnonzero(daytime >= 48)
        assert len(freq) > 0
        for start in range(0, len(points), 256):
            chunk = points[start : start + 256]
            rows = np.arange(len(chunk))
            d2 = ((chunk[:, None, :] - xy[served][None, :, :]) ** 2).sum(axis=2)
            closest = np.argmin(d2, axis=1)
            close = d2[rows, closest]
            fdist = d2[:, freq].min(axis=1)
            best = np.where(d2 <= 400**2, daytime, -1).max(axis=1)
            sl = slice(start, start + len(chunk))
            out[sl, day, 0] = served[closest]
            out[sl, day, 1] = np.ceil(np.sqrt(close)).astype(np.int64)
            out[sl, day, 2] = np.ceil(np.sqrt(fdist)).astype(np.int64)
            out[sl, day, 3] = best
            dist[sl, day] = np.sqrt(close)
        if out[:, day, 1].max() >= MARGIN or out[:, day, 2].max() >= MARGIN:
            raise ValueError("Search margin insufficient")
    return codes, out, dist


def summary(out, dist, members):
    data = out[members]
    return {
        "postcodes": len(members),
        "days": [
            [
                round(float(np.median(dist[members, day]))),
                int((data[:, day, 1] <= 400).sum()),
                int((data[:, day, 2] <= 400).sum()),
            ]
            for day in range(data.shape[1])
        ],
    }


def features(path):
    d = json.loads(path.read_text())
    assert d.get("crs", {}).get("properties", {}).get("name") == "EPSG:27700"
    return d["features"]


def main(raw, site, output, auditfile):
    # Only the actual source-geometry rebuild needs this optional dependency.
    from pyproj import Transformer

    for file, expected in HASHES.items():
        with (raw / file).open("rb") as f:
            observed = hashlib.file_digest(f, "sha256").hexdigest()
        assert observed == expected, (file, observed, expected)
    links, positions = links_and_positions(site, raw)
    keys = sorted(positions)
    points = np.array([positions[k] for k in keys], dtype=np.int64)
    bounds = (points.min(axis=0) - MARGIN, points.max(axis=0) + MARGIN)
    convert = Transformer.from_crs("EPSG:4326", "EPSG:27700", always_xy=True)
    records, candidates = stop_records(raw, bounds, convert)
    across = features(raw / "across-rivers.json")
    assert {r["properties"]["LAD26CD"] for r in across} == ACROSS
    opposite_geom = shapely.union_all([shapely.make_valid(shape(r["geometry"])) for r in across])
    ids = np.array(sorted(candidates))
    stop_points = shapely.points([candidates[k]["xy"] for k in ids])
    opposite = set(ids[shapely.covers(opposite_geom, stop_points)])
    with zipfile.ZipFile(raw / "bods-nw.zip") as feed:
        counts, route_sets, route_names, audit = times(feed, candidates, records, bounds, convert, DATES)
    audit["oppositeBankCandidates"] = len(opposite)
    lsoa = features(raw / "borough-lsoa-bng.json")
    assert {r["properties"]["LSOA21CD"] for r in lsoa} == {a for _, a, _ in links.values()} and len(lsoa) == 493
    for name in CITIES:
        geom = shapely.union_all(
            [shapely.make_valid(shape(r["geometry"])) for r in lsoa if r["properties"]["LSOA21NM"].split()[0] == name]
        )
        inside = ids[shapely.covers(geom, stop_points)]
        audit[name] = {
            "mappedActiveStops": len(inside),
            "scheduledStops": [sum(k in counts and counts[k][d][0] > 0 for k in inside) for d in range(3)],
        }
    old = {k: v for k, v in candidates.items() if k.startswith("280")}
    _, old_out, old_dist = nearest(points, old, counts, 3)
    same = {k: v for k, v in candidates.items() if k not in opposite}
    codes, out, dist = nearest(points, same, counts, 3)
    groups = defaultdict(list)
    for i, p in enumerate(keys):
        for code in links[p]:
            groups[code].append(i)
    for name, code in CITIES.items():
        audit[name]["merseysideOnly"] = summary(old_out, old_dist, groups[code])
        audit[name]["regionalSameBank"] = summary(out, dist, groups[code])
    used = sorted({codes[i] for i in out[:, :, 0].flatten()})
    reindex = {k: i for i, k in enumerate(used)}
    routes = sorted({r for k in used for day in route_sets[k] for r, _ in day})
    idx = {r: i for i, r in enumerate(routes)}
    final = {
        "dates": [d.isoformat() for d in DATES],
        "sourceHashes": HASHES,
        "feed": audit["feed"],
        "stops": [
            [
                k,
                candidates[k]["name"],
                candidates[k]["indicator"],
                candidates[k]["locality"],
                candidates[k]["bearing"],
                counts[k],
                [[[idx[r], head] for r, head in sorted(day)] for day in route_sets[k]],
            ]
            for k in used
        ],
        "routes": [route_names[r] for r in routes],
        "postcodes": {p: [[reindex[codes[r[0]]], *map(int, r[1:])] for r in out[i]] for i, p in enumerate(keys)},
        "places": {code: summary(out, dist, members) for code, members in sorted(groups.items())},
    }
    output.write_text(json.dumps(final, separators=(",", ":")), encoding="utf-8")
    auditfile.write_text(json.dumps(audit, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({k: v for k, v in audit.items() if k not in ("discrepancies", "coordinateDifferencesOver50m")}, indent=2))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for k in ("raw", "site", "output", "audit"):
        parser.add_argument(k, type=Path)
    a = parser.parse_args()
    main(a.raw, a.site, a.output, a.audit)
