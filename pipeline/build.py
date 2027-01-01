"""Turn the files in raw/ into the small data files the site loads.

It runs once for each borough in places.py.

Geometry is stored as whole web-map pixels at zoom 18 (about 36 cm), measured from ORIGIN, which every borough shares.
"""

import csv
import io
import json
import math
import posixpath
import re
import statistics
import struct
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import osmium
import output_areas
import periods
import shapely
from places import HERE, each
from shapely import STRtree
from shapely.geometry import LineString, Point, Polygon, box, shape
from shapely.ops import linemerge, unary_union

ROOT = Path(__file__).resolve().parent.parent
RAW, DATA = ROOT / "raw", ROOT / "site" / "data"
OUT = DATA / HERE.path
CITY = HERE.code
SIZE = 256 * 2**18
METRE = 1 / (2 * math.pi * 6378137 * math.cos(math.radians(53.4)) / SIZE)  # pixels in one metre
MEASURES = ["people", "decile", "nocar", "private", "social", "owned", "fuel", "crowded"]


def project(lon, lat):
    s = math.sin(math.radians(lat))
    return (lon + 180) / 360 * SIZE, (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * SIZE


ORIGIN = tuple(int(v) for v in project(-3.03, 53.49))


def local(lon, lat):
    x, y = project(lon, lat)
    return x - ORIGIN[0], y - ORIGIN[1]


def to_local(geometry):
    return shapely.transform(geometry, lambda a: [local(x, y) for x, y in a])


# ---------- compact geometry ----------
B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


def vlq(n):
    n = -n * 2 + 1 if n < 0 else n * 2
    out = ""
    while True:
        digit, n = n & 31, n >> 5
        out += B64[digit | 32 if n else digit]
        if not n:
            return out


def encode(lines):
    """Lines are separated by a space. Each starts from the last point of the one before."""
    parts, px, py = [], 0, 0
    for line in lines:
        s, last = "", None
        for x, y in line:
            x, y = round(x), round(y)
            if (x, y) == last:
                continue
            s += vlq(x - px) + vlq(y - py)
            px, py = last = x, y
        parts.append(s)
    return " ".join(parts)


def rings(g):
    if g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [r.coords[:-1] for r in (g.exterior, *g.interiors)]
    return [r for part in getattr(g, "geoms", []) if "Polygon" in part.geom_type for r in rings(part)]


def paths(g):
    if g.is_empty:
        return []
    if g.geom_type == "LineString":
        return [g.coords]
    return [r for part in getattr(g, "geoms", []) if "Line" in part.geom_type for r in paths(part)]


# ---------- tables ----------
def worksheet_part(z, title):
    """Follow the workbook relationship. Tab order and physical file names are independent."""
    sheets = ET.fromstring(z.read("xl/workbook.xml")).findall(".//{*}sheet")
    matches = [s for s in sheets if s.get("name") == title]
    if len(matches) != 1:
        raise ValueError(f"Expected one worksheet named {title!r}")
    rel_id = next((v for k, v in matches[0].items() if k.endswith("}id")), None)
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    links = [rel for rel in rels if rel_id and rel.get("Id") == rel_id]
    if (
        len(links) != 1
        or not links[0].get("Type", "").endswith("/worksheet")
        or links[0].get("TargetMode", "Internal") != "Internal"
    ):
        raise ValueError(f"Invalid worksheet relationship for {title!r}")
    part = posixpath.normpath(posixpath.join("xl", links[0].get("Target", ""))).lstrip("/")
    if part not in z.namelist():
        raise ValueError(f"Missing worksheet part for {title!r}: {part}")
    return part


def energy_sheet(path):
    """The intended DESNZ release must be the latest year tab in the actual workbook."""
    kind = path.name.split("_", 1)[0]
    intended = periods.NOW["energy"][kind]
    with zipfile.ZipFile(path) as z:
        tabs = ET.fromstring(z.read("xl/workbook.xml")).findall(".//{*}sheet")
        years = [int(s.get("name")) for s in tabs if re.fullmatch(r"20\d{2}", s.get("name", ""))]
    if not years or max(years) != intended:
        raise ValueError(f"{path.name}: expected latest energy year {intended}, found {max(years, default=None)}")
    return str(intended)


def sheet(path, title, *, with_formats=False):
    with zipfile.ZipFile(path) as z:
        part = worksheet_part(z, title)
        text = []
        if "xl/sharedStrings.xml" in z.namelist():
            text = [
                "".join(t.text or "" for t in s.iter() if t.tag.endswith("}t"))
                for s in ET.fromstring(z.read("xl/sharedStrings.xml"))
            ]
        root = ET.fromstring(z.read(part))
        style_formats = []
        if with_formats and "xl/styles.xml" in z.namelist():
            styles = ET.fromstring(z.read("xl/styles.xml"))
            custom = {f.get("numFmtId"): f.get("formatCode", "") for f in styles.findall("./{*}numFmts/{*}numFmt")}
            style_formats = [custom.get(f.get("numFmtId"), "") for f in styles.findall("./{*}cellXfs/{*}xf")]
    for row in root.findall(".//{*}row"):
        cells, formats = {}, {}
        for c in row.findall("{*}c"):
            v = c.findtext("{*}v")
            if c.get("t") == "inlineStr":
                v = "".join(t.text or "" for t in c.iter() if t.tag.endswith("}t"))
            if v is not None:
                column = re.sub(r"\d", "", c.get("r"))
                cells[column] = text[int(v)] if c.get("t") == "s" else v
                if with_formats:
                    style = int(c.get("s", "0"))
                    if style < 0 or style >= max(1, len(style_formats)):
                        raise ValueError(f"Invalid worksheet number format style: {style}")
                    formats[column] = style_formats[style] if style_formats else ""
        yield (cells, formats) if with_formats else cells


def table(path, title, key, required=(), *, with_formats=False):
    """Rows as dictionaries. Distinguish a named, empty table from a missing header."""
    header = None
    for record in sheet(path, title, with_formats=with_formats):
        cells, formats = record if with_formats else (record, {})
        if header is None:
            if any(str(v).startswith(key) for v in cells.values()):
                header = cells
                missing = set(required) - {" ".join(v.split()) for v in header.values()}
                if missing:
                    raise ValueError(f"Worksheet {title!r} lacks columns {sorted(missing)}")
        else:
            row = {header[c]: v for c, v in cells.items() if c in header}
            yield (row, {header[c]: v for c, v in formats.items() if c in header}) if with_formats else row
    if header is None:
        raise ValueError(f"Worksheet {title!r} lacks header {key!r}")


def positive_energy(value):
    """DESNZ excludes zero or missing consumption from its medians and meter counts."""
    try:
        n = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"Invalid energy value: {value!r}") from error
    if not math.isfinite(n) or n <= 0:
        raise ValueError(f"Invalid energy value: {value!r}")
    return n


