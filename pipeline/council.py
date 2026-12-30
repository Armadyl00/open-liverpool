"""Write council.js for each borough: every ward's councillors, its MPs, and where its name came up in Parliament.

Every speech in mentions.csv was read first, as most names are also used elsewhere: Vauxhall is a car maker and a part of London, and
Netherton is in Dudley too. hansard.py lists new speeches to check.
"""

import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import build
import shapely
from places import HERE, each
from shapely.geometry import Point, shape

MENTIONS = Path(__file__).with_name("mentions.csv")
CHECKED = ("2016-01-01", "2026-12-30")  # the first and last day of the speeches that were searched

# The names to look for in each ward. A ward with none, such as Church or City Centre North, has a name that is too common
# or that nobody would say. Bootle and Southport are left out because they are also the names of whole constituencies.
NAMES = {
    "Liverpool": {
        "Aigburth": ["Aigburth"],
        "Allerton": ["Allerton"],
        "Anfield": ["Anfield"],
        "Belle Vale": ["Belle Vale", "Netherley"],
        "Broadgreen": ["Broadgreen"],
        "Calderstones": ["Calderstones"],
        "Childwall": ["Childwall"],
        "Clubmoor East": ["Clubmoor"],
        "Clubmoor West": ["Clubmoor"],
        "Croxteth": ["Croxteth"],
        "Croxteth Country Park": ["Croxteth"],
        "Dingle": ["Dingle"],
        "Edge Hill": ["Edge Hill"],
        "Everton East": ["Everton"],
        "Everton North": ["Everton"],
        "Everton West": ["Everton"],
        "Fazakerley East": ["Fazakerley"],
        "Fazakerley North": ["Fazakerley"],
        "Fazakerley West": ["Fazakerley"],
        "Garston": ["Garston"],
        "Gateacre": ["Gateacre"],
        "Grassendale & Cressington": ["Grassendale", "Cressington"],
        "Kensington & Fairfield": ["Kensington"],
        "Kirkdale East": ["Kirkdale"],
        "Kirkdale West": ["Kirkdale"],
        "Knotty Ash & Dovecot Park": ["Knotty Ash", "Dovecot"],
        "Mossley Hill": ["Mossley Hill"],
        "Much Woolton & Hunts Cross": ["Woolton", "Hunts Cross"],
        "Norris Green": ["Norris Green"],
        "Old Swan East": ["Old Swan"],
        "Old Swan West": ["Old Swan"],
        "Orrell Park": ["Orrell Park"],
        "Penny Lane": ["Penny Lane"],
        "Princes Park": ["Princes Park"],
        "Sefton Park": ["Sefton Park"],
        "Smithdown": ["Smithdown"],
        "Speke": ["Speke"],
        "Stoneycroft": ["Stoneycroft"],
        "Toxteth": ["Toxteth"],
        "Tuebrook Breckside Park": ["Tuebrook"],
        "Tuebrook Larkhill": ["Tuebrook"],
        "Vauxhall": ["Vauxhall"],
        "Walton": ["Walton"],
        "Wavertree Garden Suburb": ["Wavertree"],
        "Wavertree Village": ["Wavertree"],
        "West Derby Deysbrook": ["West Derby"],
        "West Derby Leyfield": ["West Derby"],
        "West Derby Muirhead": ["West Derby"],
        "Woolton Village": ["Woolton"],
    },
    "Sefton": {
        "Ainsdale": ["Ainsdale"],
        "Aintree & Maghull South": ["Aintree", "Maghull"],
        "Birkdale": ["Birkdale"],
        "Blundellsands": ["Blundellsands"],
        "Bootle West": ["Seaforth"],
        "Formby East": ["Formby"],
        "Formby West": ["Formby"],
        "Great Crosby": ["Crosby"],
        "Litherland": ["Litherland"],
        "Lydiate & Maghull West": ["Lydiate", "Maghull"],
        "Maghull East": ["Maghull"],
        "Netherton North": ["Netherton"],
        "Netherton South & Orrell": ["Netherton"],
        "Thornton & Hightown": ["Hightown"],
        "Waterloo": ["Waterloo"],
    },
}


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def councillors():
    """Everyone elected in each ward, as listed just after the May elections."""
    found = defaultdict(list)
    for r in rows(build.RAW / "councillors.csv"):
        if r["Council"] == HERE.name:
            found[r["Ward Name"]].append([r["Councillor Name"], r["Party Name"], r["Next Election"][:4]])
    return {ward: sorted(people) for ward, people in found.items()}


def ward_seats():
    """The constituencies with postcodes in each ward, most postcodes first. Edges that only clip a ward don't count."""
    seats = json.loads((build.RAW / "seats.json").read_bytes())["features"]
    shapes = [shape(f["geometry"]) for f in seats]
    tree = shapely.STRtree(shapes)
    found = defaultdict(Counter)
    for r in build.code_point():
        if r[8] == HERE.code and r[1] != "90":
            hit = tree.query(Point(int(r[2]), int(r[3])), predicate="intersects")
            if len(hit):
                found[r[9]][int(hit[0])] += 1
    return [f["properties"] for f in seats], {ward: [i for i, _ in n.most_common()] for ward, n in found.items()}


def link(row):
    title = re.sub(r"[^A-Za-z0-9]", "", row["title"]) or "Debate"
    return f"{row['house']}/{row['date']}/debates/{row['debate']}/{title}#contribution-{row['id']}"


def main():
    core = json.JSONDecoder().raw_decode(text := (build.OUT / "core.js").read_text(encoding="utf-8"), text.index(",") + 1)[0]
    people, (seats, inside) = councillors(), ward_seats()
    names, ours = [w["n"] for w in core["wards"]], NAMES[HERE.name]
    if set(people) != set(names):
        raise SystemExit(f"The councillors' wards don't match the map: {sorted(set(people) ^ set(names))}")
    assert set(ours) <= set(names)
    speeches, at = [], defaultdict(list)
    wanted = {name for some in ours.values() for name in some}
    for r in sorted(rows(MENTIONS), key=lambda r: (r["date"], r["id"], r["name"]), reverse=True):
        if r["name"] in wanted:
            at[r["name"]].append(len(speeches))
            speeches.append([r["date"], r["speaker"], r["title"], r["quote"], link(r)])
    wards = []
    for w in core["wards"]:
        ward = {"people": people[w["n"]], "seats": inside[w["c"]]}
        if w["n"] in ours:
            # One speech can name two places in a ward, such as Lydiate and Maghull. It counts once.
            once = {speeches[i][4]: i for name in ours[w["n"]] for i in at[name]}
            ward |= {"names": ours[w["n"]], "said": sorted(once.values())}
        wards.append(ward)
    used = sorted({i for w in wards for i in w["seats"]})
    for w in wards:
        w["seats"] = [used.index(i) for i in w["seats"]]
    fetched = json.loads((build.RAW / "manifest.json").read_text())["seats.json"]["fetched"]
    data = {
        "checked": CHECKED,
        "seatsDate": fetched,
        "seats": [[seats[i]["PCON24NM"], seats[i].get("mp"), seats[i].get("party")] for i in used],
        "wards": wards,
        "speeches": speeches,
    }
    print(f"council: {build.write(HERE.path + 'council', data) / 1e3:.0f} KB")
    split = [w["n"] for w, more in zip(core["wards"], wards) if len(more["seats"]) > 1]
    print(f"{len(speeches)} mentions, {len(split)} wards in two or more constituencies")


if __name__ == "__main__":
    each(main)
