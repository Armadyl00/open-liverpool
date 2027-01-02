"""Pack the verified bus aggregate into separately lazy-loadable OL.data assets."""

import copy
import hashlib
import json
from argparse import ArgumentParser
from pathlib import Path

from bus_access import AUTHORITIES, BODS, CITIES, CODEPOINT, LSOA, LSOA_QUERY, NAPTAN, WARD, WARD_QUERY, links_and_positions

EXPECTED = "efb4c3bc70a1739eff4c8cdc9e490ced91cc729a94a3bdb22f6e946dffe44e5b"


def pack(data, links):
    if set(data["postcodes"]) != set(links):
        raise ValueError("Bus asset postcode coverage differs from current published search index")
    if set(data["places"]) != {field for row in links.values() for field in row}:
        raise ValueError("Bus asset place coverage differs from current published search index")
    summary = {
        key: data[key] for key in ("dates", "feed", "sourceHashes", "reviewedReceiptSha256", "reviewedTimetableStops", "places")
    }
    summary["sourceLinks"] = {
        "timetables": BODS,
        "stops": [NAPTAN.format(code) for code in AUTHORITIES],
        "postcodes": CODEPOINT,
        "oppositeBankWards": {"url": WARD, "query": WARD_QUERY},
        "lsoa": {"url": LSOA, "query": LSOA_QUERY},
        "journeyPlanner": "https://jp.merseytravel.gov.uk/",
        "localTimetables": "https://www.merseytravel.gov.uk/timetables/",
    }
    assets = {"bus-summary": summary}
    for prefix, district in [("", CITIES["Liverpool"]), ("sefton/", CITIES["Sefton"])]:
        postcodes = {code: rows for code, rows in data["postcodes"].items() if links[code][0] == district}
        stop_ids = sorted({row[0] for rows in postcodes.values() for row in rows})
        stop_idx = {old: new for new, old in enumerate(stop_ids)}
        route_ids = sorted({route for stop in stop_ids for day in data["stops"][stop][6] for route, _ in day})
        route_idx = {old: new for new, old in enumerate(route_ids)}
        stops = []
        for i in stop_ids:
            stop = copy.deepcopy(data["stops"][i])
            stop[6] = [[[route_idx[r], head] for r, head in day] for day in stop[6]]
            stops.append(stop)
        assets[prefix + "bus-postcodes"] = {
            "dates": data["dates"],
            "feedVersion": data["feed"]["feed_version"],
            "postcodes": {code: [[stop_idx[row[0]], *row[1:]] for row in rows] for code, rows in postcodes.items()},
            "stops": stops,
            "routes": [data["routes"][i] for i in route_ids],
        }
    # Independently decode each remapped row; all selected stops and route
    # identities must match the verified source-derived aggregate, not only totals.
    for name, shard in assets.items():
        if not name.endswith("bus-postcodes"):
            continue
        for code, rows in shard["postcodes"].items():
            for day, row in enumerate(rows):
                old = data["postcodes"][code][day]
                assert row[1:] == old[1:]
                first, second = shard["stops"][row[0]], data["stops"][old[0]]
                assert first[:6] == second[:6] and first[7:] == second[7:]
                assert [[(shard["routes"][rid], head) for rid, head in route_day] for route_day in first[6]] == [
                    [(data["routes"][rid], head) for rid, head in route_day] for route_day in second[6]
                ]
    return assets


def write_assets(assets, destination):
    for name, data in assets.items():
        path = destination / (name + ".js")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'OL.data("{name}",{json.dumps(data, separators=(",", ":"))});\n', encoding="utf-8")


def main():
    parser = ArgumentParser(description=__doc__)
    for k in ("aggregate", "raw", "site", "destination"):
        parser.add_argument(k, type=Path)
    a = parser.parse_args()
    if hashlib.sha256(a.aggregate.read_bytes()).hexdigest() != EXPECTED:
        raise ValueError("Wrong final source-derived bus aggregate")
    data = json.loads(a.aggregate.read_text())
    links, _ = links_and_positions(a.site, a.raw)
    write_assets(pack(data, links), a.destination)


if __name__ == "__main__":
    main()
