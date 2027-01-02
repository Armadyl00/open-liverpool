"""Deterministic, source-pinned augmentation without a second regional GTFS parse.

The reviewed stop receipt preserves independently recounted official BODS
records. NaPTAN active-stop data remains unchanged. Re-prove every existing
postcode distance and aggregated median with the original coordinate inputs.
"""

import csv
import hashlib
import json
import math
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from bus_access import CITIES, HASHES, links_and_positions
from pyproj import Transformer


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def groups_for(keys, links):
    groups = defaultdict(list)
    for i, p in enumerate(keys):
        for place in links[p]:
            groups[place].append(i)
    return groups


def aggregates(rows, distances, groups):
    return {
        code: {
            "postcodes": len(indices),
            "days": [
                [
                    round(float(np.median(distances[indices, d]))),
                    int((rows[indices, d, 1] <= 400).sum()),
                    int((rows[indices, d, 2] <= 400).sum()),
                ]
                for d in range(3)
            ],
        }
        for code, indices in sorted(groups.items())
    }


def augment(active_path, audit_path, receipt_path, raw, site):
    receipt = json.loads(receipt_path.read_text())
    if sha(active_path) != receipt["activeAggregateSha256"] or sha(audit_path) != receipt["activeAuditSha256"]:
        raise ValueError("Wrong active-stop aggregate or audit receipt")
    data = json.loads(active_path.read_text())
    audit = json.loads(audit_path.read_text())
    if audit["feed"] != data["feed"] or any(
        audit[name]["regionalSameBank"] != data["places"][code] for name, code in CITIES.items()
    ):
        raise ValueError("Active aggregate does not agree with original audit")
    for code, verified in receipt["stops"].items():
        if audit["discrepancies"][verified["naptanStatus"]][code] != sum(row[0] for row in verified["counts"]):
            raise ValueError(f"Reviewed stop total differs from original discrepancy audit: {code}")
    if (
        data["sourceHashes"] != HASHES
        or data["feed"]["feed_version"] != receipt["feedVersion"]
        or data["dates"] != receipt["dates"]
    ):
        raise ValueError("Source/feed/date mismatch")
    if receipt["bodsSha256"] != HASHES["bods-nw.zip"]:
        raise ValueError("Wrong reviewed feed checksum")
    prefixes = {s[0][:3] for s in data["stops"]} | {s[:3] for s in receipt["stops"]}
    records = {}
    for filename in ["codepo.zip", *(f"naptan-{p}.csv" for p in sorted(prefixes))]:
        if sha(raw / filename) != HASHES[filename]:
            raise ValueError(f"Wrong pinned coordinate source {filename}")
        if filename.endswith(".csv"):
            with (raw / filename).open(encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    key = row["ATCOCode"].upper()
                    if key in records:
                        raise ValueError(f"Duplicate NaPTAN ID {key}")
                    records[key] = row
    links, positions = links_and_positions(site, raw)
    keys = sorted(positions)
    if set(keys) != set(data["postcodes"]):
        raise ValueError("Wrong published postcode membership")
    groups = groups_for(keys, links)
    points = np.array([positions[p] for p in keys], dtype=np.int64)
    rows = np.array([data["postcodes"][p] for p in keys], dtype=np.int64)
    original = rows.copy()
    coordinates = []
    for stop in data["stops"]:
        record = records[stop[0]]
        if record["Status"] != "active" or record["StopType"] not in ("BCT", "BCS"):
            raise ValueError(f"Original nearest-stop status changed: {stop[0]}")
        coordinates.append([int(record["Easting"]), int(record["Northing"])])
    xyz = np.array(coordinates, dtype=np.int64)
    dist_sq = ((points[:, None, :] - xyz[rows[:, :, 0]]) ** 2).sum(axis=2)
    dist = np.sqrt(dist_sq)
    if not np.array_equal(np.ceil(dist).astype(np.int64), rows[:, :, 1]):
        raise ValueError("Original nearest distance does not reproduce")
    previous = aggregates(rows, dist, groups)
    if previous != data["places"]:
        raise ValueError("Original place summary does not reproduce")
    before_stops = [s[:] for s in data["stops"]]
    before_routes = [r[:] for r in data["routes"]]
    convert = Transformer.from_crs("EPSG:4326", "EPSG:27700", always_xy=True)
    changes = []
    for code, verified in sorted(receipt["stops"].items()):
        if code in {s[0] for s in data["stops"]}:
            raise ValueError(f"Reviewed code already in active aggregate {code}")
        source = records.get(code)
        status = source["Status"] if source is not None else "missing"
        if status != verified["naptanStatus"]:
            raise ValueError(f"Reviewed status changed {code}")
        xy = np.array(
            [round(v) for v in convert.transform(float(verified["bodsLon"]), float(verified["bodsLat"]))], dtype=np.int64
        )
        if source is not None:
            nxy = [int(source["Easting"]), int(source["Northing"])]
            if (
                nxy != verified["naptanCoordinate"]
                or source["ModificationDateTime"] != verified["naptanModificationDateTime"]
                or math.dist(nxy, xy) > 20
            ):
                raise ValueError(f"Reviewed NaPTAN coordinate mismatch {code}")
        distance_sq = ((points - xy) ** 2).sum(axis=1)
        distance = np.sqrt(distance_sq)
        stop_index = len(data["stops"])
        routes = []
        for day_routes in verified["routes"]:
            day = []
            for operator, line, head in day_routes:
                indices = [i for i, r in enumerate(data["routes"]) if r == [operator, line]]
                if len(indices) != 1:
                    raise ValueError(f"Ambiguous reviewed route label: {operator} {line}")
                day.append([indices[0], head])
            routes.append(day)
        # Retain BODS-only attribution, no invented NaPTAN direction or locality.
        data["stops"].append(
            [code, verified["name"], "", "", "", verified["counts"], routes, "BODS timetable-listed; NaPTAN " + status]
        )
        for day, counts in enumerate(verified["counts"]):
            total, daytime, *bins = counts
            if total < daytime or daytime != sum(bins) or daytime >= 48:
                raise ValueError("Unexpected reviewed counts/frequency; refresh full calculation")
            if not total:
                continue
            # Compare exact BNG squares before integer rounding; stable ID tie break.
            old_ids = np.array([data["stops"][i][0] for i in rows[:, day, 0]])
            nearest = (distance_sq < dist_sq[:, day]) | ((distance_sq == dist_sq[:, day]) & (code < old_ids))
            best = (distance_sq <= 400**2) & (daytime > rows[:, day, 3])
            changed = nearest | best
            for i in np.flatnonzero(changed):
                prior = rows[i, day].tolist()
                if nearest[i]:
                    rows[i, day, 0] = stop_index
                    rows[i, day, 1] = math.ceil(distance[i])
                    dist_sq[i, day] = distance_sq[i]
                    dist[i, day] = distance[i]
                if best[i]:
                    rows[i, day, 3] = daytime
                changes.append(
                    {
                        "postcode": keys[i],
                        "district": links[keys[i]][0],
                        "area": links[keys[i]][1],
                        "ward": links[keys[i]][2],
                        "date": data["dates"][day],
                        "stop": code,
                        "before": prior,
                        "after": rows[i, day].tolist(),
                    }
                )
        verified["projectedBNG"] = xy.tolist()
    after = aggregates(rows, dist, groups)
    # Both reviewed stops are below the 48 threshold. Their location affects
    # only some nearest-distance rows; validate all 581 summaries and both coverage counts.
    if not np.array_equal(original[:, :, 2], rows[:, :, 2]):
        raise ValueError("Unexpected frequent-stop distance change")
    if any(
        a["postcodes"] != after[k]["postcodes"]
        or any(prior[1:] != latest[1:] for prior, latest in zip(a["days"], after[k]["days"], strict=True))
        for k, a in previous.items()
    ):
        raise ValueError("Unexpected 400m or frequent coverage change")
    if data["stops"][: len(before_stops)] != before_stops or data["routes"] != before_routes:
        raise ValueError("Existing stop/route metadata changed")
    expected = Counter({("2800S64073A", "2027-01-05"): 4, ("2800S64073A", "2027-01-09"): 6})
    observed = Counter((r["stop"], r["date"]) for r in changes if r["before"][0] != r["after"][0])
    if observed != expected:
        raise ValueError(f"Independent nearest-change recount differs: {observed}")
    data["postcodes"] = {p: rows[i].tolist() for i, p in enumerate(keys)}
    data["places"] = after
    data["reviewedTimetableStops"] = receipt["stops"]
    data["reviewedReceiptSha256"] = sha(receipt_path)
    report = {
        "sourceFeed": receipt["feedVersion"],
        "bodsSha256": receipt["bodsSha256"],
        "activeAggregateSha256": receipt["activeAggregateSha256"],
        "reviewedReceiptSha256": sha(receipt_path),
        "exactOriginalDistancesReproduced": len(keys) * 3,
        "exactOriginalPlaceSummaryChecks": len(groups),
        "unchangedCoveragePlaceCount": len(groups),
        "unchangedFrequentDistanceCount": len(keys) * 3,
        "nearestChanges": dict((f"{stop} {day}", n) for (stop, day), n in sorted(observed.items())),
        "changedPostcodeDayRows": len(changes),
        "changes": changes,
        "changedPlaceMedians": {k: {"before": previous[k], "after": after[k]} for k in sorted(groups) if previous[k] != after[k]},
        "boroughs": {name: after[code] for name, code in CITIES.items()},
    }
    return data, report


def main():
    parser = ArgumentParser(description=__doc__)
    for field in ("active", "audit", "receipt", "raw", "site", "output", "report"):
        parser.add_argument(field, type=Path)
    a = parser.parse_args()
    data, report = augment(a.active, a.audit, a.receipt, a.raw, a.site)
    a.output.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    a.report.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
