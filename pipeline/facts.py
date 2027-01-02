"""Work out the figures that build.py doesn't, and write facts.js for each borough. Run it after build.py."""

import csv
import hashlib
import io
import json
import re
import statistics
import zipfile
from collections import Counter, defaultdict

import build
import census_detail
import fuel_poverty
import numpy as np
import output_areas
import periods
import ratings
import releases
import sale_history
import sales_provenance
import school_register
import shapely
from build import CITY, NOW, RAW, rows
from places import BLACKPOOL, CHESHIRE_WEST, FYLDE, HERE, PLACES, WIRRAL, each

HOMES = "DSTF"  # detached, semi-detached, terraced, flat
TAKEAWAY = "Takeaway/sandwich shop"
ENERGY_REGION = "Merseyside & North Wales"  # covers both boroughs
BILLS = {"electricity": ("2.2.3", 3400), "gas": ("2.3.3", 11200)}  # the table, and the kWh its bills are for
FOOD_KINDS = {
    TAKEAWAY: "Takeaway",
    "Mobile caterer": "Mobile caterer",
    "Restaurant/Cafe/Canteen": "Restaurant or café",
    "Pub/bar/nightclub": "Pub or bar",
    "Retailers - other": "Shop",
    "Retailers - supermarkets/hypermarkets": "Shop",
}


def built(name):
    text = (build.OUT / f"{name}.js").read_text(encoding="utf-8")
    return json.loads(text[text.index(",") + 1 : text.rindex(")")])


def percent(part, whole):
    """A whole-number share, however small the total. Only an empty total has none."""
    return round(100 * part / whole) if whole else None


class City:
    """The areas and wards from build.py, with somewhere to put new figures for each."""

    def __init__(self, *, food_only=False, sales_only=False):
        core, search = built("core"), built("search")
        self.areas, self.wards, self.price = core["areas"], core["wards"], core["citySold"][0]
        self.streets = search["streets"]
        self.index = {a["c"]: i for i, a in enumerate(self.areas)}
        self.patterns = {name: re.compile(rf"\b{' '.join(ratings.words(name))}\b") for name, _ in search["streets"]}
        self.postcodes = {}
        for entry in search["postcodes"].split():
            code, area, *ward = entry.split(":")
            self.postcodes[code] = int(area), int(ward[0]) if ward else self.areas[int(area)]["w"]
        self.out = {"city": {}, "areas": [{} for _ in self.areas], "wards": [{} for _ in self.wards]}
        if sales_only:
            return  # Sales already use the published postcode and street index.
        outlines = {}
        for grid in ("wgs84", "bng"):
            shapes = build.features(f"lsoa_{grid}.json")
            outlines[grid] = {f["properties"]["LSOA21CD"]: build.shape(f["geometry"]) for f in shapes}
        codes = sorted(outlines["bng"])
        self.to_map = build.grid_to_local(
            [build.to_local(outlines["wgs84"][c]) for c in codes], [outlines["bng"][c] for c in codes]
        )
        self.shapes = [outlines["bng"][a["c"]].buffer(0) for a in self.areas]
        self.outline = shapely.union_all(self.shapes)  # reaches into the river
        if food_only:
            return  # Food only needs the small area shapes, not the surrounding land.

        lands = [json.loads((RAW / f"land_{c}.json").read_text())["features"] for c in HERE.beside if c in ACROSS_THE_RIVER]
        self.across = shapely.union_all([build.to_local(build.shape(f["geometry"])).buffer(0) for land in lands for f in land])

    def points_by_place(self):
        """Every postcode, its National Grid position, and which of them are in the borough, each area and each ward."""
        located = build.postcode_points()
        members = defaultdict(list)
        for i, (area, ward) in enumerate(self.postcodes.values()):
            for key in ("city", ("area", area), ("ward", ward)):
                members[key].append(i)
        return list(self.postcodes), np.array([located[c] for c in self.postcodes], float), members

    def to_grid(self, spots):
        """National Grid positions of points on the map, the other way round from to_map."""
        spots = np.array(spots, float)
        middle = np.mean([shapely.get_coordinates(s.centroid)[0] for s in self.shapes], 0)
        found = np.tile(middle, (len(spots), 1))
        for _ in range(6):
            here = self.to_map(found)
            east, north = ((self.to_map(found + step) - here) / 100 for step in ([100, 0], [0, 100]))
            found = found + np.linalg.solve(np.stack([east, north], 2), (spots - here)[..., None])[..., 0]
        return found

    def find(self, postcode):
        """(area, ward) for a postcode, or None."""
        return self.postcodes.get((postcode or "").replace(" ", ""))

    def street(self, address):
        """The longest street name here found in an address, or None."""
        address = " , ".join(" ".join(ratings.words(part)) for part in address.split(","))  # St Marys is Saint Mary's
        found = [name for name, pattern in self.patterns.items() if pattern.search(address)]
        return max(found, key=len, default=None)

    def busiest(self, addresses):
        """The five streets most often found in a list of (address, postcode), as [name, count] or [name, count, ward].

        Different streets can share a name, such as the Liverpool Roads in Birkdale, Crosby and Maghull. They are counted
        apart, by the small area the postcode is in or else the ones that touch it, and listed with the ward most are in.
        """
        counts, wards = Counter(), defaultdict(Counter)
        for address, postcode in addresses:
            name, place = self.street(address), self.find(postcode)
            same = [i for i, s in enumerate(self.streets) if s[0] == name]
            if len(same) > 1:
                through = [i for i in same if place and place[0] in self.streets[i][1]]
                if place and not through:
                    here = self.shapes[place[0]]
                    through = [i for i in same if any(here.distance(self.shapes[a]) < 1 for a in self.streets[i][1])]
                if len(through) != 1:
                    continue
                same = through
                wards[same[0]][self.wards[place[1]]["n"]] += 1
            if same:
                counts[same[0]] += 1
        top = counts.most_common(5)
        return [[self.streets[i][0], n, *(w for w, _ in wards[i].most_common(1))] for i, n in top]

    def everywhere(self):
        """Each set of figures with its key: "city", ("area", i) or ("ward", i)."""
        yield "city", self.out["city"]
        for i, x in enumerate(self.out["areas"]):
            yield ("area", i), x
        for i, x in enumerate(self.out["wards"]):
            yield ("ward", i), x


def ward_areas(city):
    """[area, 1 if only partly in the ward] for every small area with homes in each ward, by the ONS output area lookup.

    Some sources only publish figures for small areas. The site lists those and never adds them up into a ward figure.
    """
    ward_index = {w["c"]: i for i, w in enumerate(city.wards)}
    wards_of = defaultdict(set)
    for lsoa, ward, _ in output_areas.geography(build.RAW).values():
        if lsoa in city.index:
            wards_of[city.index[lsoa]].add(ward_index[ward])
    for i, x in enumerate(city.out["wards"]):
        x["areas"] = [[a, int(len(found) > 1)] for a, found in sorted(wards_of.items()) if i in found]


def ward_house_ages(city):
    """Estimate the pre-1900 share using each ward's fraction of Census households in each small area."""
    ages = build.house_ages(city.index)
    households = build.census("ts045", "oa")
    total = build.column(next(iter(households.values())), "Total: All households")
    weights = defaultdict(Counter)
    for oa, (lsoa, ward, _) in output_areas.geography(build.RAW).items():
        if lsoa in city.index:
            weights[lsoa][ward] += int(households[oa][total])
    if weights.keys() != city.index.keys():
        raise ValueError("Missing household weights for some small areas")

    older, known, unknown = Counter(), Counter(), Counter()
    hidden, hidden_old, hidden_unknown = set(), set(), set()
    for area, wards in weights.items():
        area_households = wards.total()
        for ward, homes in wards.items():
            fraction = homes / area_households
            if not fraction:
                continue
            age = ages[area]
            if any(age["suppressed"]):
                hidden.add(ward)
            if age["counts"][0] is None:
                hidden_old.add(ward)
            else:
                older[ward] += age["counts"][0] * fraction
            if age["unknown"] is None:
                hidden_unknown.add(ward)
            else:
                unknown[ward] += age["unknown"] * fraction
            known[ward] += age["known"] * fraction
    for ward, x in zip(city.wards, city.out["wards"], strict=True):
        code = ward["c"]
        x["old"] = 100 * older[code] / known[code] if known[code] and (older[code] or code not in hidden_old) else None
        x["ageCoverage"] = dict(
            known=known[code],
            unknown=unknown[code],
            suppressed=code in hidden,
            pre1900Suppressed=code in hidden_old,
            unknownSuppressed=code in hidden_unknown,
        )


def ward_fuel_poverty(city):
    """The DESNZ 2024 counts are published for LSOAs, not wards."""
    path = RAW / "fuel.xlsx"
    counts = fuel_poverty.counts(build.table(path, "Table 4", "LSOA Code"), "LSOA Code", city.index)
    borough_field = "Local Authority code [Note 4]"
    published = fuel_poverty.counts(build.table(path, "Table 2", "Local Authority code"), borough_field, [CITY])[CITY]
    if tuple(map(sum, zip(*counts.values(), strict=True))) != published:
        raise ValueError("LSOA fuel poverty counts do not reconcile to the published borough")
    estimates = fuel_poverty.ward_estimates(
        counts, output_areas.geography(build.RAW), build.census_rows("ts045", "oa"), CITY, (w["c"] for w in city.wards)
    )
    for ward, x in zip(city.wards, city.out["wards"], strict=True):
        x["fuelEstimate"] = {k: float(v) for k, v in estimates[ward["c"]].items()}