def energy_area(row):
    """A published blank pair is unavailable, not zero use or zero gas connections."""
    count, median = row.get("Number of meters"), row.get("Median consumption (kWh per meter)")
    if count in (None, "") and median in (None, ""):
        return None
    meters = int(positive_energy(count))
    if meters != float(count):
        raise ValueError(f"Invalid energy meter count: {count!r}")
    return [round(positive_energy(median)), meters]


def regional_bill(path, title, column, region="Merseyside & North Wales"):
    """The DESNZ p marker is an Excel literal on the year (whole row) or individual cell."""
    bills = {}
    for row, formats in table(path, title, "Year", ("Year", "Region", column), with_formats=True):
        if row.get("Region") != region:
            continue
        year = int(row["Year"])
        if year in bills:
            raise ValueError(f"Duplicate regional bill for {year}")
        provisional = any(re.search(r'\\p|"\s*p\s*"', formats.get(key, ""), re.I) for key in ("Year", column))
        bills[year] = (round(positive_energy(row.get(column))), provisional)
    if not bills:
        raise ValueError("Missing regional bill coverage")
    year = max(bills)
    return year, *bills[year]


def census(name, level="lsoa"):
    with zipfile.ZipFile(RAW / f"{name}.zip") as z, z.open(f"census2021-{name}-{level}.csv") as f:
        return {r["geography code"]: r for r in csv.DictReader(io.TextIOWrapper(f, "utf-8-sig"))}


def output_wards():
    with (RAW / "oa_wards.csv").open(encoding="utf-8") as f:
        return {r["oa"]: r["ward"] for r in csv.DictReader(f)}


def main_wards():
    """The ward with most of each small area's Census households. The ward covering most land can have none of its homes."""
    households = census("ts045", "oa")
    total = column(next(iter(households.values())), "Total: All households")
    homes = defaultdict(Counter)
    for oa, (lsoa, ward, _) in output_areas.geography(RAW).items():
        homes[lsoa][ward] += int(households[oa][total])
    return {area: max(sorted(found), key=found.get) for area, found in homes.items()}


def ward_census(name):
    """Aggregate Census counts before dividing. ONS assigns each output area to one ward."""
    mapping = output_wards()
    totals = defaultdict(Counter)
    seen = set()
    with zipfile.ZipFile(RAW / f"{name}.zip") as z, z.open(f"census2021-{name}-oa.csv") as f:
        reader = csv.reader(io.TextIOWrapper(f, "utf-8-sig"))
        header = next(reader)
        index = header.index("geography code")
        numeric = [(i, k) for i, k in enumerate(header) if k not in ("date", "geography", "geography code")]
        for row in reader:
            code = row[index]
            if code not in mapping:
                continue
            if code in seen:
                raise ValueError(f"Duplicate {name} output area {code}")
            seen.add(code)
            totals[mapping[code]].update({k: int(row[i]) for i, k in numeric})
    if seen != mapping.keys():
        raise ValueError(f"{name} is missing {len(mapping.keys() - seen)} output areas")
    return dict(totals)


def column(row, *words):
    """Find one column by its exact ending, so a changed file stops the build."""
    found = [k for k in row if k.split(";")[0].strip().endswith(words)]
    assert len(found) == 1, (words, found)
    return found[0]


def counts():
    ts = {n: (census(n) | ward_census(n), census(n, "ltla")[CITY]) for n in ("ts001", "ts045", "ts052", "ts054")}
    c = {
        "people": ("ts001", [column(ts["ts001"][1], "Residence type: Total")]),
        "homes": ("ts045", [column(ts["ts045"][1], "Total: All households")]),
        "nocar": ("ts045", [column(ts["ts045"][1], "No cars or vans in household")]),
        "bed_homes": ("ts052", [column(ts["ts052"][1], "Total: All households")]),
        "crowded": (
            "ts052",
            [
                column(ts["ts052"][1], "Occupancy rating of bedrooms: -1"),
                column(ts["ts052"][1], "Occupancy rating of bedrooms: -2 or less"),
            ],
        ),
        "ten_homes": ("ts054", [column(ts["ts054"][1], "Total: All households")]),
        "owned": ("ts054", [column(ts["ts054"][1], "Tenure of household: Owned")]),
        "social": ("ts054", [column(ts["ts054"][1], "Tenure of household: Social rented")]),
        "private": ("ts054", [column(ts["ts054"][1], "Tenure of household: Private rented")]),
    }

    def read(code=None):
        return {k: sum(int((ts[t][0][code] if code else ts[t][1])[col]) for col in cols) for k, (t, cols) in c.items()}

    return read


def shares(n):
    pct = lambda a, b: round(100 * n[a] / n[b], 1)
    return [
        n["people"],
        n.get("decile"),
        pct("nocar", "homes"),
        pct("private", "ten_homes"),
        pct("social", "ten_homes"),
        pct("owned", "ten_homes"),
        pct("fuel_poor", "fuel_homes") if "fuel_homes" in n else None,  # not published for wards
        pct("crowded", "bed_homes"),
    ]


# ---------- house ages and sold prices ----------
ERAS = [
    ("bp_pre_1900",),
    ("bp_1900_1918", "bp_1919_1929"),
    ("bp_1930_1939", "bp_1945_1954", "bp_1955_1964"),
    ("bp_1965_1972", "bp_1973_1982", "bp_1983_1992", "bp_1993_1999"),
]  # everything later is the fifth group
NOW, THEN = periods.SALES, periods.SALES_BEFORE


def voa_count(value):
    if value == "[c]":
        return None
    if not value.isdecimal():
        raise ValueError(f"Unexpected VOA count {value!r}")
    return int(value)


def age_profile(row):
    """Keep the published subtotal and suppression status for each period separately."""
    later = ["bp_2000_2008", *(f"bp_{y}" for y in range(2009, 2027))]
    expected = set().union(*ERAS, later, {"bp_unkw"})
    if {k for k in row if k.startswith("bp_")} != expected:
        raise ValueError("Unexpected VOA building periods")
    counts, suppressed = [], []
    for era in [*ERAS, later]:
        cells = [voa_count(row[k]) for k in era]
        published = [v for v in cells if v is not None]
        counts.append(sum(published) if published else None)
        suppressed.append(cells.count(None))
    known = sum(v for v in counts if v is not None)
    shares = [
        100 * v / known if known and v is not None and (v or not hidden) else None
        for v, hidden in zip(counts, suppressed, strict=True)
    ]
    return dict(
        counts=counts,
        suppressed=suppressed,
        known=known,
        unknown=voa_count(row["bp_unkw"]),
        total=int(row["all_properties"]),
        shares=shares,
        icons=in_hundred([v or 0 for v in counts]) if known else [],
    )