def council_tax(city):
    """The average full bill, and what share of the typical sold price it is. Not published for wards."""
    codes = {CITY, *(a["c"] for a in city.areas)}
    bands = {}
    with zipfile.ZipFile(RAW / "bands.zip") as z:
        name = releases.member(z, "bands.zip")
        table = csv.DictReader(io.TextIOWrapper(z.open(name), "utf-8-sig"))
        for row in table:
            code = row["ecode"]
            if code in codes:
                if code in bands:
                    raise ValueError(f"Duplicate VOA band row for {code}")
                counts = [build.voa_count(row[f"band_{b}"]) for b in "abcdefgh"]
                bands[code] = counts, int(row["all_properties"])

    def add(x, record, price):
        counts, total = record
        published = [(n, b) for n, b in zip(counts, HERE.bills, strict=True) if n is not None]
        known = sum(n for n, _ in published)
        bill = sum(n * b for n, b in published) / known if known else None
        x.update(bandCounts=counts, bandTotal=total, bill=bill)
        x["tax"] = 100 * bill / price if price and bill is not None else None

    add(city.out["city"], bands[CITY], city.price)
    for a, x in zip(city.areas, city.out["areas"]):
        add(x, bands[a["c"]], a["sold"][0])
    city.out["city"]["bills"] = HERE.bills


def buy_to_let(city):
    """Land Registry's category B: buy-to-lets with a mortgage, sales to companies, and repossessions."""
    sold, let, by_year = Counter(), Counter(), defaultdict(Counter)
    for r in rows("sales.csv"):
        if r["type"] not in HOMES or not "2014" <= r["date"] < NOW[1]:
            continue
        is_let = r["category"] == "B"
        by_year[int(r["date"][:4])][is_let] += 1
        place = city.find(r["postcode"])
        if place and r["date"] >= NOW[0]:
            for key in ("city", ("area", place[0]), ("ward", place[1])):
                sold[key] += 1
                let[key] += is_let
    for key, x in city.everywhere():
        x["btl"] = percent(let[key], sold[key])
        if key != "city":
            x["sales"], x["btlSales"] = sold[key], let[key]
    city.out["city"]["btlYears"] = [[y, percent(n[True], n.total())] for y, n in sorted(by_year.items())]


def sold_twice(city, cpi=None):
    """The same homes sold in two of the periods in periods.RESOLD, matched by postcode, number and street.

    A home sold more than once in a period counts from its first sale and up to its last.
    When monthly CPI (ONS D7BT) is supplied or present at raw/cpi.json, also store the median
    transaction-month-adjusted real change in percent (rounded only for display).
    """
    if cpi is None:
        cpi_path = RAW / "cpi.json"
        if cpi_path.exists():
            cpi = periods.load_cpi(cpi_path, required_months=periods.repeat_cpi_months(periods.NOW["sales"]))

    first, last = (defaultdict(dict) for _ in range(2))
    for r in sorted(rows("sales.csv"), key=lambda r: r["date"]):
        if r["category"] != "A" or r["type"] not in HOMES or not r["postcode"] or not r["number"] or r["date"] >= NOW[1]:
            continue
        home = r["postcode"], r["number"], r["flat"], r["street"], r["type"] == "F"
        for period, (start, end) in enumerate(periods.RESOLD):
            if start <= int(r["date"][:4]) <= end:
                first[period].setdefault(home, r)
                last[period][home] = r

    def cpi_for(month):
        if month not in cpi:
            raise ValueError(f"Missing CPI for transaction month {month}")
        return cpi[month]

    changes = defaultdict(list)
    real_changes = defaultdict(list)
    for span, (a, b) in periods.SPANS.items():
        for home in first[a].keys() & last[b].keys():
            early, late = first[a][home], last[b][home]
            ratio = int(late["price"]) / int(early["price"])
            change = ratio - 1
            real_change = None if cpi is None else ratio / (cpi_for(late["date"][:7]) / cpi_for(early["date"][:7])) - 1
            kinds = ["all", "flat" if home[4] else "house"]
            if home[4] and early["new"] == "Y":
                kinds.append("new")
            place = city.find(home[0])
            for key in ["city"] + ([("ward", place[1])] if place else []):
                for kind in kinds:
                    changes[key, span, kind].append(change)
                    if real_change is not None:
                        real_changes[key, span, kind].append(real_change)

    def summarise(key, span, kind):
        nominal = changes[key, span, kind]
        entry = [round(100 * statistics.median(nominal)), len(nominal), sum(c < 0 for c in nominal)]
        if cpi is not None:
            entry.append(round(100 * statistics.median(real_changes[key, span, kind])))
        return entry

    for key, x in city.everywhere():
        if key[0] != "area":
            # typical nominal change in percent, homes, homes that sold for less, [median real change in percent]
            x["twice"] = {
                span: {kind: summarise(key, span, kind) for kind in ("all", "house", "flat", "new") if changes[key, span, kind]}
                for span in periods.SPANS
            }


def new_builds(city):
    """New-build standard sales as a share of recent sales, and their median price against existing homes of each type.

    The same three years, standard (category A) sales and property types as the sold prices, so the premium is between
    like and like: a new flat against existing flats, never a single mixed-type premium. The city total takes in every
    sale, including the few postcodes we can't map; areas and wards only get the ones we can place.
    """
    sales, built = Counter(), Counter()
    new_prices, old_prices = defaultdict(list), defaultdict(list)
    for r in rows("sales.csv"):
        if r["category"] != "A" or r["type"] not in HOMES or not NOW[0] <= r["date"] < NOW[1]:
            continue
        place = city.find(r["postcode"])
        keys = ["city"] + ([("area", place[0]), ("ward", place[1])] if place else [])
        bucket = new_prices if r["new"] == "Y" else old_prices
        for key in keys:
            sales[key] += 1
            if r["new"] == "Y":
                built[key] += 1
            bucket[key, r["type"]].append(int(r["price"]))
    for key, x in city.everywhere():
        x["newBuild"] = [built[key], sales[key]]
        x["newTypes"] = {
            kind: [
                build.median_price(new_prices[key, kind]),
                len(new_prices[key, kind]),
                build.median_price(old_prices[key, kind]),
                len(old_prices[key, kind]),
            ]
            for kind in "TSDF"
        }


# Parts of four Census tables, in the order the site shows them. Each group adds up the columns ending in these words.
PEOPLE = {
    "aged": (
        "ts007a",
        [
            ["Aged 4 years and under", "Aged 5 to 9 years", "Aged 10 to 14 years"],
            ["Aged 15 to 19 years", "Aged 20 to 24 years"],
            [f"Aged {a} to {a + 4} years" for a in range(25, 45, 5)],
            [f"Aged {a} to {a + 4} years" for a in range(45, 65, 5)],
            [*(f"Aged {a} to {a + 4} years" for a in range(65, 85, 5)), "Aged 85 years and over"],
        ],
    ),
    # One person, one family, and other households with or without dependent children.
    "living": (
        "ts003",
        [
            ["composition: One person household"],
            ["composition: Single family household"],
            ["Other household types: Other, including all full-time students and all aged 66 years and over"],
            ["Other household types: With dependent children"],
        ],
    ),
    "religion": (
        "ts030",
        [["No religion"], ["Christian"], ["Muslim"], ["Buddhist", "Hindu", "Jewish", "Sikh", "Other religion"], ["Not answered"]],
    ),
    "ethnic": (
        "ts021",
        [
            ["Ethnic group: White"],
            ["Asian, Asian British or Asian Welsh"],
            ["Black, Black British, Black Welsh, Caribbean or African"],
            ["Ethnic group: Mixed or Multiple ethnic groups"],
            ["Ethnic group: Other ethnic group"],
        ],
    ),
}
# All 19 ethnic groups the Census publishes, as numbers of people. The site shows these in the same order.
ETHNIC_GROUPS = [
    ["White: English, Welsh, Scottish, Northern Irish or British"],
    ["White: Irish"],
    ["White: Gypsy or Irish Traveller"],
    ["White: Roma"],
    ["White: Other White"],
    [": Bangladeshi"],
    [": Chinese"],
    [": Indian"],
    [": Pakistani"],
    [": Other Asian"],
    [": African"],
    [": Caribbean"],
    [": Other Black"],
    [": White and Asian"],
    [": White and Black African"],
    [": White and Black Caribbean"],
    [": Other Mixed or Multiple ethnic groups"],
    [": Arab"],
    [": Any other ethnic group"],
]


def people(city):
    """Whole shares for ages, households and religion. Counts for the main and detailed ethnic groups."""
    shares = [(name, table, groups, list if name == "ethnic" else build.in_hundred) for name, (table, groups) in PEOPLE.items()]
    for name, table, groups, show in [*shares, ("ethnicity", "ts021", ETHNIC_GROUPS, list)]:
        small, whole = build.census(table), build.census(table, "ltla")[CITY]
        columns = [[build.column(whole, words) for words in group] for group in groups]
        counts = lambda row, columns=columns: np.array([sum(int(row[c]) for c in group) for group in columns])
        for places, source in (("areas", small), ("wards", build.ward_census(table))):
            for place, x in zip(getattr(city, places), city.out[places], strict=True):
                x[name] = show(counts(source[place["c"]]).tolist())
        city.out["city"][name] = show(counts(whole).tolist())


def residents(city):
    """Use ONS mid-year estimates for crime rates. Census measures keep their own bases."""
    found = {r["code"]: r for r in rows("population.csv")}
    city.out["city"] |= {"residents": int(found[CITY]["people"]), "residentsYear": int(found[CITY]["year"])}
    for places in ("areas", "wards"):
        for place, x in zip(getattr(city, places), city.out[places], strict=True):
            x["residents"] = int(found[place["c"]]["people"])