def house_ages(codes):
    out = {}
    with zipfile.ZipFile(RAW / "built.zip") as z:
        name = next(n for n in z.namelist() if n.endswith("2026_03_31.csv"))
        for r in csv.DictReader(io.TextIOWrapper(z.open(name), "utf-8-sig")):
            if r["band"] == "All" and (r["ecode"] == CITY or r["ecode"] in codes):
                if r["ecode"] in out:
                    raise ValueError(f"Duplicate VOA age row for {r['ecode']}")
                out[r["ecode"]] = age_profile(r)
    assert len(out) == len(codes) + 1
    return out


def in_hundred(counts):
    """Whole numbers that add up to 100."""
    exact = [100 * c / sum(counts) for c in counts]
    out = [math.floor(e) for e in exact]
    for i in sorted(range(len(out)), key=lambda i: out[i] - exact[i])[: 100 - sum(out)]:
        out[i] += 1
    return out


def rows(name):
    """A table in raw/. Where it says which council each row is in, only this borough's."""
    with (RAW / name).open(encoding="utf-8") as f:
        yield from (r for r in csv.DictReader(f) if r.get("council", r.get("Local authority", HERE.name)) == HERE.name)


def features(name, key="LSOA21NM"):
    """This borough's shapes from a boundary file: small areas by their name, wards by their council."""
    found = json.loads((RAW / name).read_text())["features"]
    if key == "LAD26CD":
        return [f for f in found if f["properties"][key] == CITY]
    return [f for f in found if f["properties"][key].startswith(f"{HERE.name} ")]


def sold(pcs):
    """Standard sales of single homes, as (area, latest three years?, type, price, ward code)."""
    out = []
    for r in rows("sales.csv"):
        area, ward = pcs.get(r["postcode"].replace(" ", ""), (None, None))  # a few postcodes have no known location
        now = NOW[0] <= r["date"] < NOW[1]
        if r["category"] == "A" and r["type"] in "DSTF" and (now or THEN[0] <= r["date"] < THEN[1]):
            out.append((area, now, r["type"], int(r["price"]), ward))
    return out


def median_price(prices):
    """One sale gives its recorded price. Only an empty set has no price."""
    return round(statistics.median(prices)) if prices else None


def typical(sales):
    """[middle price now, sales now, middle price ten years before, sales then, {type: [price, sales]}]"""
    now, then = [s for s in sales if s[1]], [s for s in sales if not s[1]]
    kinds = {k: [s[3] for s in now if s[2] == k] for k in "TSDF"}
    return [
        median_price([s[3] for s in now]),
        len(now),
        median_price([s[3] for s in then]),
        len(then),
        {k: [median_price(v), len(v)] for k, v in kinds.items()},
    ]


# ---------- OpenStreetMap ----------
MAIN = {"motorway", "trunk", "primary", "secondary", "motorway_link", "trunk_link", "primary_link", "secondary_link"}
MID = {"tertiary", "tertiary_link"}
MINOR = {"residential", "unclassified", "living_street", "pedestrian"}
HOMES = {"house", "residential", "semidetached_house", "detached", "terrace", "apartments", "bungalow"}
NOT_HOMES = ("shop", "amenity", "office", "industrial", "tourism", "leisure", "craft", "healthcare", "name")


def long_and_narrow(g):
    """An unlabelled building shaped like a house or terrace. This is a guess, and docs/figures.md says so."""
    c = list(g.minimum_rotated_rectangle.exterior.coords)
    a, b = sorted(math.dist(c[i], c[i + 1]) / METRE for i in (0, 1))
    area = g.area / METRE**2
    return area > 28 and a < 17 and area / (a * b) > 0.6


def shapefile(name, x0, y0, x1, y1):
    """Outlines from an Ordnance Survey shapefile, in British National Grid metres."""
    # Each file covers a 100 km square. The two meet along northing 400,000.
    if y0 < 400000 < y1:
        return shapefile(name, x0, y0, x1, 399999.999) + shapefile(name, x0, 400000, x1, y1)
    square = "SJ" if y1 < 400000 else "SD"
    with zipfile.ZipFile(RAW / f"buildings_{square}.zip") as z:
        d = z.read(next(n for n in z.namelist() if n.endswith(f"/{square}_{name}.shp")))
    at, out = 100, []
    while at < len(d):
        r = at + 8
        at = r + 2 * struct.unpack(">i", d[at + 4 : r])[0]
        if struct.unpack("<i", d[r : r + 4])[0] % 10 != 5:
            continue
        a, b, c, e = struct.unpack("<4d", d[r + 4 : r + 36])
        if c < x0 or a > x1 or e < y0 or b > y1:
            continue
        parts, points = struct.unpack("<2i", d[r + 36 : r + 44])
        first = [*struct.unpack(f"<{parts}i", d[r + 44 : r + 44 + 4 * parts]), points]
        xy = np.frombuffer(d, "<f8", 2 * points, r + 44 + 4 * parts).reshape(-1, 2)
        out.append(shapely.make_valid(Polygon(xy[: first[1]])))
    return out


def grid_to_local(wgs84, bng):
    """Learn the change from National Grid to map pixels from the area outlines, which come in both. Good to 10 cm."""
    pairs = [(shapely.get_coordinates(a), shapely.get_coordinates(b)) for a, b in zip(wgs84, bng)]
    pairs = [(a, b) for a, b in pairs if len(a) == len(b)]
    there, here = np.vstack([a for a, _ in pairs]), np.vstack([b for _, b in pairs])
    middle = here.mean(0)
    terms = lambda p: (lambda x, y: np.column_stack([np.ones_like(x), x, y, x * x, x * y, y * y]))(*((p - middle) / 1e4).T)
    fit = np.linalg.lstsq(terms(here), there, rcond=None)[0]
    assert np.abs(terms(here) @ fit - there).max() < 0.5 * METRE
    return lambda p: terms(p) @ fit


def missing_homes(bounds, convert, buildings, workplaces):
    """OpenStreetMap lacks many homes here. Fill the gaps with Ordnance Survey buildings about as deep as a house."""
    skip = STRtree(shapefile("ImportantBuilding", *bounds) + shapefile("FunctionalSite", *bounds))
    known, work, found = STRtree(buildings), STRtree(workplaces), []
    for g in shapefile("Building", *bounds):
        if g.geom_type != "Polygon" or not (35 < g.area < 2500 and 2.2 < 2 * g.area / g.length < 6.5):
            continue
        if len(skip.query(g.representative_point(), predicate="intersects")):
            continue
        g = shapely.transform(g, convert).buffer(0)
        if len(work.query(g.representative_point(), predicate="intersects")):
            continue
        if sum(g.intersection(buildings[i]).area for i in known.query(g)) < 0.15 * g.area:
            found.append(g)
    return found


def read_osm(view):
    roads, green, water, homes, places, marks, buildings, workplaces = ([] for _ in range(8))
    wkb = osmium.geom.WKBFactory()
    x0, y0, x1, y1 = view.bounds
    inside = lambda p: x0 <= p[0] <= x1 and y0 <= p[1] <= y1
    for o in osmium.FileProcessor(str(RAW / "merseyside.osm.pbf")).with_locations().with_areas():
        t = o.tags
        name = t.get("name")
        if o.is_node():
            if name and (t.get("place") in ("quarter", *HERE.labels) or t.get("railway") == "station"):
                p = local(o.lon, o.lat)
                if inside(p):
                    (places if t.get("place") else marks).append((name, t.get("place") or "station", *p))
        elif o.is_way() and "highway" in t:
            h = t["highway"]
            kind = 0 if h in MAIN else 1 if h in MID else 2 if h in MINOR else None
            if kind is None or t.get("area") == "yes" or len(o.nodes) < 2:
                continue
            pts = [local(n.lon, n.lat) for n in o.nodes if n.location.valid()]
            if len(pts) > 1 and any(map(inside, pts)):
                roads.append((name, kind, LineString(pts)))
        elif o.is_area():
            b, le, lu = t.get("building"), t.get("leisure"), t.get("landuse")
            is_green = le in ("park", "golf_course", "nature_reserve", "recreation_ground") or lu in (
                "cemetery",
                "recreation_ground",
                "allotments",
            )
            is_water = t.get("natural") == "water"
            is_home = b in HOMES or (b == "yes" and not any(k in t for k in NOT_HOMES))
            mark = (
                "stadium"
                if le == "stadium" and name and "Stand" not in name
                else "hospital"
                if t.get("amenity") == "hospital" and "Hospital" in (name or "")
                else "cathedral"
                if name and "Cathedral" in name and t.get("amenity") == "place_of_worship"
                else None
            )
            is_work = (
                lu in ("industrial", "retail", "commercial", "railway")
                or le == "stadium"
                or t.get("amenity") in ("school", "college", "university", "hospital")
            )
            if not (is_green or is_water or b or is_work or mark):
                continue
            try:
                g = to_local(shapely.from_wkb(wkb.create_multipolygon(o)))
            except RuntimeError:
                continue
            if not g.intersects(view):
                continue
            g = g.buffer(0)
            if is_green:
                green.append((name, g))
            if is_water:
                water.append(g)
            if b:
                buildings.append(g)
            if is_work:
                workplaces.append(g)
            if is_home:
                homes += [p for p in getattr(g, "geoms", [g]) if b != "yes" or long_and_narrow(p)]
            if mark and name:
                c = g.representative_point()
                marks.append((name, mark, c.x, c.y))
    return roads, green, water, homes, places, marks, buildings, workplaces