def claimants(city):
    """People claiming benefits mainly because they are unemployed. Published for wards and councils, not small areas."""
    month, found = periods.NOW["claims"], {(r["month"], r["code"]): r for r in rows("claimants.csv")}
    of = lambda code, when=month: [float(found[when, code]["share"]), int(found[when, code]["people"])]
    city.out["city"]["claims"], city.out["city"]["claimants"] = of(CITY)
    city.out["city"]["claimsEngland"] = of("E92000001")[0]
    city.out["city"]["claimYears"] = [[int(m[:4]), *of(CITY, m)] for m in periods.claim_months(month)]
    for ward, x in zip(city.wards, city.out["wards"], strict=True):
        x["claims"], x["claimants"] = of(ward["c"])


def energy(city):
    """The middle meter's use in a year, in kWh, as published for each small area and council, with the number of meters.

    DESNZ says not to add small areas up, so the borough has its own published figure and wards have none. The bills are
    its averages for the whole region, for a fixed amount of energy. We don't work out a bill for an area.
    """
    plain = lambda r: {" ".join(k.split()): v for k, v in r.items()}
    for kind in ("electricity", "gas"):
        areas = {}
        area_path = RAW / f"{kind}_areas.xlsx"
        for r in map(plain, build.table(area_path, build.energy_sheet(area_path), "LSOA code")):
            if r.get("LSOA code") in city.index:
                areas[r["LSOA code"]] = build.energy_area(r)
        for a, x in zip(city.areas, city.out["areas"], strict=True):
            x[kind] = areas[a["c"]]
        column = f"Median consumption (kWh per meter): {'All Domestic' if kind == 'electricity' else 'Domestic'}"
        council_path = RAW / f"{kind}_councils.xlsx"
        table = map(plain, build.table(council_path, build.energy_sheet(council_path), "Code"))
        whole = {r["Code"]: round(build.positive_energy(r.get(column))) for r in table if r.get("Code") in (CITY, "E92000001")}
        sheet, used = BILLS[kind]
        year, bill, provisional = build.regional_bill(
            RAW / f"{kind}_bills.xlsx",
            sheet,
            "Overall: Bill (Pounds)" if kind == "electricity" else "Overall: Bill (pounds)",
            ENERGY_REGION,
        )
        city.out["city"][kind] = whole[CITY]
        city.out["city"][f"{kind}England"] = whole["E92000001"]
        city.out["city"][f"{kind}Bill"] = [year, bill, used, provisional]


LIFE_PERIOD = "2019 to 2023"
LIFE_SEXES = {"Male": "male", "Female": "female"}


def life_values(rows, unreliable=()):
    """[life expectancy, low and high 95% confidence limits, imputed age groups] by area and sex."""
    unreliable = set(unreliable)
    found = {}
    for r in rows:
        if r.get("Period") != LIFE_PERIOD:
            raise ValueError(f"Unexpected life expectancy period: {r.get('Period')}")
        key = r["Area code"], r["Sex"]
        if key in found:
            raise ValueError(f"Duplicate life expectancy row for {key}")
        if key in unreliable:
            found[key] = None
            continue
        value = [round(float(r[k]), 1) for k in ("LE", "LCI", "UCI")]
        if not 0 < value[1] <= value[0] <= value[2]:
            raise ValueError(f"Invalid life expectancy confidence interval for {key}: {value}")
        found[key] = [*value, int(r["LE imputed"])]
    return found


def life_expectancy(city):
    """Published MSOA life expectancy for each area's wider neighbourhood. Never add or average it into wards."""
    path = RAW / "life_expectancy.xlsx"
    unreliable = {(r["Area code"], r["Sex"]) for r in build.table(path, "4", "Period")}
    published = life_values(build.table(path, "1", "Period"), unreliable)
    with (RAW / "msoa.csv").open(encoding="utf-8") as f:
        lookup = {r["lsoa"]: [r["msoa"], r["name"]] for r in csv.DictReader(f)}

    def get(code, sex):
        key = code, sex
        value = published.get(key)
        if value is None and key not in unreliable:
            raise ValueError(f"No life expectancy published for {code}, {sex.lower()}")
        return value

    for area, x in zip(city.areas, city.out["areas"], strict=True):
        msoa = lookup[area["c"]]
        x["life"] = {"m": msoa} | {short: get(msoa[0], sex) for sex, short in LIFE_SEXES.items()}
    city.out["city"]["life"] = {short: get(CITY, sex) for sex, short in LIFE_SEXES.items()}
    city.out["city"]["lifeEngland"] = {short: get("E92000001", sex) for sex, short in LIFE_SEXES.items()}


def police_wards(city, records):
    """Look up each anonymised map point once. Never put a point on a shared boundary in two wards."""
    shapes = build.features("wards.json", "LAD26CD")
    outlines = {f["properties"]["WD26CD"]: build.shape(f["geometry"]).buffer(0) for f in shapes}
    tree = shapely.STRtree([outlines[w["c"]] for w in city.wards])
    coords = sorted({(r["longitude"], r["latitude"]) for r in records if r["longitude"] and r["latitude"]})
    if not coords:
        raise ValueError("No police map points in download")
    points = shapely.points([(float(x), float(y)) for x, y in coords])
    found, ward = tree.query(points, predicate="within")
    if len(set(found)) != len(found):
        raise ValueError("Overlapping ward polygons would count a police record twice")
    return {coords[i]: int(w) for i, w in zip(found, ward, strict=True)}


NO_SUSPECT = "Investigation complete; no suspect identified"
COURT_MISSING = {"Court result unavailable", "Awaiting court outcome"}
OTHER_OUTCOMES = {
    "",
    "Unable to prosecute suspect",
    "Local resolution",
    "Status update unavailable",
    "Further investigation is not in the public interest",
    "Offender given a caution",
    "Further action is not in the public interest",
    "Action to be taken by another organisation",
    "Formal action is not in the public interest",
    "Suspect charged as part of another case",
    "Offender sent to prison",
}


def outcome_group(status):
    if status == NO_SUSPECT:
        return "none"
    if status in COURT_MISSING:
        return "court"
    if status in OTHER_OUTCOMES:
        return "other"
    raise ValueError(f"Unrecognised police outcome: {status!r}")


def crime(city):
    """Count the newest year of records. Measure results for a separate year ending six months earlier.

    The borough and its small areas use the police area code. Wards use the map point, so near the border a
    ward can hold a record that police give to the borough next door.
    """
    latest = set(periods.year_to(periods.NOW["crimes"]))
    settled = set(periods.outcome_year(periods.NOW["crimes"]))
    records = list(rows("crime.csv"))
    months = periods.police_months(periods.NOW["crimes"])
    if {r["month"] for r in records} != set(months) or "longitude" not in records[0]:
        raise ValueError("Police cache has the wrong months or lacks map points. Run pipeline/fetch.py again.")
    wards = police_wards(city, records)
    counts, antisocial, monthly = defaultdict(Counter), Counter(), defaultdict(Counter)
    outcomes, results = defaultdict(Counter), defaultdict(Counter)
    statuses = defaultdict(Counter)
    ours = missing = 0
    for r in records:
        here = r["lsoa"] in city.index
        places = ["city", ("area", city.index[r["lsoa"]])] if here else []
        ward = wards.get((r["longitude"], r["latitude"]))
        if ward is not None:
            places.append(("ward", ward))
        if here != (ward is not None):
            places.append("OutsideWards" if here else "FromNextDoor")
        ours += here
        missing += here and ward is None
        kind = r["type"]
        if kind != "Anti-social behaviour":
            for place in places:
                monthly[place][r["month"]] += 1
        if r["month"] in latest:
            if kind == "Anti-social behaviour":
                antisocial.update(places)
            else:
                for place in places:
                    counts[place][kind] += 1
        if r["month"] in settled and kind != "Anti-social behaviour":
            if not places:
                continue
            result = outcome_group(r["outcome"])
            if here:
                statuses[kind][r["outcome"] or "No status supplied"] += 1
            for place in places:
                results[place][result] += 1
                outcomes[place, kind][result] += 1
    if missing > ours / 100:
        raise ValueError("More than 1% of police records miss the ward outlines")
    order = sorted(counts["city"], key=lambda k: (-counts["city"][k], k))
    if set(order) != {k for place, k in outcomes if place == "city"}:
        raise ValueError("Crime categories differ between counts and outcomes")
    for key, x in city.everywhere():
        x["crimes"], x["antisocial"] = counts[key].total(), antisocial[key]
        x["crimeYears"] = [sum(monthly[key][m] for m in months[i : i + 12]) for i in (0, 12, 24)]
        n = results[key]
        x["outcomeCrimes"] = n.total()
        x["crime"], x["court"] = (percent(n[k], n.total()) for k in ("none", "court"))
        if key == "city":
            x["crimeMonths"] = [[periods.words(m, True), monthly[key][m]] for m in months]
            x["outcomeCounts"] = {k: dict(sorted(statuses[k].items())) for k in order}
            x["crimeTypes"] = [[k, counts[key][k]] for k in order]
            x["outcomeTypes"] = [
                [k, o.total(), percent(o["none"], o.total()), percent(o["court"], o.total())]
                for k in order
                for o in [outcomes[key, k]]
            ]
        else:
            x["kinds"] = [[j, counts[key][k]] for j, k in enumerate(order) if counts[key][k]]
            x["outcomeTypes"] = [[j, o.total(), o["none"]] for j, k in enumerate(order) if (o := outcomes.get((key, k)))]
    for place in ("OutsideWards", "FromNextDoor"):
        city.out["city"] |= {
            "crimes" + place: counts[place].total(),
            "antisocial" + place: antisocial[place],
            "outcomeCrimes" + place: results[place].total(),
        }


def street_key(name):
    """A street name without case or punctuation, so the same street matches in every source."""
    name = re.sub(r"['’.]", "", name.upper()).replace("&", " AND ")
    return re.sub(r"[^A-Z0-9]+", " ", name).strip()