# ---------- streets ----------
def build_streets(roads, city, areas):
    """Group road pieces into streets. The same name in two parts of the city gives two streets."""
    named = defaultdict(list)
    for name, kind, line in roads:
        if name and line.intersects(city):
            named[name].append((kind, line))
    tree, near = STRtree(areas), [a.buffer(10 * METRE) for a in areas]
    streets = []
    for name, parts in named.items():
        blob = unary_union([p.buffer(75 * METRE) for _, p in parts])
        for group in getattr(blob, "geoms", [blob]):
            mine = [(k, p) for k, p in parts if group.contains(p)]
            line = unary_union([p for _, p in mine])
            inside = line.intersection(city)
            if inside.length < 15 * METRE:
                continue
            touch = {}
            for i in tree.query(line.buffer(10 * METRE)):
                length = line.intersection(near[i]).length
                if length > max(25 * METRE, 0.08 * inside.length):
                    touch[int(i)] = (length, line.intersection(areas[i]).length)
            if not touch:
                i = int(tree.nearest(inside.representative_point()))
                touch = {i: (1, 1)}
            order = sorted(touch, key=lambda i: -(touch[i][0] + touch[i][1]))
            streets.append(
                {
                    "name": name,
                    "kind": min(k for k, _ in mine),
                    "line": line,
                    "length": inside.length,
                    "areas": order,
                    "touch": touch,
                }
            )
    return sorted(streets, key=lambda s: (s["name"], -s["length"]))


def name_areas(streets, total):
    """Give each area the street that belongs to it most, using every street name once."""
    options = []
    for s in streets:
        for i, (_, own) in s["touch"].items():
            if own > 40 * METRE:
                weight = {0: 0.25, 1: 0.6, 2: 1}[s["kind"]]
                options.append((weight * own * (own / s["length"]) ** 0.7, i, s["name"]))
    names, used = {}, set()
    for _, i, name in sorted(options, reverse=True):
        if i not in names and name not in used:
            names[i] = name
            used.add(name)
    assert len(names) == total, f"{total - len(names)} areas have no street name"
    return names


def street_labels(streets, names):
    """Places along each street that are straight enough to hold its name."""
    out = []
    for s in streets:
        line = s["line"]
        line = linemerge(line) if line.geom_type == "MultiLineString" else line
        for part in sorted(getattr(line, "geoms", [line]), key=lambda p: -p.length):
            if part.length < 45 * METRE:
                continue
            n = max(1, round(part.length / (260 * METRE)))
            for k in range(n):
                at = part.length * (k + 0.5) / n
                reach = min(at, part.length - at, 110 * METRE)
                while reach > 20 * METRE:
                    a, b = part.interpolate(at - reach), part.interpolate(at + reach)
                    if a.distance(b) > 0.985 * 2 * reach:
                        break
                    reach *= 0.8
                else:
                    continue
                angle = math.degrees(math.atan2(b.y - a.y, b.x - a.x))
                angle = angle - 180 if angle > 90 else angle + 180 if angle < -90 else angle
                mid = part.interpolate(at)
                out.append([names[s["name"]], s["kind"], round(mid.x), round(mid.y), round(angle), round(2 * reach)])
    return sorted(out, key=lambda l: (l[1], -l[5]))


def code_point():
    """Rows of the postcode files that cover this borough."""
    with zipfile.ZipFile(RAW / "codepo.zip") as z:
        for letters in HERE.postcodes:
            yield from csv.reader(io.TextIOWrapper(z.open(f"Data/CSV/{letters}.csv"), "utf-8"))


def postcodes(shapes_bng):
    tree = STRtree(shapes_bng)
    found = {}
    for r in code_point():
        if r[8] != CITY or r[1] == "90":  # 90 means the source has no location
            continue
        hit = tree.query(Point(int(r[2]), int(r[3])), predicate="intersects")
        i = int(hit[0]) if len(hit) else int(tree.nearest(Point(int(r[2]), int(r[3]))))
        found[r[0].replace(" ", "")] = (i, r[9])  # r[9] is the official ward code
    return found


def postcode_points():
    """The National Grid position of the middle of each postcode in the borough."""
    return {r[0].replace(" ", ""): (int(r[2]), int(r[3])) for r in code_point() if r[8] == CITY and r[1] != "90"}


def write(name, value, folder=DATA):
    """Save a data file under the name the site asks for, such as core or sefton/core."""
    path = folder / f"{name}.js"
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    path.write_text(f'OL.data("{name}",{body});\n', encoding="utf-8")
    return len(body)


def main():
    ward_shapes = features("wards.json", "LAD26CD")
    wards = {f["properties"]["WD26NM"]: to_local(shape(f["geometry"])).buffer(0) for f in ward_shapes}
    ward_code = {f["properties"]["WD26NM"]: f["properties"]["WD26CD"] for f in ward_shapes}
    land = unary_union(list(wards.values()))
    raw = {f["properties"]["LSOA21CD"]: to_local(shape(f["geometry"])) for f in features("lsoa_wgs84.json")}
    codes = sorted(raw)
    assert (len(codes), len(wards)) == (HERE.areas, HERE.wards)
    full = [raw[c].intersection(land.buffer(1)).buffer(0) for c in codes]
    bng = {f["properties"]["LSOA21CD"]: shape(f["geometry"]).buffer(0) for f in features("lsoa_bng.json")}

    # figures
    read = counts()
    imd = {r["LSOA code (2021)"]: r for r in table(RAW / "imd.xlsx", "IMD25", "LSOA code")}
    decile_col = next(k for k in next(iter(imd.values())) if "Decile" in k)
    fuel = {r["LSOA Code"]: r for r in table(RAW / "fuel.xlsx", "Table 4", "LSOA Code") if r.get("LSOA Code") in raw}
    assert set(codes) <= set(imd) and set(codes) == set(fuel)
    n = {}
    for c in codes:
        n[c] = read(c) | {
            "decile": int(imd[c][decile_col]),
            "fuel_homes": int(fuel[c]["Number of households"]),
            "fuel_poor": int(fuel[c]["Number of households in fuel poverty"]),
        }
    everyone = {k: sum(n[c][k] for c in codes) for k in n[codes[0]] if k != "decile"}
    city_figures = shares(read() | {k: everyone[k] for k in ("fuel_homes", "fuel_poor")})

    # map
    city = unary_union(full)
    view = box(*city.buffer(900 * METRE).bounds)
    roads, green, water, homes, places, marks, buildings, workplaces = read_osm(view)
    from_osm = len(homes)
    outlines = [bng[c] for c in codes]
    homes += missing_homes(
        shapely.total_bounds(outlines), grid_to_local([raw[c] for c in codes], outlines), buildings, workplaces
    )
    print(from_osm, "homes from OpenStreetMap,", len(homes) - from_osm, "from Ordnance Survey")
    streets = build_streets(roads, city, full)
    area_name = name_areas(streets, len(codes))
    names = {name: i for i, name in enumerate(sorted({s["name"] for s in streets}))}
    in_city = [
        (p[0], p[2], p[3]) for p in places if city.contains(Point(p[2], p[3])) and (p[1] in HERE.labels or p[0] == "City Centre")
    ]
    pcs = postcodes([bng[c] for c in codes])
    ages, sales = house_ages(codes), sold(pcs)
    outcode = defaultdict(Counter)
    for p, (i, _) in pcs.items():
        if not (p[0] == "L" and int(p[1:-3]) >= 67):  # L67 and up belong to large organisations, not places
            outcode[i][p[:-3]] += 1

    simple = shapely.coverage_simplify(full, 7)
    main_ward, ward_name = main_wards(), {code: name for name, code in ward_code.items()}
    ward_of = [ward_name[main_ward[c]] for c in codes]
    ward_names = sorted(wards)
    ward_shape = shapely.coverage_simplify(
        [wards[w] for w in ward_names], 12
    )  # Use full outlines for joins before simplifying for the screen.

    ward_index = {ward_code[w]: k for k, w in enumerate(ward_names)}
    area_rows = []
    for i, c in enumerate(codes):
        area_rows.append(
            {
                "c": c,
                "n": area_name[i],
                "w": ward_names.index(ward_of[i]),
                "pc": " and ".join(p for p, count in outcode[i].most_common(2) if count >= 0.1 * outcode[i].total()),
                "v": shares(n[c]),
                "age": ages[c],
                "sold": typical([s for s in sales if s[0] == i]),
                "g": encode(rings(simple[i])),
            }
        )
    ward_rows = []
    for k, w in enumerate(ward_names):
        ward_rows.append(
            {
                "c": ward_code[w],
                "n": w,
                "v": shares(read(ward_code[w])),
                "sold": typical([s for s in sales if s[4] == ward_code[w]]),
                "g": encode(rings(ward_shape[k])),
            }
        )

    around = [f for code in HERE.beside for f in json.loads((RAW / f"land_{code}.json").read_text())["features"]]
    other = unary_union([to_local(shape(f["geometry"])).buffer(2) for f in around])
    wide = box(*city.buffer(HERE.margin * METRE).bounds)
    all_land = unary_union([other, land.buffer(3)]).buffer(12 * METRE).buffer(-12 * METRE).intersection(wide).simplify(12)
    parks = unary_union([g for _, g in green]).intersection(view)
    parks = unary_union([g for g in getattr(parks, "geoms", [parks]) if g.area > 1500 * METRE**2]).simplify(5)
    lakes = unary_union([g for g in water if g.area > 1500 * METRE**2]).intersection(land).simplify(4)
    by_kind = lambda k, tol: encode(
        paths(linemerge(unary_union([l for _, kind, l in roads if kind == k])).intersection(view).simplify(tol))
    )

    big_parks = defaultdict(list)
    for name, g in green:
        if name:
            big_parks[name].append(g)
    for name, gs in big_parks.items():
        g = unary_union(gs)
        if g.area > 40000 * METRE**2 and g.intersects(city):
            c = shapely.maximum_inscribed_circle(g if g.geom_type == "Polygon" else max(g.geoms, key=lambda x: x.area)).coords[0]
            marks.append((name, "park", *c))
    seen, landmark = set(), []
    for name, kind, x, y in sorted(marks, key=lambda m: ("stadium", "cathedral", "park", "station", "hospital").index(m[1])):
        if name not in seen and city.buffer(300 * METRE).contains(Point(x, y)):
            seen.add(name)
            landmark.append([name, kind, round(x), round(y)])

    home_tree, by_area, skipped = STRtree(full), defaultdict(list), 0
    for g in homes:
        hit = home_tree.query(g.representative_point(), predicate="intersects")
        if len(hit):
            by_area[int(hit[0])].append(g)
        else:
            skipped += 1

    sizes = {
        "core": write(
            HERE.path + "core",
            {
                "origin": ORIGIN,
                "city": city_figures,
                "cityAge": ages[CITY],
                "citySold": typical(sales),
                "areas": area_rows,
                "wards": ward_rows,
                "places": [[a.replace("City Centre", "City centre"), round(x), round(y)] for a, x, y in in_city],
                "land": encode(rings(all_land)),
            },
        ),
        "streets": write(
            HERE.path + "streets",
            {
                "parks": encode(rings(parks)),
                "water": encode(rings(lakes)),
                "main": by_kind(0, 3),
                "mid": by_kind(1, 3),
                "minor": by_kind(2, 2),
                "names": sorted(names),
                "labels": street_labels(streets, names),
                "marks": landmark,
            },
        ),
        "search": write(
            HERE.path + "search",
            {
                "streets": [[s["name"], s["areas"]] for s in streets],
                "postcodes": " ".join(
                    f"{p}:{i}" + ("" if w == ward_code[ward_of[i]] else f":{ward_index[w]}") for p, (i, w) in sorted(pcs.items())
                ),
            },
        ),
    }
    for i, c in enumerate(codes):
        sizes["homes"] = sizes.get("homes", 0) + write(c, encode([r for g in by_area[i] for r in rings(g)[:1]]), DATA / "homes")
    print({k: f"{v / 1e6:.2f} MB" for k, v in sizes.items()})
    print(
        len(streets),
        "streets,",
        len(pcs),
        "postcodes,",
        sum(map(len, by_area.values())),
        "homes in the city,",
        skipped,
        "outside,",
        len(landmark),
        "landmarks",
    )
    print("fewest homes drawn:", sorted((len(by_area[i]), area_name[i]) for i in range(len(codes)))[:5])
    print("city", dict(zip(MEASURES, city_figures)), "sum of areas", everyone["people"])


if __name__ == "__main__":
    each(main)