def loose_key(name):
    """For names the map spells differently: Saint Mary's Road is ST MARYS ROAD elsewhere, and Van Dyke Street VANDYKE."""
    return re.sub(r"\bSAINT\b", "ST", street_key(name)).replace(" ", "")


def street_sale_flags(used):
    """Whether every sale used is a flat, and a small address count when it is safe and useful to show."""
    flats = bool(used) and all(r["type"] == "F" for r in used)
    addresses = {r["number"] or r["postcode"] for r in used}
    concentrated = len(used) >= 5 and flats and len(addresses) <= 2
    return flats, len(addresses) if concentrated else 0


def food_street_counts(city):
    """Food counts share the directory's street matching; duplicated names have no separate link."""
    named = defaultdict(list)
    for i, (name, _) in enumerate(city.streets):
        named[street_key(name)].append(i)
    counts = Counter()
    for row in city.directory["places"]:
        if row[7] and len(named[street_key(row[7])]) == 1:
            counts[named[street_key(row[7])][0]] += 1
    return [None if len(named[street_key(name)]) > 1 else counts[i] for i, (name, _) in enumerate(city.streets)]


def street_sale_row(standard, additional, food):
    used = standard or additional
    middle = build.median_price([int(r["price"]) for r in used])
    flats, addresses = street_sale_flags(used)
    return [len(standard) + len(additional), middle, food, len(standard), flats, addresses]


def on_street(city):
    """[Residential sales, median, food businesses, standard sales, all flats, address count] in street order.

    Direct rows never inherit another section's sales. Unassigned shared-area sales are aggregated separately.
    """
    named, loose = defaultdict(list), defaultdict(list)
    for i, (name, areas) in enumerate(city.streets):
        named[street_key(name)].append((i, areas))
        loose[loose_key(name)].append((i, areas))

    def matches(name, area):
        found = named.get(street_key(name)) or loose.get(loose_key(name), [])
        if len(found) > 1:
            found = [s for s in found if area in s[1]]
        return tuple(i for i, _ in found)

    prices, others = defaultdict(list), defaultdict(list)
    shared = defaultdict(lambda: ([], []))
    for r in rows("sales.csv"):
        if r["type"] not in HOMES or not NOW[0] <= r["date"] < NOW[1]:
            continue
        place = city.find(r["postcode"])
        if not place:
            continue
        found = matches(r["street"], place[0])
        if len(found) == 1:
            (prices if r["category"] == "A" else others)[found[0]].append(r)
        elif len(found) > 1:
            # A transaction belongs to exactly one shared cohort, not to each possible section.
            shared[(place[0], found)][r["category"] != "A"].append(r)
    food = food_street_counts(city)
    city.on_street = [street_sale_row(prices[i], others[i], food[i]) for i in range(len(city.streets))]
    city.street_shared = {group: street_sale_row(*sales, None) for group, sales in shared.items()}


def street_shared_asset(city, publication=None):
    """Bind shared cohorts to the exact street index and direct-sale rows, excluding independent food counts."""
    values = [[a["c"] for a in city.areas], city.streets, [[r[0], r[1], *r[3:]] for r in city.on_street]]
    digest = hashlib.sha256(json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    return {
        "schemaVersion": 1,
        "publication": publication,
        "period": periods.for_site()["sales"],
        "baselineSha256": digest,
        "unassigned": [[area, list(candidates), row] for (area, candidates), row in sorted(city.street_shared.items())],
    }


RESULTS = {
    "A no further action disposal": "No further action",
    "Community resolution": "Community resolution",
    "Arrest": "Arrest",
    "Summons / charged by post": "Charged or summonsed by post",
}


def stops(city):
    """How stop and searches ended. Only totals are kept, by ward and by what police were looking for."""
    everything = list(rows("stops.csv"))
    wards = police_wards(city, everything)
    city.out["city"]["stopsNowhere"] = sum(not (r["longitude"] and r["latitude"]) for r in everything)
    results, objects = defaultdict(Counter), defaultdict(Counter)
    for r in everything:
        w = wards.get((r["longitude"], r["latitude"]))
        if w is None:
            continue
        result = RESULTS.get(r["outcome"], "Other or not recorded")
        for tally in (results["city"], results["ward", w], objects[r["object"] or "Not recorded"]):
            tally[result] += 1
    none, order = "No further action", [*RESULTS.values(), "Other or not recorded"]
    for key, x in city.everywhere():
        if key[0] != "area":
            n = results[key]
            x["stops"], x["stopCount"] = percent(n[none], n.total()), n.total()
            x["stopResults"] = [[k, n[k]] for k in order]
    city.out["city"]["stopObjects"] = [
        [k, n.total(), percent(n[none], n.total())] for k, n in sorted(objects.items(), key=lambda o: -o[1].total())
    ]


BURNED = {
    "Small refuse/rubbish container or wheelie bin": "Bins and small containers",
    "Loose refuse": "Loose rubbish",
    "Grassland, woodland and crops": "Grass, woodland and crops",
    "Park, playground or recreational area": "Parks and playgrounds",
    "Wasteland": "Wasteland",
    "Domestic garden, nurseries or market garden": "Gardens and nurseries",
    "Outdoor structures": "Outdoor structures and equipment",
    "Other outdoor structure": "Outdoor structures and equipment",
    "Outdoor equipment and machinery": "Outdoor structures and equipment",
    "Post box or Telephone box": "Outdoor structures and equipment",
    "Other Outdoors": "Other outdoors",
    "Other outdoors (including land)": "Other outdoors",
    "Road Vehicle": "Vehicles",
    "Other Building": "Small building fires",
    "Dwelling": "Small building fires",
}
MONTHS = "January February March April May June July August September October November December".split()


def fires(city):
    """Outdoor fires over three years, and how many the fire service recorded as deliberate. Not published for wards."""
    england, count, burned = Counter(), defaultdict(Counter), defaultdict(Counter)
    months, dates = Counter(), Counter()
    for r in rows("fires.csv"):
        cause, n = r["cause"], int(r["fires"])
        england[cause] += n
        area = city.index.get(r["lsoa"])
        if area is None:
            continue
        for key in ("city", ("area", area)):
            count[key][cause] += n
            burned[key][BURNED[r["place"]]] += n if cause == "Deliberate" else 0
        if cause == "Deliberate":
            months[r["month"]] += n
            dates[f"{r['day']} {r['month']}"] += n
    for key, x in city.everywhere():
        if key[0] == "ward":
            continue
        x["fires"] = count[key]["Deliberate"]
        x["burned"] = [[k, n] for k, n in sorted(burned[key].items(), key=lambda b: (-b[1], b[0])) if n]
    share = lambda c: percent(c["Deliberate"], c.total())
    city.out["city"].update(
        allFires=count["city"].total(), fireShare=share(count["city"]), fireShareEngland=share(england),
        fireMonths=[months[m] for m in MONTHS], fireDates=dates.most_common(5),
    )  # fmt: skip


def food(city):
    """Takeaways and their hygiene ratings, and the food businesses with the lowest and oldest ratings."""
    names = [HERE.name, *(p.name for p in PLACES.values() if p is not HERE)]
    files = (ratings.records((RAW / f"food_{name}.xml").read_bytes(), name) for name in names)
    made, (here, beside) = zip(*files)
    city.out["city"]["foodDate"] = made[0]
    reviewed = ratings.reviewed_public_addresses(here, HERE.name)
    shown = [e for e in here if e.get("PostCode") or str(e["FHRSID"]) in reviewed]
    city.out["city"]["pending"] = [int(e["FHRSID"]) for e in shown if e["NewRatingPending"] == "True"]
    # Use the same Code-Point snapshot as the postcode search and other distance measures.
    raw_points = build.postcode_points()
    codes = list(city.postcodes)
    local_points = city.to_map(np.array([raw_points[code] for code in codes], float))
    postcode_locations = {code: [round(x), round(y)] for code, (x, y) in zip(codes, local_points)}
    city.directory = {
        "date": made[0],
        "places": ratings.directory(here, city, FOOD_KINDS, reviewed),
        "locationVersion": 1,
        "postcodeLocations": postcode_locations,
        "locations": ratings.locations(here, postcode_locations, build.local, reviewed),
    }
    places = city.directory["places"]
    city.out["city"]["foodBusinesses"] = len(places)
    city.out["city"]["foodStreets"] = sorted({row[7] for row in places if row[7]})
    for level, column in (("areas", 5), ("wards", 6)):
        totals = Counter(row[column] for row in places)
        for i, place in enumerate(city.out[level]):
            place["food"] = totals[i]
    # Ages count back from the day each file was made, so an old file always gives the same answer.
    before = lambda date, years: f"{int(date[:4]) - years}{date[4:]}"
    rating = lambda e: e["RatingValue"] if e["RatingValue"].isdigit() else "-"
    record = lambda e: [e["BusinessName"].strip(), rating(e), e["RatingDate"], int(e["FHRSID"])]
    takeaways, theirs = ([e for e in v if e["BusinessType"] == TAKEAWAY] for v in (here, beside))

    def ages(list, date):
        """Rated takeaways by time since the rating: under 1 year, 1 to 3, 3 to 5, and over 5."""
        rated = [e["RatingDate"] for e in list if rating(e) != "-"]
        older = [len(rated), *(sum(d < before(date, years) for d in rated) for years in (1, 3, 5)), 0]
        return [a - b for a, b in zip(older, older[1:])]

    for x in city.out["areas"]:
        x["take"], x["shops"] = 0, []
    for x in city.out["wards"]:
        x["take"] = 0
    for e in takeaways:
        if not e.get("PostCode"):
            continue
        place = city.find(e.get("PostCode"))
        if place:
            area = city.out["areas"][place[0]]
            area["take"] += 1
            area["shops"].append(record(e))
            city.out["wards"][place[1]]["take"] += 1
    for x in city.out["areas"]:
        x["shops"].sort(key=lambda s: (s[1].replace("-", "9"), s[0].lower()))  # lowest first, unrated last

    low = sorted((e for e in shown if rating(e) in "012"), key=lambda e: (rating(e), e["BusinessName"].strip().lower()))
    old = [e for e in shown if rating(e) != "-" and e["RatingDate"] < before(made[0], 5)]
    old.sort(key=lambda e: (e["RatingDate"], e["BusinessName"].strip().lower()))

    def listed(e):
        return record(e) + [FOOD_KINDS.get(e["BusinessType"], "Other"), (city.find(e.get("PostCode")) or [None])[0]]

    unrated = json.loads((RAW / "food_cities.json").read_text())
    city.out["city"].update(
        take=len(takeaways),
        takeStreets=city.busiest(
            (" , ".join(e.get(f"AddressLine{i}") or "" for i in (1, 2, 3)), e["PostCode"]) for e in takeaways if e.get("PostCode")
        ),
        ratings={name: [Counter(map(rating, v))[r] for r in "543210-"] for name, v in zip(names, (takeaways, theirs))},
        ages={name: ages(v, date) for name, v, date in zip(names, (takeaways, theirs), made)},
        low=[listed(e) for e in low],
        old=[listed(e) for e in old],
        unrated=sorted(([name, percent(*n)] for name, n in unrated.items()), key=lambda x: -x[1]),
    )


GRADES = {"1": "Outstanding", "2": "Good", "3": "Requires improvement", "4": "Inadequate"}
CARD = {
    "Inclusion": "inclusion",
    "Curriculum and teaching": "curriculum and teaching",
    "Achievement": "achievement",
    "Attendance and behaviour": "attendance and behaviour",
    "Personal development and wellbeing": "personal development and wellbeing",
    "Early years (where applicable)": "early years",
    "Post-16 provision (where applicable)": "post-16",
    "Leadership and governance": "leadership and governance",
}
CARD_GRADES = ["Exceptional", "Strong standard", "Expected standard", "Needs attention", "Urgent improvement"]
GRADED = {
    "Latest OEIF quality of education": "quality of education",
    "Latest OEIF behaviour and attitudes": "behaviour and attitudes",
    "Latest OEIF personal development": "personal development",
    "Latest OEIF effectiveness of leadership and management": "leadership and management",
    "Latest OEIF early years provision (where applicable)": "early years",
    "Latest OEIF sixth form provision (where applicable)": "sixth form",
}
VISITS = {
    "School remains Good": "Remains good",
    "School remains Outstanding": "Remains outstanding",
    "School remains Good (Concerns) - S5 Next": "Remains good, with concerns",
    "School remains Outstanding (Concerns) - S5 Next": "Remains outstanding, with concerns",
    "Standards maintained": "Standards maintained",
    "Improved significantly": "Improved significantly",
    "Some aspects not as strong": "Some aspects not as strong",
}
CONCERNS = {"": None, "SM": "In special measures", "RSI": "Requires significant improvement", "SWK": "Serious weaknesses"}


def by_grade(r, areas, grades):
    """[grade, the areas given it] from best to worst, in Ofsted's words."""
    found = [(grades[r[k]] if isinstance(grades, dict) else r[k], name) for k, name in areas.items() if r[k] in grades]
    order = list(grades.values()) if isinstance(grades, dict) else grades
    return [[g, ", ".join(names)] for g in order if (names := [name for grade, name in found if grade == g])]


def inspections(city):
    """Each school's latest result, by number. The three kinds of result can't be compared, so nothing is ranked."""
    kinds = (
        ("Inspection start date", "Does the latest full inspection relate to the URN of the current school?"),
        (
            "Inspection start date of latest OEIF graded inspection",
            "Does the latest OEIF graded inspection relate to the URN of the current school?",
        ),
        ("Date of latest ungraded inspection", "Does the ungraded inspection relate to the URN of the current school?"),
    )
    found = {}
    for r in rows("ofsted.csv"):
        if not r["URN"] or r["URN"] in found:
            raise ValueError("Missing or duplicate Ofsted URN")
        city.out["city"]["ofstedDate"] = r["As at"]
        dated = []
        for i, (when, same) in enumerate(kinds):
            if r[when] and (i < 2 or r["Ungraded inspection overall outcome"]):
                dated.append(("-".join(reversed(r[when].split("/"))), i, r[same] == "Yes"))
        if not dated:
            found[r["URN"]] = None
            continue
        date, kind, same = max(dated)
        if kind == 0:
            result, concern = by_grade(r, CARD, CARD_GRADES), r["Category of concern"]
        elif kind == 1:
            overall = GRADES.get(r["Latest OEIF overall effectiveness"])
            result = [[overall, "overall"]] if overall else by_grade(r, GRADED, GRADES)
            concern = r["Latest OEIF category of concern"]
        else:
            result, concern = [[VISITS[r["Ungraded inspection overall outcome"]], ""]], ""
        assert result, r["School name"]
        found[r["URN"]] = {"d": date, "k": kind, "r": result, "c": CONCERNS[concern], "same": same}
    return found


def schools(city):
    """State primary, secondary and all-through schools with published pupil numbers, then the others Ofsted inspects."""
    out, others, meals, pupils = [], [], 0, 0
    city.out["independent"] = []
    census = {r["urn"]: r for r in rows("school_census.csv")}
    capacity = {r["urn"]: r for r in rows("school_capacity.csv")}
    inspected = inspections(city)
    phases = {r["URN"]: r["Ofsted phase"] for r in rows("ofsted.csv")}
    for r in rows("schools.csv"):
        if r["EstablishmentTypeGroup (name)"] == "Independent schools":
            place = city.find(r["Postcode"])
            city.out["independent"].append(
                {
                    "n": r["EstablishmentName"],
                    "w": place[1] if place else city.areas[city.index[r["LSOA (code)"]]]["w"],
                    "pupils": int(r["NumberOfPupils"]) if r["NumberOfPupils"] else None,
                }
            )
            continue
        kind = r["PhaseOfEducation (name)"]
        mainstream = kind in ("Primary", "Secondary", "All-through")
        # GIAS changes between monthly Ofsted releases. Match only the current URN.
        state = mainstream and r["EstablishmentTypeGroup (name)"] in (
            "Academies",
            "Free Schools",
            "Local authority maintained schools",
        )
        counted = state and r["URN"] in census
        if not state and r["URN"] not in inspected:
            continue
        area, place = city.index.get(r["LSOA (code)"]), city.find(r["Postcode"])
        [[x, y]] = city.to_map(np.array([[int(r["Easting"]), int(r["Northing"])]], float))
        school = {
            "n": r["EstablishmentName"], "k": kind if mainstream else phases[r["URN"]],
            "i": area, "w": place[1] if place else city.areas[area]["w"], "x": round(x), "y": round(y),
            "urn": r["URN"], "ofsted": inspected.get(r["URN"]),
        }  # fmt: skip
        if not counted:
            others.append(school)
            continue
        record = census[r["URN"]]
        eligible, n = int(record["eligible"]), int(record["pupils"])
        meals, pupils = meals + eligible, pupils + n
        match = capacity.get(r["URN"])
        out.append(
            school
            | {
                "performance": [int(record["pt_eligible"]), int(record["pt_pupils"])] if int(record["pt_pupils"]) else None,
                "eligible": eligible,
                "fsm": 100 * eligible / n,
                "pupils": n,
                "places": int(r["SchoolCapacity"]) if r["SchoolCapacity"] else None,
                "capacity": [int(match["places"]), int(match["roll"])] if match else None,
            }
        )
    city.out["schools"], city.out["otherSchools"] = out, others
    city.out["city"].update(
        fsm=100 * meals / pupils,
        eligible=meals,
        schoolPupils=pupils,
        censusSchools=len(census),
        censusEligible=sum(int(r["eligible"]) for r in census.values()),
        censusPupils=sum(int(r["pupils"]) for r in census.values()),
    )
    current = {s["urn"] for s in out + others}
    if not current.intersection(inspected):
        raise ValueError("No Ofsted identifiers match the open school register")
    if retired := inspected.keys() - current:
        print(f"Ofsted identifiers outside the current school register: {', '.join(sorted(retired))}")


def flood(city):
    """Addresses where the land around has a high, medium or low chance of flooding, from rivers, the sea or rain.

    floodrisk.js has them for each postcode in the order of the search list: 0 for none, or None if the file has no entry.
    """
    risk, listed, own = defaultdict(lambda: [0, 0, 0]), Counter(), {}
    for r in rows("flood.csv"):
        if place := city.find(r["Postcode"]):
            here = [int(r[k]) for k in ("HIGH_CNT", "MED_CNT", "LOW_CNT")]
            own[r["Postcode"].replace(" ", "")] = here if any(here) else 0
            listed.update(("city", ("area", place[0]), ("ward", place[1])))
            for key in ("city", ("area", place[0]), ("ward", place[1])):
                for i, k in enumerate(("HIGH_CNT", "MED_CNT", "LOW_CNT")):
                    risk[key][i] += int(r[k])
    for key, x in city.everywhere():
        x["risk"], x["flood"] = risk[key], sum(risk[key][:2])
        x["floodEach"] = round(x["flood"] / listed[key], 2)
    city.floods = [own.get(code) for code in city.postcodes]


def broadband(city):
    """Homes that could order gigabit broadband, and how many couldn't get 30 or 10 megabits a second."""
    counts = defaultdict(lambda: [0, 0, 0, 0])
    mapping = output_areas.geography(build.RAW)
    ward_index = {w["c"]: i for i, w in enumerate(city.wards)}
    data = list(rows("broadband.csv"))
    england = [r for r in data if r["output_area"] == "England"]
    if len(england) != 1 or not 0 <= int(england[0]["gigabit"]) <= int(england[0]["homes"]) or not int(england[0]["homes"]):
        raise ValueError("Invalid Ofcom England residential counts")
    city.out["city"]["gigaEngland"] = round(100 * int(england[0]["gigabit"]) / int(england[0]["homes"]), 1)
    local = (r for r in data if r["output_area"] != "England")
    for r in output_areas.residential(local, mapping):
        area = city.index.get(r["lsoa"])
        if area is None:
            continue
        ward = ward_index[mapping[r["output_area"]][1]]
        for key in ("city", ("area", area), ("ward", ward)):
            for i, k in enumerate(output_areas.FIELDS):
                counts[key][i] += int(r[k])
    for key, x in city.everywhere():
        homes, gigabit, *slow = counts[key]
        if not homes:
            raise ValueError(f"No Ofcom residential premises for {key}")
        # Rounded down near the top, so that 100% always means every home.
        x["giga"] = min(99.9, round(100 * gigabit / homes, 1)) if gigabit < homes else 100
        x["online"] = [homes, *slow]


# Not open to everyone, or mostly clothes.
NOT_FOOD_SHOPS = {"Costco", "Makro", "Asda Living", "Marks and Spencer Outlet", "Marks and Spencer Clothing"}
ACROSS_THE_RIVER = {WIRRAL, CHESHIRE_WEST, FYLDE, BLACKPOOL}  # the first two over the Mersey, the others over the Ribble
CHAINS = {"The Co-operative Group": "Co-op", "Marks and Spencer": "M&S", "Sainsburys": "Sainsbury’s"}
SMALL_SHOP = "< 3,013 ft2 (280m2)"
DISCOUNT = {"Aldi", "Lidl"}
# Spelling mistakes in the source, and addresses that don't say where the shop is.
SHOP_STREETS = {
    "Prestcot Road": "Prescot Road",
    "Aighburth Road": "Aigburth Road",
    "Longmore Lane": "Longmoor Lane",
    "Overton Street Edge Hill": "Overton Street",
    "Regent House": "Prescot Road",
    "Sainsburys Centre": "Woolton",
    "Mark Rake Lane": "Mark Rake",
    "Meol Cop Centre": "Meols Cop Centre",
    "Southport, Meols Cop": "Meols Cop",
    "St .Georges Place": "St Georges Place",
    "Marine Dr, Southport": "Marine Drive",
    "Pendle Dr, Litherland, Liverpool L21 0JN": "Pendle Drive",
}


def supermarkets(city):
    """Straight-line distances from every postcode to the nearest larger chain supermarket, and to an Aldi or Lidl.

    Under 280 square metres is a convenience shop, which the trading laws and the source both treat separately.
    """
    across = city.across
    found = [r for r in rows("shops.csv") if r["size_band"] != SMALL_SHOP and r["fascia"] not in NOT_FOOD_SHOPS]
    on_map = city.to_map(np.array([[float(r["bng_e"]), float(r["bng_n"])] for r in found]))
    found = [r for r, p in zip(found, on_map) if across.distance(shapely.Point(p)) > 0]
    shops = np.array([[float(r["bng_e"]), float(r["bng_n"])] for r in found])
    codes, points, members = city.points_by_place()
    away = np.hypot(*(points[:, None] - shops[None]).transpose(2, 0, 1))
    cheap = np.array([r["retailer"] in DISCOUNT for r in found])
    # Only the shops that could appear on a page: one of the five nearest to somewhere, or the nearest Aldi or Lidl.
    order = away.argsort(1)
    kept = sorted({*order[:, :5].flat, *np.where(cheap, away, np.inf).argmin(1)})
    found, shops, away, cheap = [found[i] for i in kept], shops[kept], away[:, kept], cheap[kept]
    nearest, discount = away.min(1), np.where(cheap, away, np.inf).min(1)

    for key, x in city.everywhere():
        some = members[key]
        x["market"], x["discount"] = (round(float(np.median(d[some]))) for d in (nearest, discount))
        if key[0] == "area":
            typical = np.median(away[some], 0)
            x["markets"] = [[int(j), round(float(typical[j]))] for j in typical.argsort()[:5]]

    def name(r):
        return "The Food Warehouse" if r["fascia"] == "The Food Warehouse" else CHAINS.get(r["retailer"], r["retailer"])

    def street(r):
        where = re.sub(r"^((Msu|Unit|Units) \S+ )?([\d/-]+[A-Za-z]?,? )?", "", r["add_one"].strip())
        where = re.sub(r"\bRd$", "Road", where.replace("'", "’").replace("St. ", "St "))
        return SHOP_STREETS.get(where, where)

    corner = points.min(0)
    inside = [city.outline.contains(shapely.Point(p)) for p in shops]
    city.out["markets"] = [
        {"n": name(r), "at": street(r), "e": round(e), "s": round(n), "x": round(x), "y": round(y)}
        | {"in": here, "cheap": bool(c)}
        for r, (e, n), (x, y), here, c in zip(found, shops - corner, city.to_map(shops), inside, cheap)
    ]
    city.out["city"]["marketDate"] = periods.words(found[0]["as_at"])
    city.out["city"]["marketFar"] = percent(int((nearest > 1000).sum()), len(codes))
    # Metres east and north of the corner, as three characters each, in the order of the search list.
    assert (points - corner).max() < 36**3
    city.points = "".join(np.base_repr(int(v), 36).zfill(3) for p in points - corner for v in p)


# Capital letters lost or gained when a name in capitals is written normally.
PHARMACY_NAMES = {
    r"\bSk\b": "SK",
    r"\bHc\b": "HC",
    r"\bInstore\b": "In-store",
    r"\bAnd\b": "and",
    " Ltd$": "",
    r"\bMccanns": "McCanns",
    r"\bMcdonn": "McDonn",
    r"\bMckeev": "McKeev",
    r"’S\b": "’s",
}
NEAREST = 3  # listed for each area


def pharmacy_name(name):
    name = name.replace("'", "’").title()
    for wrong, right in PHARMACY_NAMES.items():
        name = re.sub(wrong, right, name)
    return name


def services(city):
    """Straight-line distances from postcode centres to nearby services, stations and schools.

    A place is put in the middle of its own postcode, except for banks, stations and schools, which have their own coordinates.
    """
    grid = {}
    with zipfile.ZipFile(RAW / "codepo.zip") as z:
        for letters in ("l", "pr", "wa", "wn"):
            for r in csv.reader(io.TextIOWrapper(z.open(f"Data/CSV/{letters}.csv"), "utf-8")):
                if r[1] != "90":
                    grid[r[0].replace(" ", "")] = int(r[2]), int(r[3])
    grid["L38EW"] = 334910, 390790  # Central Library, whose postcode isn't in the file. From its OpenStreetMap position

    pharmacies, offices, branches = (list(rows(f"{name}.csv")) for name in ("pharmacies", "post_offices", "branches"))
    on_map = np.array([build.local(float(r["lon"]), float(r["lat"])) for r in branches])
    known, positions = list(grid), np.array(list(grid.values()), float)
    beside = lambda at: known[np.hypot(*(positions - at).T).argmin()]  # a bank's nearest postcode, to tell branches apart
    with (RAW / "stations.csv").open(encoding="utf-8") as f:
        stations = list(csv.DictReader(f))
    year = max(k for k in stations[0] if "/" in k)
    assert any(r["council"] == "Knowsley" for r in stations), "Refresh stations.csv with pipeline/fetch.py"
    places = {
        "rail": [
            (r["station"].removesuffix(" (Merseyside)"), "", (int(r["easting"]), int(r["northing"])))
            for r in stations
            if r["council"] not in {"Wirral", "Cheshire West and Chester", "Fylde", "Blackpool"}
            and r[year].isdigit()
            and int(r[year]) > 0
        ],
        "bank": [(r["name"].replace("'", "’"), beside(at), at) for r, at in zip(branches, city.to_grid(on_map))],
        "post": [
            (re.sub(r" \(.*\)$", "", r["name"]).replace(" And ", " and "), r["postcode"])
            for r in offices
            if r["parcels_only"] == "0"
        ],
        "pharmacy": [(pharmacy_name(r["name"]), r["postcode"]) for r in pharmacies],
        "library": [(name, code) for p in PLACES.values() for name, code in p.libraries.items()],
    }
    with (RAW / "schools.csv").open(encoding="utf-8") as f:
        schools = list(csv.DictReader(f))
    assert any(r["council"] == "Lancashire" for r in schools), "Refresh schools.csv with pipeline/fetch.py"
    details = {}
    for phase in ("Primary", "Secondary"):
        nearby = places[phase.lower()] = []
        for r in schools:
            if r["PhaseOfEducation (name)"] not in (phase, "All-through"):
                continue
            if not school_site(r):
                continue
            name, code = r["EstablishmentName"], r["Postcode"]
            nearby.append((name, code, (int(r["Easting"]), int(r["Northing"]))))
            faith = r["ReligiousCharacter (name)"]
            notes = [faith] if faith not in ("", "None", "Does not apply") else []
            if r["OfficialSixthForm (name)"] == "Has a sixth form":
                notes.append("Sixth form")
            details[name, code.replace(" ", "")] = notes
    codes, points, members = city.points_by_place()
    corner = points.min(0)
    out = city.out["services"] = {}
    for kind, found in places.items():
        found = [(name, code, *(at or [grid.get(code.replace(" ", ""))])) for name, code, *at in found]
        lost = [f for f in found if f[2] is None and city.find(f[1])]
        assert not lost, lost
        found = [f for f in found if f[2] is not None]
        spots = np.array([f[2] for f in found], float)
        inside = np.array([city.outline.contains(shapely.Point(p)) for p in spots])
        this_side = np.array([city.across.distance(shapely.Point(p)) > 0 for p in city.to_map(spots)])
        away = np.hypot(*(points[:, None] - spots[None]).transpose(2, 0, 1))
        away[:, ~this_side] = np.inf
        kept = sorted({*away.argsort(1)[:, :NEAREST].flat, *np.where(inside)[0]})
        found, spots, away, inside = [found[i] for i in kept], spots[kept], away[:, kept], inside[kept]
        nearest = away.min(1)
        for key, x in city.everywhere():
            some = members[key]
            x[kind] = round(float(np.median(nearest[some])))
            if key[0] == "area":
                typical = np.median(away[some], 0)
                x.setdefault("near", {})[kind] = [[int(j), round(float(typical[j]))] for j in typical.argsort()[:NEAREST]]
        out[kind] = [
            {"n": name, "at": code.replace(" ", ""), "e": round(e), "s": round(n), "x": round(x), "y": round(y), "in": bool(here)}
            for (name, code, _), (e, n), (x, y), here in zip(found, spots - corner, city.to_map(spots), inside)
        ]
        if kind in ("primary", "secondary"):
            for school in out[kind]:
                school["notes"] = details[school["n"], school["at"]]
        city.out["city"][f"{kind}Far"] = percent(int((nearest > 1000).sum()), len(codes))
        city.out["city"][f"{kind}Count"] = int(inside.sum())
    city.out["city"]["postDate"] = periods.words(offices[0]["as_at"])
    city.out["city"]["pharmacyDate"] = periods.words(pharmacies[0]["as_at"])


# The Department for Transport's codes for who was hurt, in the order the site shows them. The rest are "other".
ROAD_USERS = [{9, 8}, {0}, {1}, {2, 3, 4, 5, 23, 97}, "e-scooter", {10, 11}, {19, 20, 21, 98}]
ROAD_EDGE = 20  # metres. Many areas and wards meet in the middle of a main road
NEAR_SCHOOL = 200  # metres, in a straight line


def road_user(r):
    kind = "e-scooter" if r["escooter"] == "1" else int(r["type"])
    return next((i for i, k in enumerate(ROAD_USERS) if k == kind or isinstance(k, set) and kind in k), len(ROAD_USERS))


def school_site(r):
    return (
        r["PhaseOfEducation (name)"] in ("Primary", "Secondary", "All-through")
        and r["EstablishmentTypeGroup (name)"] in ("Academies", "Free Schools", "Local authority maintained schools")
        and r["Easting"].isdigit()
        and r["Northing"].isdigit()
        and 0 < int(r["Easting"]) < 700000
        and 0 < int(r["Northing"]) < 1300000
    )


def road_injuries(city):
    """People police recorded as hurt on the roads over three years, from the Department for Transport.

    The borough counts each person once. An area or ward counts everyone hurt in it or within 20 metres of its edge, so
    someone hurt on a road between two areas is in both. Never add areas or wards up.
    """
    table = list(rows("roads.csv"))
    spots = np.array([[float(r["easting"]), float(r["northing"])] for r in table])
    on_map = city.to_map(spots)
    points, map_points = shapely.points(spots), shapely.points(on_map)
    outlines = {
        f["properties"]["WD26CD"]: build.to_local(build.shape(f["geometry"])) for f in build.features("wards.json", "LAD26CD")
    }

    who = np.array([road_user(r) for r in table])
    severity = np.array([int(r["severity"]) for r in table])
    for key, x in city.everywhere():
        if key == "city":
            inside = np.ones(len(table), bool)
        elif key[0] == "area":
            inside = shapely.dwithin(points, city.shapes[key[1]], ROAD_EDGE)
        else:
            inside = shapely.dwithin(map_points, outlines[city.wards[key[1]]["c"]], ROAD_EDGE * build.METRE)
        x["hurt"], x["hurtBadly"] = int(inside.sum()), int((inside & (severity < 3)).sum())
        # How badly people were hurt is split by travel for the borough only. In one area it could describe one person.
        x["hurtWho"] = [int((inside & (who == i)).sum()) for i in range(len(ROAD_USERS) + 1)]
        if key == "city":
            x["hurtBadlyWho"] = [int((severity[who == i] < 3).sum()) for i in range(len(ROAD_USERS) + 1)]

    # The register contains open establishments in both boroughs and adjacent districts.
    with (RAW / "schools.csv").open(encoding="utf-8") as f:
        register = list(csv.DictReader(f))
    city.out["city"]["schoolRegister"] = school_register.signature(register)
    city.out["city"]["schoolDate"] = register[0]["register_date"]
    schools = [r for r in register if school_site(r)]
    near = {r["URN"]: shapely.dwithin(points, shapely.Point(int(r["Easting"]), int(r["Northing"])), NEAR_SCHOOL) for r in schools}
    order = sorted(schools, key=lambda r: (-int(near[r["URN"]].sum()), r["EstablishmentName"]))
    worst = {r["collision"]: at for r, at in zip(table, on_map) if int(r["severity"]) < 3}
    years = sorted({int(r["year"]) for r in table})
    city.out["city"].update(
        killed=int((severity == 1).sum()), hurtChildren=sum(int(r["child"]) for r in table),
        hurtYears=[[y, sum(int(r["year"]) == y for r in table)] for y in years],
        hurtHours=[sum(int(r["hour"]) // 3 == i for r in table) for i in range(8)],
        hurtNearSchool=int(np.any(list(near.values()), 0).sum()),
        hurtSchools=[[s["EstablishmentName"], s["URN"], int(near[s["URN"]].sum())] for s in order[:5]],
    )  # fmt: skip
    city.out["roads"] = sorted({(round(x), round(y)) for x, y in worst.values()})


def banks(city):
    """Official yearly counts, rounded to 5 by the source, and the named branches on OpenStreetMap."""
    with (RAW / "banks.csv").open(encoding="utf-8") as f:
        table = list(csv.DictReader(f))
    counts = lambda place: [[int(r["year"]), int(r["banks"]), int(r["societies"])] for r in table if r["place"] == place]
    city.out["city"].update(banks=counts(HERE.name), banksEngland=counts("England"))
    outlines = {f["properties"]["LSOA21CD"]: build.shape(f["geometry"]) for f in build.features("lsoa_wgs84.json")}
    branches = []
    with (RAW / "branches.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            at = float(r["lon"]), float(r["lat"])
            inside = [i for code, i in city.index.items() if outlines[code].contains(shapely.Point(at))]
            if inside:
                x, y = build.local(*at)
                branches.append({"n": r["name"], "i": inside[0], "x": round(x), "y": round(y)})
    city.out["banks"] = branches


def gp_name(code, name):
    for short, full in {r"MED\b": "MEDICAL", r"CTRE?\b": "CENTRE", "@": "AT"}.items():
        name = re.sub(short, full, name)
    return HERE.gp_names.get(code) or name.title().replace("Gp ", "GP ").replace(" At ", " at ")


def gps(city):
    """Patients for each full-time GP. GPs in training aren't counted."""
    everyone, here, out = [], [], []
    grid = {r[0].replace(" ", ""): [int(r[2]), int(r[3])] for r in build.code_point()}
    for r in rows("gps.csv"):
        place, patients = city.find(r["postcode"]), int(r["patients"])
        posts = float(r["gps"]) if r["gps"] != "NA" else 0
        # City and England totals use every practice that reported a GP, however few hours they work.
        if posts:
            everyone.append((patients, posts))
            if place:
                here.append((patients, posts))
        if not place:
            continue
        # One practice's figure needs hours reported for all its GPs, adding up to at least one full-time post.
        note = "Not reported" if not posts else "Partly estimated" if r["source"] != "Fully provided" else ""
        note = note or ("Under 1" if posts < 1 else "")
        [[x, y]] = city.to_map(np.array([grid[r["postcode"].replace(" ", "")]], float))
        out.append({
            "n": gp_name(r["code"], r["name"]), "p": r["postcode"], "patients": patients, "gps": note or round(posts, 1),
            "each": None if note else round(patients / posts), "i": place[0], "x": round(x), "y": round(y), "ods": r["code"],
        })  # fmt: skip
    each = lambda practices: round(sum(p for p, _ in practices) / sum(g for _, g in practices))
    city.out["gps"] = sorted(out, key=lambda s: s["n"].removeprefix("The "))
    city.out["city"].update(gps=each(here), gpsEngland=each(everyone))


COMPANIES = {
    "William Hill Organization Limited": "William Hill",
    "Done Brothers (Cash Betting) Limited": "Betfred",
    "Ladbrokes Betting & Gaming Limited": "Ladbrokes and Coral",
    "Power Leisure Bookmakers Limited": "Paddy Power",
    "David Pluck (North West) Limited": "David Pluck",
    "Boylesports (UK) Limited": "BoyleSports",
    "Betting Shop Operations Limited": "JenningsBet",
    "Megabet UK Limited": "Betzone",
}


def betting(city):
    """Betting shops on the Gambling Commission's register. Some addresses are listed more than once."""
    shops, listed, entries = {}, {}, 0
    with (RAW / "gambling.csv").open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["Local Authority"] != HERE.council or r["Premises Activity"] != "Betting Shop":
                continue
            entries += 1
            company = COMPANIES[r["Account Name"]]
            # The shop's name comes first, then its address, sometimes both in one field.
            name, address = r["Address Line 1"], r["Address Line 2"]
            address = " ".join((address or name.partition(",")[2]).split())
            address = address.title() if address.isupper() else address
            number = re.search(r"\d+", address)
            key = r["Postcode"].upper(), number[0] if number else address.lower()
            if number:  # one shop can be listed again under a second postcode
                key = listed.setdefault((company, number[0], address.lower()), key)
            brand = company if "and" not in company else "Coral" if "Coral" in name else "Ladbrokes"
            shops.setdefault(key, {"address": address, "names": [], "companies": set()})
            shops[key]["names"] += [brand] if brand not in shops[key]["names"] else []
            shops[key]["companies"].add(company)

    for x in city.out["wards"]:
        x["betting"] = []
    companies = Counter()
    for (postcode, _), shop in shops.items():
        ward = city.find(postcode)[1]
        city.out["wards"][ward]["betting"].append([" and ".join(shop["names"]), shop["address"]])
        companies.update(shop["companies"])
    for x in city.out["wards"]:
        x["betting"].sort()
        x["bets"] = len(x["betting"])
    main = set(sorted(companies, key=companies.get)[-3:])
    city.out["city"].update(
        bets=len(shops),
        betEntries=entries,
        betCompanies=companies.most_common(),
        betMain=sum(bool(shop["companies"] & main) for shop in shops.values()),
        betStreets=city.busiest((shop["address"], postcode) for (postcode, _), shop in shops.items()),
    )


def overflow_name(name):
    """The water company's name for an overflow, without its reference numbers and abbreviations."""
    name = re.sub(r"\s*\((Site ID|SEF|\d|in |[^)]*Emergency)[^()]*(\)|$)", "", name).strip()
    name = re.sub(r" (CSO|SO|Storm Sewer overflow|(OPC )?Combined Sewer Overflow)$", "", name)
    name = re.sub(r"^O/[Ss] ", "Outside ", name).removesuffix(" in Footpath")
    if works := re.fullmatch(r"(.+) WwTW", name):
        return f"{works[1].title()} sewage works"
    name = re.sub(r" (PS|(Sewage )?[Pp]umping [Ss]tation)$", " pumping station", name)
    return name.title() if name.isupper() else name


def sewage(city):
    """Storm overflows inside the boundary that empty into the borough's chosen waters, grouped by where they come out."""
    with zipfile.ZipFile(RAW / "overflows.zip") as z:
        name = next(n for n in z.namelist() if n.endswith("all water and sewerage companies.xlsx"))
        table = list(build.table(io.BytesIO(z.read(name)), "United Utilities", "Unique ID"))
    column = lambda start: next(k for r in table for k in r if k.startswith(start))
    outlet, water, title, kind, hours, spills, watched = map(
        column,
        (
            "Outlet",
            "Receiving Water",
            "Site Name\n(WaSC",
            "Storm Discharge Asset",
            "Total Duration",
            "Counted spills",
            "EDM Operation -\n%",
        ),
    )
    kinds = {"Inlet SO at WwTW": ", inlet", "Storm tank at WwTW": ", storm tank"}
    found = defaultdict(list)
    for r in table:
        grid = re.fullmatch(r"S([JD])(\d{5})(\d{5})", r.get(outlet, "").replace(" ", ""))
        if not grid or HERE.water not in r.get(water, "").upper():
            continue
        place = 300000 + int(grid[2]), {"J": 300000, "D": 400000}[grid[1]] + int(grid[3])
        if city.outline.contains(shapely.Point(place)):
            label = overflow_name(r[title]) + kinds.get(r[kind], "")
            if float(r[watched]) < 90:  # the return treats this as incomplete, so the true figures could be higher
                label += f" (monitored {float(r[watched]):.0f}% of the year)"
            found[place].append([label, int(r[spills]), round(float(r[hours]) * 24, 1)])
    found = dict(sorted(found.items(), key=lambda f: sum(p[2] for p in f[1])))  # the longest are drawn on top
    points = city.to_map(np.array(list(found), float))
    city.out["overflows"] = [
        {"x": round(x), "y": round(y), "pipes": sorted(pipes, key=lambda p: -p[2])}
        for (x, y), pipes in zip(points, found.values())
    ]


def stations(city):
    """Estimated entries and exits at each station. Local tickets are only included from 2008/09."""
    table = list(rows("stations.csv"))
    years = [y for y in table[0] if "/" in y and y >= "2008"]
    used = lambda r, year: 0 if r[year] == "[z]" else int(r[year])  # [z] is before the station opened
    latest = lambda some: sum(used(r, years[-1]) for r in some)
    # The source shares one city centre estimate between four stations in fixed proportions, so they stay together.
    centre = latest(r for r in table if r["station"] in HERE.centre)
    points = city.to_map(np.array([[int(r["easting"]), int(r["northing"])] for r in table], float))
    city.out["stations"] = [
        {"n": r["station"].replace(" (Merseyside)", ""), "used": None if r["station"] in HERE.centre else latest([r])}
        | {"x": round(x), "y": round(y)}
        for r, (x, y) in zip(table, points)
    ]
    city.out["city"].update(
        stations=latest(table), centre=centre, stationYears=[[y, sum(used(r, y) for r in table)] for y in years]
    )


def census_2011(city):
    """Sum 2011 Census counts for whole predecessors of each 2021 area."""
    fields = {
        "carsBase": "All categories: Car or van availability",
        "tenureBase": "All households",
        "nocar": "No cars or vans in household",
        "private": "Private rented",
        "social": "Social rented",
        "owned": "Owned",
    }
    old = defaultdict(dict)
    for name in ("census2011_cars.csv", "census2011_tenure.csv"):
        for r in rows(name):
            code, label = r["GEOGRAPHY_CODE"], r["CELL_NAME"]
            if label in old[code]:
                raise ValueError(f"Duplicate 2011 Census cell: {code} {label}")
            old[code][label] = int(r["OBS_VALUE"])

    def counts(codes):
        totals = {key: sum(old[c][label] for c in codes) for key, label in fields.items()}
        if min(totals["carsBase"], totals["tenureBase"]) <= 0:
            raise ValueError(f"Invalid 2011 Census denominator for {codes}")
        return totals

    came_from, became = defaultdict(set), defaultdict(set)
    for f in json.loads((RAW / "lsoa_changes.json").read_text())["features"]:
        before, after = f["attributes"]["LSOA11CD"], f["attributes"]["LSOA21CD"]
        came_from[after].add(before)
        became[before].add(after)

    # The lookup and both tables cover the same two boroughs. A lost merger
    # predecessor would otherwise leave a plausible but incomplete denominator.
    if set(became) != {code for code in old if code.startswith("E01")}:
        raise ValueError("2011 Census areas disagree with the ONS boundary lookup")
    for area, target in zip(city.areas, city.out["areas"], strict=True):
        code = area["c"]
        before = came_from[code]
        if not before:
            raise ValueError(f"Missing ONS boundary lookup for {code}")
        if any(len(became[c]) > 1 for c in before):
            target["census2011"] = None
        elif before == {code} or len(before) > 1:
            target["census2011"] = counts(before)
        else:
            raise ValueError(f"Unrecognised 2011 boundary mapping for {code}")

    borough = counts([CITY])
    city.out["cityThen"] = [
        round(100 * borough[key] / borough["carsBase" if key == "nocar" else "tenureBase"], 1)
        for key in ("nocar", "private", "social", "owned")
    ]


def ranks_and_years(city):
    """Each area's place among all areas in England for deprivation, and the city's typical price each year."""
    imd = {r["LSOA code (2021)"]: r for r in build.table(RAW / "imd.xlsx", "IMD25", "LSOA code")}
    rank = next(k for k in next(iter(imd.values())) if "Rank" in k)
    city.out["rank"], city.out["ranked"] = [int(imd[a["c"]][rank]) for a in city.areas], len(imd)
    sales_years(city)


def sales_years(city):
    """Sale histories alone use the published postcode index, not the deprivation workbook."""
    city_years, area_years, city_types, area_types = sale_history.histories(
        rows("sales.csv"), {pc: area for pc, (area, _) in city.postcodes.items()}, len(city.areas), NOW[1], periods.SALES_YEAR
    )
    city.out["years"], city.out["yearTypes"] = city_years, city_types
    for area, years, types in zip(city.out["areas"], area_years, area_types, strict=True):
        area["years"], area["yearTypes"] = years, types


def main():
    published_cpi = sales_provenance.cpi_publication(RAW)
    try:
        old = built("facts")
    except FileNotFoundError:
        old = None
    if not published_cpi and ((RAW / "cpi.json").exists() or (old and 4 in sales_provenance.repeat_lengths(old))):
        raise ValueError("Real repeat-sale figures require a verified official monthly CPI cache")
    city = City()
    for step in (
        ward_areas,
        ward_house_ages,
        ward_fuel_poverty,
        council_tax,
        buy_to_let,
        sold_twice,
        new_builds,
        people,
        census_detail.detail,
        residents,
        claimants,
        energy,
        life_expectancy,
        crime,
        stops,
        fires,
        food,
        on_street,
        schools,
        flood,
        broadband,
        road_injuries,
        supermarkets,
        services,
        banks,
        gps,
        betting,
        sewage,
        stations,
        census_2011,
        ranks_and_years,
    ):
        step(city)
        print(step.__name__.replace("_", " "))
    if published_cpi:
        city.out["repeatCpiPublication"] = published_cpi
    if published := sales_provenance.publication(RAW):
        city.out["salesPublication"] = published
    print(f"food: {build.write(HERE.path + 'food', city.directory) / 1e6:.2f} MB")
    periods.write()
    print(f"on street: {build.write(HERE.path + 'onstreet', city.on_street) / 1e6:.2f} MB")
    build.write(HERE.path + "streetshared", street_shared_asset(city, city.out.get("salesPublication")))
    print(f"points: {build.write(HERE.path + 'points', city.points) / 1e6:.2f} MB")
    print(f"flood risk: {build.write(HERE.path + 'floodrisk', city.floods) / 1e6:.2f} MB")
    print(f"facts: {build.write(HERE.path + 'facts', city.out) / 1e6:.2f} MB")


if __name__ == "__main__":
    each(main)
