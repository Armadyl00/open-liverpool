"""Download every source file into raw/. Existing files are kept; delete one to refresh it."""

import argparse
import csv
import datetime
import hashlib
import io
import json
import re
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from itertools import chain
from pathlib import Path
from urllib.parse import urljoin

import osmium
import output_areas as geography
import periods
import ratings
import releases
import requests
import school_register as gias
from build import energy_area, energy_sheet, positive_energy, regional_bill, table
from places import PLACES

RAW = Path(__file__).resolve().parent.parent / "raw"
ARC = "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services"
LSOA = f"{ARC}/LSOA_2021_EW_BFE_V10_RUC/FeatureServer/3/query"
OA_WARDS = f"{ARC}/OA21_WD26_LAD26_EW_LU/FeatureServer/0/query"
WARD = f"{ARC}/WD_DEC_2026_UK_BFC/FeatureServer/0/query"
OSM = "https://download.geofabrik.de/europe/united-kingdom/england/merseyside-latest.osm.pbf"
WARD_SEATS = f"{ARC}/WD26_PCON24_LAD26_CTYUA26_UK_LU/FeatureServer/0/query"
SEATS = f"{ARC}/Westminster_Parliamentary_Constituencies_July_2024_Boundaries_UK_BFC/FeatureServer/0/query"
COUNCILLORS = "https://opencouncildata.co.uk/csv2.php"
MEMBERS = "https://members-api.parliament.uk/api/Location/Constituency/Search"
CPI = "https://www.ons.gov.uk/economy/inflationandpriceindices/timeseries/d7bt/mm23/data"
GOV = "https://assets.publishing.service.gov.uk/media"
NAMES = [p.name for p in PLACES.values()]
CODES = [p.code for p in PLACES.values()]
LIFE_EXPECTANCY = (
    "https://www.ons.gov.uk/file?uri=/peoplepopulationandcommunity/healthandsocialcare/"
    "healthandlifeexpectancies/datasets/healthstatelifeexpectancyestimatesformiddlelayersuperoutputareasenglandandwales/"
    "2019to2023/hslemsoa.xlsx"
)
STATION_COUNCILS = NAMES + [
    "Knowsley",
    "St. Helens",
    "Wirral",
    "Halton",
    "Cheshire West and Chester",
    "Wigan",
    "Blackpool",
    "Chorley",
    "Fylde",
    "Preston",
    "South Ribble",
    "West Lancashire",
]
# Every file holds all the boroughs. build.py and facts.py pick out the one they are working on.
IN_LSOA = " OR ".join(f"LSOA21NM LIKE '{name} %'" for name in NAMES)
IN_CODES = "('" + "','".join(CODES) + "')"


def lsoa(sr):
    return LSOA, {"where": IN_LSOA, "outFields": "LSOA21CD,LSOA21NM", "outSR": sr, "f": "geojson"}


def wards(where, **extra):
    return WARD, {"where": where, "outFields": "WD26CD,WD26NM,LAD26CD", "outSR": 4326, "f": "geojson", **extra}


def census2011(table):
    return f"https://www.nomisweb.co.uk/api/v01/dataset/{table}.data.csv", {
        "date": "latest",
        "geography": ",".join(f"{c},{c}TYPE298" for c in CODES),
        "measures": 20100,
        "rural_urban": 0,
        "select": "GEOGRAPHY_CODE,CELL_NAME,OBS_VALUE",
    }


SOURCES = {
    "lsoa_wgs84.json": lsoa(4326),
    "lsoa_bng.json": lsoa(27700),
    "wards.json": wards(f"LAD26CD IN {IN_CODES}"),
    **{
        f"land_{c}.json": wards(f"LAD26CD='{c}'", maxAllowableOffset=0.0002)
        for c in sorted({c for p in PLACES.values() for c in p.beside})
    },
    **{
        f"{t}.zip": (f"https://www.nomisweb.co.uk/output/census/2021/census2021-{t}.zip", {})
        for t in (
            "ts001",
            "ts003",
            "ts007a",
            "ts021",
            "ts024",
            "ts030",
            "ts037",
            "ts037asp",
            "ts038",
            "ts039",
            "ts045",
            "ts052",
            "ts054",
        )
    },
    "imd.xlsx": (f"{GOV}/691dece32c6b98ecdbc500d5/File_1_IoD2025_Index_of_Multiple_Deprivation.xlsx", {}),
    "fuel.xlsx": (f"{GOV}/6a02febf81a251700a20b42a/fuel-poverty-sub-regional-2026-2024-data-tables.xlsx", {}),
    "life_expectancy.xlsx": (LIFE_EXPECTANCY, {}),
    # Domestic electricity and gas use for small areas, then for councils, then average bills for regions (DESNZ)
    "electricity_areas.xlsx": (f"{GOV}/6b223d851be320b21c290e8a/LSOA_domestic_elec_2010-2025.xlsx", {}),
    "gas_areas.xlsx": (f"{GOV}/6b224665151adcdc01d0c87c/LSOA_domestic_gas_2010-2025.xlsx", {}),
    "electricity_councils.xlsx": (
        f"{GOV}/6b223eb9e5a4867a05ed26e2/Subnational_electricity_consumption_statistics_2005-2025.xlsx",
        {},
    ),
    "gas_councils.xlsx": (f"{GOV}/6b224945151adcdc01d0c87d/Subnational_gas_consumption_statistics_2005-2025.xlsx", {}),
    "electricity_bills.xlsx": (f"{GOV}/6b22a540963d6bb841d0c964/table_223.xlsx", {}),
    "gas_bills.xlsx": (f"{GOV}/6b22ab8ffb80a545f4290f8b/table_233.xlsx", {}),
    "bands.zip": (f"{GOV}/6ab25147a9c3d267bcccecc1/CTSOP_1_1.zip", {}),
    "lsoa_changes.json": (
        f"{ARC}/LSOA11_LSOA21_LAD22_EW_LU_v5/FeatureServer/0/query",
        {"where": f"LAD22CD IN {IN_CODES}", "outFields": "LSOA11CD,LSOA21CD", "f": "json"},
    ),
    **{
        f"census2001_{name}.csv": (
            f"https://www.nomisweb.co.uk/api/v01/dataset/NM_{table}_1.data.csv",
            {"date": "latest", "geography": ",".join(CODES), "measures": 20100, "select": f"GEOGRAPHY_CODE,{field},OBS_VALUE"},
        )
        for name, table, field in (("cars", 1625, "CELL_NAME"), ("tenure", 1626, "C_TENHUK11_NAME"))
    },
    "census2011_tenure.csv": census2011("NM_619_1"),
    "census2011_cars.csv": census2011("NM_621_1"),
    "built.zip": (f"{GOV}/6aa93b422f29b388848184b8/CTSOP_4_1.zip", {}),
    **{
        f"buildings_{square}.zip": (
            "https://api.os.uk/downloads/v1/products/OpenMapLocal/downloads",
            {"area": square, "format": "ESRI® Shapefile", "redirect": ""},
        )
        for square in ("SJ", "SD")
    },
    "codepo.zip": (
        "https://api.os.uk/downloads/v1/products/CodePointOpen/downloads",
        {"area": "GB", "format": "CSV", "redirect": ""},
    ),
    "overflows.zip": (
        "https://environment.data.gov.uk/api/file/download",
        {
            "fileDataSetId": "c55e170e-3c75-49a5-8026-a961ff94c8e0",
            "fileName": "EDM_2025_Storm_Overflow_Annual_Return.zip",
        },
    ),
    "gambling.csv": ("https://www.gamblingcommission.gov.uk/downloads/premises-licence-register.csv", {}),
    "merseyside.osm.pbf": (OSM, {}),
    "councillors.csv": (COUNCILLORS, {"y": 2026}),
    "ward_seats.json": (WARD_SEATS, {"where": f"LAD26CD IN {IN_CODES}", "outFields": "WD26CD,PCON24CD,PCON24NM", "f": "json"}),
}

PRICES = "https://price-paid-data.publicdata.landregistry.gov.uk/pp-{}.csv"
PRICE_YEARS = [2005, 2006, 2007, *range(2013, periods.SALES_YEAR + 1)]
HEADERS = {"User-Agent": "open-liverpool-build/1.0"}


POLICE = "https://data.police.uk/data/archive/latest.zip"
STOPS = "https://data.police.uk/api/stops-force"
STOP_MONTHS = periods.year_to(periods.NOW["stops"])
SCHOOLS = "https://ea-edubase-api-prod.azurewebsites.net/edubase/downloads/public/edubasealldata{}.csv"
PATIENTS = "https://files.digital.nhs.uk/99/E328BB/gp-reg-pat-prac-all.zip"
GPS = "https://files.digital.nhs.uk/D9/A76753/GPWPracticeCSV.112026.zip"
# Mid-year population estimates for 2021 small areas and wards, by single year of age (Nomis)
POPULATION = "https://www.nomisweb.co.uk/api/v01/dataset/NM_2014_1.data.csv"
# UK Business Counts, workplaces by industry, each March (Nomis)
WORKPLACES = "https://www.nomisweb.co.uk/api/v01/dataset/NM_141_1.data.csv"
ROADS = "https://data.dft.gov.uk/road-accidents-safety-data/dft-road-casualty-statistics-{}-{}.csv"
ROAD_YEARS = (2023, 2024, 2025)  # the page's words come from these, through facts.js
# People claiming benefits mainly because they are unemployed, each month (Nomis)
CLAIMANTS = "https://www.nomisweb.co.uk/api/v01/dataset/NM_162_1.data.csv"
CLAIM_WARDS = [f"{code}TYPE183" for code in CODES]  # wards as of May 2026. A ward code alone gives those of 2025
ENGLAND = "E92000001"

PHARMACIES = "https://opendata.nhsbsa.net/dataset/consolidated-pharmaceutical-list"
OPEN_PHARMACIES = PHARMACIES, "consol_pharmacy_list"
CONTRACTORS = "https://opendata.nhsbsa.net/dataset/contractor-details"
POST_OFFICES = "https://corporate.postoffice.co.uk/en/governance/key-reports-statements/network-report"
BANKS = {"64191": "banks", "64192": "societies"}
NEARBY = r"(L|PR|WA|WN)\d"  # postcodes on this side of the Mersey
FIRES = "https://assets.publishing.service.gov.uk/media/6b15eb96aff8a57535c69824/Outdoor_fires_dataset_202324_to_present.ods"
STATIONS = "https://dataportal.orr.gov.uk/media/{}.ods"
INSPECTIONS = (
    "https://www.gov.uk/api/content/government/statistical-data-sets/"
    "monthly-management-information-ofsteds-school-inspections-outcomes"
)
BROADBAND = (
    "https://www.ofcom.org.uk/siteassets/resources/documents/research-and-data/multi-sector/infrastructure-research/"
    "connected-nations-2026/202607-fixed-broadband-coverage.zip"
)
FLOOD = (
    "https://environment.data.gov.uk/api/file/download"
    "?fileDataSetId=fb921496-1788-4fc2-b469-7b51e2a45553&fileName=Postcodes_Risk_Assessment_All.csv"
)
OUTPUT_AREAS = f"{ARC}/OA_LSOA_MSOA_EW_DEC_2021_LU_v3/FeatureServer/0/query"
SHOPS = "https://geolytix.com/blog/supermarket-retail-points/"
FOOD = "https://api.ratings.food.gov.uk/Authorities"
FOOD_COMPARED = NAMES + [
    "Birmingham",
    "Bristol",
    "Knowsley",
    "Leeds",
    "Manchester",
    "Newcastle Upon Tyne",
    "Nottingham City",
    "Sheffield",
    "Wirral",
]


class Remote(io.RawIOBase):
    """Reads parts of a file over HTTP, so a few months can be taken from a very large archive."""

    def __init__(self, url):
        r = requests.get(url, headers={"Range": "bytes=0-0"}, timeout=60)
        self.url, self.at, self.size = r.url, 0, int(r.headers["Content-Range"].split("/")[1])

    seekable = readable = lambda self: True

    def tell(self):
        return self.at

    def seek(self, n, how=0):
        self.at = n + (0, self.at, self.size)[how]
        return self.at

    def readinto(self, b):
        if self.at >= self.size:
            return 0
        end = min(self.size, self.at + len(b)) - 1
        r = requests.get(self.url, headers={"Range": f"bytes={self.at}-{end}"}, timeout=120)
        assert r.status_code == 206
        b[: len(r.content)] = r.content
        self.at += len(r.content)
        return len(r.content)


def get(url, **options):
    headers = HEADERS | options.pop("headers", {})
    for wait in (5, 20, 60, None):  # seconds before trying again when a service is busy
        r = requests.get(url, timeout=180, headers=headers, **options)
        if wait is None or r.status_code not in (429, 502, 503, 504):
            break
        r.close()
        asked = r.headers.get("Retry-After", "")
        time.sleep(min(300, int(asked)) if asked.isdigit() else wait)
    r.raise_for_status()
    return r


def save(path, head, rows):
    # A failed download must leave the previous file intact, including during a cache upgrade.
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        staged = Path(folder) / path.name
        with staged.open("w", newline="", encoding="utf-8") as f:
            out = csv.writer(f)
            out.writerow(head)
            out.writerows(rows)
        staged.replace(path)


def strong_etag(headers):
    """Only a quoted strong HTTP entity tag can identify a representation."""
    tag = headers.get("ETag", "").strip()
    return tag if re.fullmatch(r'"[^"\r\n]*"', tag) else None


def sales(path):
    """Sales in each borough. House numbers are only used to find homes that sold twice, and never reach the site."""
    annual_sources = {}

    def rows():
        for year in PRICE_YEARS:
            url = PRICES.format(year)
            # Compare the same representation on a later HEAD request.
            with get(url, stream=True, headers={"Accept-Encoding": "identity"}) as r:
                if r.status_code != 200:
                    raise ValueError(f"Incomplete annual sales response for {year}")
                receipt = {"url": url, "etag": strong_etag(r.headers), "last_modified": r.headers.get("Last-Modified")}
                r.encoding = "utf-8"
                for x in csv.reader(r.iter_lines(chunk_size=1 << 20, decode_unicode=True)):
                    if (council := x[12].title()) in NAMES:
                        yield [x[1], x[2][:10], x[3], x[4], x[14], x[5], x[7], x[8], x[9], council]
                annual_sources[str(year)] = receipt
            print("sold prices", year)

    save(path, ["price", "date", "postcode", "type", "category", "new", "number", "flat", "street", "council"], rows())
    return annual_sources


def census_wards(path):
    """ONS assigns each Census output area to one ward, as they were in 2026. The service caps each page at 1,000."""
    query = {"where": f"LAD26CD IN {IN_CODES}", "f": "json"}
    total = get(OA_WARDS, params=query | {"returnCountOnly": "true"}).json()["count"]
    params = query | {"outFields": "OA21CD,WD26CD", "returnGeometry": "false", "orderByFields": "OA21CD"}
    mapping = {}
    while len(mapping) < total:
        page = get(OA_WARDS, params=params | {"resultOffset": len(mapping), "resultRecordCount": 1000}).json()
        if not page["features"]:
            raise ValueError("ONS ward lookup ended before all output areas were returned")
        for feature in page["features"]:
            row = feature["attributes"]
            code = row["OA21CD"]
            if not code or code in mapping or not row["WD26CD"]:
                raise ValueError(f"Duplicate or incomplete output area in ONS ward lookup: {code}")
            mapping[code] = row["WD26CD"]
    expected = {f["properties"]["WD26CD"] for f in json.loads((RAW / "wards.json").read_text())["features"]}
    if len(mapping) != total or set(mapping.values()) != expected:
        raise ValueError("ONS Census lookup and ward boundaries disagree")
    save(path, ["oa", "ward"], sorted(mapping.items()))


def shapes(file):
    return [f["properties"] for f in json.loads((RAW / file).read_text())["features"]]


def population(path):
    """ONS mid-year estimates on the same ward and LSOA boundaries as the site."""
    every = {"date": "latest", "gender": 0, "c_age": 200, "measures": 20100, "select": "DATE_NAME,GEOGRAPHY_CODE,OBS_VALUE"}
    found = {}
    for borough in PLACES.values():
        wards = [p["WD26CD"] for p in shapes("wards.json") if p["LAD26CD"] == borough.code]
        areas = [p["LSOA21CD"] for p in shapes("lsoa_wgs84.json") if p["LSOA21NM"].startswith(f"{borough.name} ")]
        if len(set(wards)) != borough.wards or len(set(areas)) != borough.areas:
            raise ValueError(f"Incomplete boundary codes for {borough.name}")
        # Individual ward codes can select an older geography. Request the May 2026 group.
        for places, selector in (([borough.code], borough.code), (wards, borough.code + "TYPE183"), (areas, ",".join(areas))):
            sent = csv.DictReader(io.StringIO(get(POPULATION, params=every | {"geography": selector}).text))
            rows = {}
            for row in sent:
                code = row["GEOGRAPHY_CODE"]
                if code in rows:
                    raise ValueError(f"Duplicate population estimate for {code}")
                rows[code] = row["DATE_NAME"], int(row["OBS_VALUE"])
            if set(rows) != set(places):
                raise ValueError(f"ONS population codes do not match the boundaries of {borough.name}")
            found |= rows
            if sum(people for _, people in rows.values()) != found[borough.code][1]:
                raise ValueError("ONS population estimates disagree with each other")
    if len({year for year, _ in found.values()}) != 1:
        raise ValueError("ONS population estimates are for different years")
    save(path, ["code", "year", "people"], ([code, *row] for code, row in found.items()))


def claimants(path):
    """Claimant Count and official rate (all claimant ages per 100 residents aged 16 to 64) for each borough, ward and England.

    Boroughs and England also have the same month in earlier years. Nomis has no figures for small areas.
    """
    every = {"gender": 0, "age": 0, "measure": "1,2", "measures": 20100, "select": "DATE,GEOGRAPHY_CODE,MEASURE,OBS_VALUE"}
    month = periods.NOW["claims"]
    wards = [p["WD26CD"] for p in shapes("wards.json")]
    whole = [*CODES, ENGLAND]
    found = defaultdict(dict)
    for asked, places, months in ((whole, whole, periods.claim_months(month)), (CLAIM_WARDS, wards, [month])):
        asked = every | {"geography": ",".join(asked), "date": ",".join(months)}
        for r in csv.DictReader(io.StringIO(get(CLAIMANTS, params=asked).text)):
            if r["OBS_VALUE"]:
                found[r["DATE"], r["GEOGRAPHY_CODE"]][r["MEASURE"]] = r["OBS_VALUE"]
        if any(set(found[m, place]) != {"1", "2"} for m in months for place in places):
            raise ValueError("The claimant count is missing a month or a place")
    save(path, ["month", "code", "people", "share"], ([*key, int(v["1"]), float(v["2"])] for key, v in sorted(found.items())))


def crime(path):
    """Every Merseyside Police record. A point inside one of our wards can have an area code in the next borough."""

    def rows():
        z = zipfile.ZipFile(io.BufferedReader(Remote(POLICE), 1 << 20))
        for month in periods.police_months(periods.NOW["crimes"]):
            for x in csv.DictReader(io.TextIOWrapper(z.open(f"{month}/{month}-merseyside-street.csv"), "utf-8")):
                yield [x["Month"], x["LSOA code"], x["Crime type"], x["Last outcome category"], x["Longitude"], x["Latitude"]]

    save(path, ["month", "lsoa", "type", "outcome", "longitude", "latitude"], rows())


def old_crime(path):
    """Whether a cache lacks the map points, the records from the boroughs next door, or any of the months we use."""
    ours = {p["LSOA21CD"] for p in shapes("lsoa_wgs84.json")}
    with path.open(encoding="utf-8") as f:
        records = csv.DictReader(f)
        if "longitude" not in records.fieldnames:
            return True
        months, next_door = set(), False
        for r in records:
            months.add(r["month"])
            next_door = next_door or bool(r["lsoa"]) and r["lsoa"] not in ours
        return not next_door or months != set(periods.police_months(periods.NOW["crimes"]))


def stops(path):
    """Stop and searches by Merseyside Police, without the details of the people searched."""

    def rows():
        for month in STOP_MONTHS:
            for x in get(STOPS, params={"force": "merseyside", "date": month}).json():
                place = x["location"] or {}
                yield [month, place.get("longitude", ""), place.get("latitude", ""), x["object_of_search"], x["outcome"]]

    save(path, ["month", "longitude", "latitude", "object", "outcome"], rows())


SCHOOL_DISTRICTS = NAMES + ["Knowsley", "St. Helens", "Halton", "West Lancashire", "Wigan"]


DFE_RELEASES = "https://content.explore-education-statistics.service.gov.uk/api/releases/"
SCHOOL_CENSUS = DFE_RELEASES + "3169400e-e208-4e6c-be15-77f49efcb9c0/files/3d6359e3-0733-4a4c-a829-66aec003966d"
SCHOOL_CAPACITY = DFE_RELEASES + "960750dd-6ed7-4e32-a9df-3cc9132bb1a4/files?fileIds=2faf23b6-3943-4254-c5f6-08de7dbfba67"


def school_extract(path, source, capacity):
    """Check both authorities against the pinned releases before replacing either extract."""
    result = {}
    period = "202425" if capacity else "202526"
    for row in csv.DictReader(source):
        if row["time_period"] != period or row["new_la_code"] not in CODES:
            continue
        if not capacity and row["phase_type_grouping"] not in ("State-funded primary", "State-funded secondary"):
            continue
        urn = row["school_urn" if capacity else "urn"]
        council = NAMES[CODES.index(row["new_la_code"])]
        if not urn.isdigit() or urn in result or row["geographic_level"] != "School":
            raise ValueError(f"Invalid or duplicate school {urn}")
        if capacity:
            places, roll = int(row["school_places"]), int(row["pupils_on_roll_count"])
            if min(places, roll) < 0 or max(0, places - roll) != int(row["unfilled_places_count"]):
                raise ValueError(f"Inconsistent capacity for {urn}")
            values = places, roll
        else:
            eligible = int(row["number of pupils known to be eligible for free school meals"])
            pupils = int(row["headcount of pupils"])
            if not 0 <= eligible <= pupils or not pupils:
                raise ValueError(f"Inconsistent school census for {urn}")
            pt_eligible = int(row["number of pupils known to be eligible for free school meals (Performance Tables)"])
            pt_pupils = int(row["Number of pupils (used for FSM calculation in Performance Tables)"])
            if not 0 <= pt_eligible <= pt_pupils:
                raise ValueError(f"Inconsistent performance table for {urn}")
            values = eligible, pupils, pt_eligible, pt_pupils
        result[urn] = [urn, council, *values]
    if Counter(r[1] for r in result.values()) != {"Liverpool": 147 if capacity else 150, "Sefton": 92}:
        raise ValueError(f"Incomplete school coverage for {period}")
    columns = ["places", "roll"] if capacity else ["eligible", "pupils", "pt_eligible", "pt_pupils"]
    save(path, ["urn", "council", *columns], sorted(result.values()))


def school_census(path):
    school_extract(path, io.StringIO(get(SCHOOL_CENSUS).content.decode("utf-8-sig")), False)


def school_capacity(path):
    with zipfile.ZipFile(io.BytesIO(get(SCHOOL_CAPACITY).content)) as archive:
        with archive.open("data/capacity_school_200910-202425.csv") as f:
            school_extract(path, io.TextIOWrapper(f, "utf-8-sig"), True)


def schools(path):
    today = datetime.date.today()
    for back in range(10):  # a new file appears most days
        r = requests.get(SCHOOLS.format(f"{today - datetime.timedelta(back):%Y%m%d}"), timeout=180, headers=HEADERS)
        if r.ok:
            break
    r.raise_for_status()
    school_register(path, r.content, today - datetime.timedelta(back))


def school_register(path, content, dated):
    records = [
        {k: x[k] for k in gias.FIELDS} | {"council": x["LA (name)"], "register_date": str(dated)}
        for x in csv.DictReader(io.StringIO(content.decode("cp1252")))
        if x["DistrictAdministrative (name)"] in SCHOOL_DISTRICTS and x["EstablishmentStatus (name)"].startswith("Open")
    ]
    gias.signature(records)
    save(path, [*gias.FIELDS, "council", "register_date"], (r.values() for r in records))


def latest_inspections():
    """The newest monthly file of each school's latest inspections, as (date, address)."""
    found = {}
    for a in get(INSPECTIONS).json()["details"]["attachments"]:
        if m := re.search(r"latest inspections as at (\d+) (\w{3})\w* (\d{4})", a["title"]):
            if a["url"].endswith(".csv"):
                found[f"{datetime.datetime.strptime(' '.join(m.groups()), '%d %b %Y'):%Y-%m-%d}"] = a["url"]
    return max(found.items())


def ofsted(path):
    """The latest inspection of every state school here, under whichever rules applied at the time."""
    as_at, url = latest_inspections()
    drop = ("Region", "Ofsted region", "Parliamentary constituency", "Web Link (opens in new window)")
    found = csv.DictReader(io.StringIO(get(url).content.decode("utf-8-sig")))
    here = [x for x in found if x["Local authority"] in NAMES]
    keep = [k for k in here[0] if k not in drop]
    save(path, ["As at", *keep], ([as_at, *("" if x[k] == "NULL" else x[k] for k in keep)] for x in here))


def flood(path):
    """Addresses at risk of flooding in each L, PR8 and PR9 postcode. facts.py keeps the ones in each borough."""
    keep = ["Postcode", "HIGH_CNT", "MED_CNT", "LOW_CNT", "GWTR_RISK"]
    found = csv.DictReader(io.StringIO(get(FLOOD).content.decode("utf-8-sig")))

    def rows():
        for row in found:
            code = "".join(row["Postcode"].split()).upper()
            if re.match(r"L\d|PR[89]", code):
                row["Postcode"] = f"{code[:-3]} {code[-3:]}"
                yield [row[k] for k in keep]

    save(path, keep, rows())


def output_areas(with_msoa=False):
    """The small area each borough's Census output areas is in. The service sends 1,000 at a time."""
    found, more = {}, True
    fields = "OA21CD,LSOA21CD" + (",MSOA21CD,MSOA21NM" if with_msoa else "")
    while more:
        r = get(
            OUTPUT_AREAS,
            params={
                "where": IN_LSOA,
                "outFields": fields,
                "orderByFields": "OA21CD",
                "resultOffset": len(found),
                "returnGeometry": "false",
                "f": "json",
            },
        ).json()
        for x in r["features"]:
            a = x["attributes"]
            if not a["OA21CD"] or a["OA21CD"] in found or not a["LSOA21CD"]:
                raise ValueError("Duplicate or incomplete ONS OA to LSOA lookup")
            found[a["OA21CD"]] = (a["LSOA21CD"], a["MSOA21CD"], a["MSOA21NM"]) if with_msoa else a["LSOA21CD"]
        more = r.get("exceededTransferLimit") and r["features"]
    return found


def oa_lsoa(path):
    areas = output_areas()
    wards = geography.lookup(RAW, "oa_wards.csv", ["ward"])
    boroughs = {r["LSOA21CD"]: r["LSOA21NM"].rsplit(" ", 1)[0] for r in shapes("lsoa_bng.json")}
    codes = dict(zip(NAMES, CODES, strict=True))
    if areas.keys() != wards.keys() or set(areas.values()) != boroughs.keys():
        raise ValueError("ONS output areas disagree with ward lookup or LSOA boundaries")
    save(path, ["oa", "lsoa", "lad"], ((oa, lsoa, codes[boroughs[lsoa]]) for oa, lsoa in sorted(areas.items())))


def msoa(path):
    """The wider neighbourhood (MSOA) containing each small area, through the ONS output-area lookup."""
    found = {}
    for lsoa, code, name in output_areas(with_msoa=True).values():
        if found.setdefault(lsoa, (code, name)) != (code, name):
            raise ValueError(f"The output-area lookup gives {lsoa} more than one MSOA")
    save(path, ["lsoa", "msoa", "name"], ([lsoa, *found[lsoa]] for lsoa in sorted(found)))


def broadband(path):
    """Homes that could order each speed, in each Census output area, with a first row for England."""
    speeds = {
        "gigabit": "Number of premises with Gigabit availability",
        "under_30": "Number of premises unable to receive 30Mbit/s",
        "under_10": "Number of premises unable to receive 10Mbit/s",
    }
    areas = geography.geography(RAW)
    z = zipfile.ZipFile(io.BytesIO(get(BROADBAND).content))

    def table(end):
        name = next(n for n in z.namelist() if n.endswith(end))
        return csv.DictReader(io.TextIOWrapper(z.open(name), "utf-8-sig"))

    nations = {
        x["Speed"]: x["Premises"]
        for x in table("fixed_coverage_UK_and_nations_r1.csv")
        if (x["Location"], x["Premise type"], x["Rurality"]) == ("England", "Residential", "Total")
    }
    homes, gigabit = int(nations["Premise Base"]), int(nations["Gigabit capable"])
    if homes <= 0 or not 0 <= gigabit <= homes:
        raise ValueError("Invalid Ofcom England residential counts")
    fields = ["All Premises", *speeds.values()]
    local = (
        dict(
            output_area=x["output_area"],
            lsoa=areas[x["output_area"]][0],
            **{k: x[field] for k, field in zip(geography.FIELDS, fields, strict=True)},
        )
        for x in table("fixed_oa_res_coverage_r1.csv")
        if x["output_area"] in areas
    )
    checked = geography.residential(local, areas)
    boroughs = {}
    for x in table("fixed_laua_res_coverage_r1.csv"):
        if x["laua"] in CODES:
            if x["laua"] in boroughs:
                raise ValueError("Duplicate Ofcom residential borough")
            boroughs[x["laua"]] = [int(x[k]) for k in fields]
    geography.reconcile(checked, areas, boroughs)
    head = ["output_area", "lsoa", *geography.FIELDS]
    rows = [["England", "", homes, gigabit, "", ""]]
    rows.extend([r[k] for k in head] for r in checked)
    save(path, head, rows)


def shops(path):
    """Geolytix's list of chain food shops, in and around both boroughs. The page links to the newest list on Google Drive."""
    link = re.search(r"drive\.google\.com/file/d/([\w-]+)", get(SHOPS).text)[1]
    params = {"id": link, "export": "download", "confirm": "t"}
    z = zipfile.ZipFile(io.BytesIO(get("https://drive.usercontent.google.com/download", params=params).content))
    name = next(n for n in z.namelist() if n.endswith(".csv"))
    date = re.search(r"_(\d{4})(\d\d)\.csv$", name)
    keep = ["id", "retailer", "fascia", "store_name", "add_one", "postcode", "bng_e", "bng_n", "open_date", "size_band"]
    found = csv.DictReader(io.TextIOWrapper(z.open(name), "utf-8-sig"))
    near = [r for r in found if 325000 < float(r["bng_e"]) < 360000 and 372000 < float(r["bng_n"]) < 432000]
    if len(near) < 300:
        raise ValueError("Too few shops around the boroughs")
    save(path, ["as_at", *keep], ([f"{date[1]}-{date[2]}", *(r[k] for k in keep)] for r in near))


def gps(path):
    """Patients and full-time-equivalent GPs, without trainees, at every practice in England."""

    inputs = {}

    def practices(name, url, key):
        data = get(url).content
        releases.verify(name, data)
        records = {}
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            file = releases.member(archive, name)
            with io.TextIOWrapper(archive.open(file), "utf-8-sig") as source:
                for row in csv.DictReader(source):
                    code = row[key]
                    if not code.strip() or code in records:
                        raise ValueError(f"Invalid or duplicate {name} practice code")
                    if name == "patients" and row["EXTRACT_DATE"] != str(releases.NHS[name]):
                        raise ValueError("Unexpected patient extract date")
                    records[code] = row
        inputs[name] = {
            "url": url,
            "period": str(releases.NHS[name]),
            "member": file,
            "sha256": releases.SHA256[name],
            "practices": len(records),
        }
        return records

    staff = practices("workforce", GPS, "PRAC_CODE")
    patients = practices("patients", PATIENTS, "CODE")
    matched = len(staff.keys() & patients.keys())
    if (len(patients), len(staff), matched) != releases.COVERAGE:
        raise ValueError("Unexpected NHS practice coverage")
    save(
        path,
        ["code", "name", "postcode", "patients", "gps", "source"],
        (
            [x["CODE"], s["PRAC_NAME"], x["POSTCODE"], x["NUMBER_OF_PATIENTS"], s["TOTAL_GP_EXTG_FTE"], s["GP_SOURCE"]]
            for x in patients.values()
            if (s := staff.get(x["CODE"]))
        ),
    )
    return {"inputs": inputs, "matched": matched}


def sheet_rows(file, sheet):
    """Rows of an OpenDocument sheet, read a little at a time. Identical neighbours are stored once with a count."""
    table, text = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}", "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
    name = None
    with zipfile.ZipFile(file).open("content.xml") as f:
        for event, e in ET.iterparse(f, events=("start", "end")):
            if event == "start" and e.tag == f"{table}table":
                name = e.get(f"{table}name")
            elif event == "end" and e.tag == f"{table}table-row":
                cells = []
                for c in e.iter(f"{table}table-cell"):
                    value = "".join("".join(p.itertext()) for p in c.iter(f"{text}p"))
                    cells += [value] * min(50, int(c.get(f"{table}number-columns-repeated", 1)))
                if name == sheet and any(cells):
                    for _ in range(int(e.get(f"{table}number-rows-repeated", 1))):
                        yield cells
                e.clear()


def fires(path):
    """Outdoor fires. Merseyside's are kept by area and date, and the rest of England's as two totals."""
    tally = Counter()
    with tempfile.TemporaryFile() as f:
        f.write(get(FIRES).content)
        found = sheet_rows(f, "Datasheet")
        head = next(found)
        for x in (dict(zip(head, r)) for r in found):
            cause = x["ACCIDENTAL_OR_DELIBERATE"].removeprefix("Recorded as ")
            if x["FRS_NAME_TERRITORY"] == "Merseyside":
                key = ["LSOA_CODE", "FINANCIAL_YEAR", "MONTH", "DAY", "OUTDOOR_LOCATION_TYPE"]
                tally["Merseyside", *(x[k] for k in key), cause] += 1
            else:
                tally["Elsewhere", "", "", "", "", "", cause] += 1
    save(path, ["service", "lsoa", "year", "month", "day", "place", "cause", "fires"], ([*k, n] for k, n in tally.items()))


def stations(path):
    """Stations here and in neighbouring councils, with entries and exits since 1997 and their coordinates."""

    def table(name, sheet):
        found = sheet_rows(io.BytesIO(get(STATIONS.format(name)).content), sheet)
        head = next(r for r in found if "Station name" in r)
        yield from (dict(zip(head, r)) for r in found)

    usage = "1908/table-1415-time-series-of-passenger-entries-and-exits-and-interchanges-by-station"
    where = "ootlf0cn/table-6329-station-attributes-for-all-mainline-stations"
    council = "Local authority: district or unitary"
    here = lambda rows: [x for x in rows if x.get(council) in STATION_COUNCILS]
    grid = {
        x["Station name"].casefold(): [v for k, v in x.items() if "grid" in k]
        for x in here(table(where, "6329_station_attributes"))
    }
    found = here(table(usage, "1415a_Entries_and_Exits"))
    years = [k for k in found[0] if k.startswith("Apr ")]
    save(
        path,
        ["station", "council", "easting", "northing", *(f"{a}/{b[2:]}" for a, b in (re.findall(r"\d{4}", y) for y in years))],
        (
            [x["Station name"], x[council], *grid[x["Station name"].casefold()], *(x[y].replace(",", "") for y in years)]
            for x in found
        ),
    )


def food(path, audit=None):
    """Keep the last complete set if any authority is unavailable or its file is incomplete."""
    unrated, keep, sources = {}, {}, {}
    authorities = get(FOOD, headers={"x-api-version": "2", "accept": "application/json"}).json()["authorities"]
    for a in authorities:
        name = a["Name"]
        if name not in FOOD_COMPARED:
            continue
        url = a["FileName"].replace("http:", "https:")
        body = get(url).content
        header = ET.fromstring(body).find("Header")
        count = body.count(b"<EstablishmentDetail>")
        if not count or header.findtext("ReturnCode") != "Success" or int(header.findtext("ItemCount")) != count:
            raise ValueError(f"Incomplete food hygiene file for {name}")
        unrated[name] = [
            len(re.findall(rb"<RatingValue>Awaiting ?Inspection", body)),
            count,
            body.count(b"<RatingValue>Exempt</RatingValue>"),
            header.findtext("ExtractDate"),
        ]
        sources[name] = {
            "url": url,
            "sha256": hashlib.sha256(body).hexdigest(),
            "date": header.findtext("ExtractDate"),
            "count": count,
            "waiting": unrated[name][0],
            "exempt": unrated[name][2],
        }
        if name in NAMES:
            made, _ = ratings.records(body, name)
            target = RAW / f"food_{name}.xml"
            if target.exists() and made < ET.parse(target).findtext("Header/ExtractDate"):
                raise ValueError(f"Older food hygiene file for {name}")
            keep[target] = (url, body)
    if set(unrated) != set(FOOD_COMPARED):
        raise ValueError("Missing food authority")
    # Finish every download and write before replacing any cache file.
    with tempfile.TemporaryDirectory(dir=RAW) as temporary:
        staged = Path(temporary)
        for target, (_, body) in keep.items():
            (staged / target.name).write_bytes(body)
        (staged / path.name).write_text(json.dumps(unrated, indent=1))
        for target in [*keep, path]:
            (staged / target.name).replace(target)
    if audit is not None:
        audit.update(sources)
    return {
        target.name: {
            "url": url,
            "fetched": str(datetime.date.today()),
            "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
        }
        for target, (url, body) in keep.items()
    }


def workplaces(**extra):
    """Bank and building society workplaces, as rows from Nomis."""
    every = {"industry": "134281919,134281920", "employment_sizeband": 0, "legal_status": 0, "measures": 20100}
    return list(csv.DictReader(io.StringIO(get(WORKPLACES, params=every | extra).text)))


def banks(path):
    """Banks and building societies in each borough and in England, by year.

    Earlier counts have drops we couldn't explain: Sefton's from 160 to 50 in one year, and England's by a fifth in another.
    """
    found = defaultdict(dict)
    for r in workplaces(geography=",".join([*CODES, ENGLAND]), time="2012-latest"):
        found[r["DATE_NAME"], r["GEOGRAPHY_NAME"]][BANKS[r["INDUSTRY_CODE"]]] = int(r["OBS_VALUE"])
    years = {int(year) for year, _ in found}
    if len(found) != len(years) * (len(NAMES) + 1) or years != set(range(2012, max(years) + 1)):
        raise ValueError("The bank counts are missing a year or a place")
    save(path, ["year", "place", *BANKS.values()], ([*k, *(v[b] for b in BANKS.values())] for k, v in sorted(found.items())))


def branches(path):
    """Named banks and building societies on OpenStreetMap. Credit unions are tagged as banks too, and are left out."""
    found = []
    for o in osmium.FileProcessor(str(RAW / "merseyside.osm.pbf")).with_locations().with_areas():
        name = o.tags.get("name", "")
        if o.tags.get("amenity") != "bank" or not name or "credit union" in name.lower():
            continue
        if o.is_node():
            at = [(o.lon, o.lat)]
        elif o.is_area():
            at = [(n.lon, n.lat) for ring in o.outer_rings() for n in ring]
        else:
            continue
        found.append([name, *(round(sum(v) / len(at), 6) for v in zip(*at))])
    save(path, ["name", "lon", "lat"], sorted(found))


def newest_file(page, name):
    """(period, link) of the newest file in one of the NHS Business Services Authority's lists."""
    links = re.findall(rf'(https://[^"\s]+/{name}_(\w+)\.csv)', get(page).text)
    link, period = max(links, key=lambda found: found[1])
    return period, link


def quarter_end(name):
    """The last month of a quarter in the NHS's financial year, so 202627q2 is September 2026."""
    year, quarter = int(name[:4]), int(name[-1])
    return f"{year + 1}-03" if quarter == 4 else f"{year}-{quarter * 3 + 3:02}"


def pharmacies(path):
    """Pharmacies that people can walk into, in and around both boroughs.

    The quarterly list has the pharmacies that are open. Only the monthly list, which also keeps closed ones, says which
    sell online and can't be visited. Contractors that supply only dressings and appliances are left out.
    """
    quarter, link = newest_file(*OPEN_PHARMACIES)
    _, contractors = newest_file(CONTRACTORS, "contractor_details")
    read = lambda url: csv.DictReader(io.StringIO(get(url).content.decode("utf-8-sig", "replace")))
    online = {r["CONTRACTOR_CODE"].strip() for r in read(contractors) if r["DISTANCE_SELLING_CONTRACTOR"] == "Y"}
    if not 200 < len(online) < 1000:
        raise ValueError("The list of online pharmacies looks wrong")
    found = [
        [r["PHARMACY_TRADING_NAME"].strip(), r["POST_CODE"].strip()]
        for r in read(link)
        if r["CONTRACT_TYPE"] != "DAC" and r["PHARMACY_ODS_CODE_F_CODE"] not in online and re.match(NEARBY, r["POST_CODE"])
    ]
    if len(found) < 300:
        raise ValueError("Too few pharmacies around the boroughs")
    save(path, ["as_at", "name", "postcode"], ([quarter_end(quarter), *r] for r in sorted(found)))


def post_offices(path):
    """Mark "Drop + Collect" counters separately because they only handle parcels."""
    found = re.search(r'href="([^"]+/(20\d\d)-(\w+)-network-numbers[^"]*\.xlsx)"', get(POST_OFFICES).text)
    as_at = datetime.datetime.strptime(f"{found[3][:3]} {found[2]}", "%b %Y")
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "list.xlsx"
        file.write_bytes(get(urljoin(POST_OFFICES, found[1])).content)
        sheet = re.search(r'<sheet [^>]*?name="([^"]+)"', zipfile.ZipFile(file).read("xl/workbook.xml").decode())[1]
        rows = [r for r in table(file, sheet, "Branch Name") if re.match(NEARBY, r.get("Postcode", ""))]
    if len(rows) < 150:
        raise ValueError("Too few Post Offices around the boroughs")
    parcels = lambda r: int("Drop + Collect" in r["Branch Name"])
    out = ([f"{as_at:%Y-%m}", r["Branch Name"].strip(), r["Postcode"].strip(), parcels(r)] for r in rows)
    save(path, ["as_at", "name", "postcode", "parcels_only"], sorted(out))


def roads(path):
    """Everyone police recorded as hurt on the roads here, one row each, with where and when. No ages except under 16."""
    out = []
    for year in ROAD_YEARS:
        read = lambda kind, year=year: csv.DictReader(io.StringIO(get(ROADS.format(kind, year)).content.decode("utf-8-sig")))
        here = {r["collision_index"]: r for r in read("collision") if r["local_authority_ons_district"] in CODES}
        hurt = Counter()
        for r in read("casualty"):
            if not (c := here.get(r["collision_index"])):
                continue
            hurt[r["collision_index"]] += 1
            council = NAMES[CODES.index(c["local_authority_ons_district"])]
            child = int(0 <= int(r["age_of_casualty"]) < 16)
            at = (c["location_easting_osgr"], c["location_northing_osgr"], c["time"][:2])
            out.append(
                [r["collision_index"], year, council, *at, r["casualty_severity"], r["casualty_type"], r["escooter_flag"], child]
            )
        if not here or any(int(c["number_of_casualties"]) != hurt[i] for i, c in here.items()):
            raise ValueError(f"The {year} collision and casualty files disagree")
    head = ["collision", "year", "council", "easting", "northing", "hour", "severity", "type", "escooter", "child"]
    save(path, head, sorted(out))


def seats(path):
    """The constituencies that cover part of either borough, with their edges, and who represents them."""
    codes = {f["attributes"]["PCON24CD"] for f in json.loads((RAW / "ward_seats.json").read_bytes())["features"]}
    where = "PCON24CD IN ('" + "','".join(sorted(codes)) + "')"
    shapes = get(SEATS, params={"where": where, "outFields": "PCON24CD,PCON24NM", "outSR": 27700, "f": "geojson"}).json()
    if {f["properties"]["PCON24CD"] for f in shapes["features"]} != codes:
        raise ValueError("Some constituencies have no boundary")
    for f in shapes["features"]:
        name = f["properties"]["PCON24NM"]
        found = [i["value"] for i in get(MEMBERS, params={"searchText": name, "take": 20}).json()["items"]]
        now = [v["currentRepresentation"] for v in found if v["name"] == name and not v.get("endDate")]
        if len(now) != 1:
            raise ValueError(f"Expected one constituency called {name}")
        member = now[0] and now[0]["member"]["value"]  # nobody, between an MP leaving and the by-election
        f["properties"] |= {"mp": member["nameDisplayAs"], "party": member["latestParty"]["name"]} if member else {}
    path.write_text(json.dumps(shapes), encoding="utf-8")


def cpi(path):
    """Fetch and validate ONS monthly CPI, retaining the exact source response."""
    response = get(CPI)
    series = response.json()
    periods.parse_cpi(series, required_months=periods.repeat_cpi_months(periods.NOW["sales"]))
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        staged = Path(folder) / path.name
        staged.write_bytes(response.content)
        staged.replace(path)


# Files made from part of a much larger source.
PARTS = {
    "sales.csv": (sales, PRICES),
    "cpi.json": (cpi, CPI),
    "oa_wards.csv": (census_wards, OA_WARDS),
    "oa_lsoa.csv": (oa_lsoa, OUTPUT_AREAS),
    "population.csv": (population, POPULATION),
    "claimants.csv": (claimants, CLAIMANTS),
    "crime.csv": (crime, POLICE),
    "stops.csv": (stops, STOPS),
    "schools.csv": (schools, SCHOOLS),
    "school_census.csv": (school_census, SCHOOL_CENSUS),
    "school_capacity.csv": (school_capacity, SCHOOL_CAPACITY),
    "ofsted.csv": (ofsted, INSPECTIONS),
    "flood.csv": (flood, FLOOD),
    "msoa.csv": (msoa, OUTPUT_AREAS),
    "broadband.csv": (broadband, BROADBAND),
    "shops.csv": (shops, SHOPS),
    "roads.csv": (roads, ROADS),
    "pharmacies.csv": (pharmacies, PHARMACIES),
    "post_offices.csv": (post_offices, POST_OFFICES),
    "banks.csv": (banks, WORKPLACES),
    "branches.csv": (branches, OSM),
    "gps.csv": (gps, GPS),
    "fires.csv": (fires, FIRES),
    "stations.csv": (stations, STATIONS),
    "food_cities.json": (food, FOOD),
    "seats.json": (seats, MEMBERS),
}


def validate_workbook(path):
    """Check the named tables and the geographic keys used by the build."""
    name = path.name
    if name == "life_expectancy.xlsx":
        keys = ("Period", "Area code", "Sex")
        excluded = {(r["Area code"], r["Sex"]) for r in table(path, "4", "Period", keys)}
        rows = table(path, "1", "Period", (*keys, "LE", "LCI", "UCI", "LE imputed"))
        seen = Counter((r["Area code"], r["Sex"]) for r in rows)
        if (RAW / "msoa.csv").exists():
            with (RAW / "msoa.csv").open(encoding="utf-8") as source:
                areas = {r["msoa"] for r in csv.DictReader(source)}
        else:
            areas = {code for _, code, _ in output_areas(with_msoa=True).values()}
        expected = {(code, sex) for code in (*areas, *CODES, ENGLAND) for sex in ("Male", "Female")}
        if not areas or any(seen[key] != 1 for key in expected - excluded):
            raise ValueError("Incomplete life expectancy coverage")
        return
    electricity = name.startswith("electricity")
    if name.endswith("_bills.xlsx"):
        title = "2.2.3" if electricity else "2.3.3"
        bill = "Overall: Bill (Pounds)" if electricity else "Overall: Bill (pounds)"
        regional_bill(path, title, bill)
        return
    if name.endswith("_councils.xlsx"):
        column = "Median consumption (kWh per meter): " + ("All Domestic" if electricity else "Domestic")
        rows = table(path, energy_sheet(path), "Code", (column,))
        expected = {*CODES, ENGLAND}
        code = "Code"
    else:
        expected = {r["LSOA21CD"] for r in shapes("lsoa_wgs84.json")}
        if name == "imd.xlsx":
            code = "LSOA code (2021)"
            rows = table(path, "IMD25", code)
            first = next(rows, {})
            if not all(any(label in column for column in first) for label in ("IMD) Rank", "IMD) Decile")):
                raise ValueError("Missing IMD rank or decile")
            rows = chain([first], rows)
        elif name == "fuel.xlsx":
            code = "LSOA Code"
            rows = table(path, "Table 4", code, ("Number of households", "Number of households in fuel poverty"))
        else:
            code = "LSOA code"
            rows = table(path, energy_sheet(path), code, ("Number of meters", "Median consumption (kWh per meter)"))
    seen = Counter()
    for row in rows:
        key = row.get(code)
        seen[key] += 1
        if key in expected and name.startswith(("electricity_", "gas_")):
            plain = {" ".join(k.split()): v for k, v in row.items()}
            if name.endswith("_councils.xlsx"):
                positive_energy(plain.get(column))
            else:
                energy_area(plain)
    if not expected or any(seen[key] != 1 for key in expected):
        raise ValueError(f"Incomplete or duplicate geographic coverage in {name}")


def validate_archive(path):
    name = path.name
    with zipfile.ZipFile(path) as archive:
        if archive.testzip():
            raise ValueError("failed archive checksum")
        files = {item.filename for item in archive.infolist() if item.file_size}
        if path.suffix == ".xlsx":
            validate_workbook(path)
        elif name.startswith("ts"):
            levels = {"ltla"} if path.stem in {"ts024", "ts037asp"} else {"oa", "lsoa", "ltla"}
            for level in levels:
                with archive.open(f"census2021-{path.stem}-{level}.csv") as f:
                    rows = csv.DictReader(io.TextIOWrapper(f, "utf-8-sig"))
                    if not next(rows, {}).get("geography code"):
                        raise ValueError(f"missing {level} geography codes")
        elif name in releases.TABLES:
            releases.member(archive, name)
            releases.verify(name, path.read_bytes())
        elif name == "codepo.zip":
            if any(f"Data/CSV/{code}.csv" not in files for place in PLACES.values() for code in place.postcodes):
                raise ValueError("incomplete postcode coverage")
        else:
            expected = {
                "overflows.zip": r"EDM .*all water and sewerage companies[.]xlsx",
                "buildings_SJ.zip": r"SJ_Building[.]shp",
                "buildings_SD.zip": r"SD_Building[.]shp",
            }[name]
            if not any(re.fullmatch(expected, Path(f).name) for f in files):
                raise ValueError("expected data file absent")


CAR_HOUSEHOLDS = (
    "No cars or vans in household",
    "1 car or van in household",
    "2 cars or vans in household",
    "3 cars or vans in household",
    "4 or more cars or vans in household",
)
CAR_TOTAL = "All categories: Car or van availability"
CAR_COUNT = "sum of all cars or vans in the area"
CENSUS_HISTORY = {
    "census2001_cars.csv": ("CELL_NAME", {CAR_TOTAL: CAR_HOUSEHOLDS}, {CAR_COUNT}),
    "census2011_cars.csv": ("CELL_NAME", {CAR_TOTAL: CAR_HOUSEHOLDS}, {CAR_COUNT}),
    "census2001_tenure.csv": (
        "C_TENHUK11_NAME",
        {
            "All categories: Tenure": (
                "Owned outright",
                "Owned with a mortgage or loan",
                "Shared ownership",
                "Rented from council(local authority)",
                "Rented from a housing association/registered social landlord",
                "Rented from a private landlord or letting agency",
                "Other",
            )
        },
        set(),
    ),
    "census2011_tenure.csv": (
        "CELL_NAME",
        {
            "All households": (
                "Owned",
                "Shared ownership (part owned and part rented)",
                "Social rented",
                "Private rented",
                "Living rent free",
            ),
            "Owned": ("Owned: Owned outright", "Owned: Owned with a mortgage or loan"),
            "Social rented": ("Social rented: Rented from council (Local Authority)", "Social rented: Other"),
            "Private rented": ("Private rented: Private landlord or letting agency", "Private rented: Other"),
        },
        set(),
    ),
}


def validate_historical_census(path):
    field, groups, extra = CENSUS_HISTORY[path.name]
    required = set(groups).union(*groups.values(), extra)
    expected = set(CODES)
    if path.name.startswith("census2011_"):
        lookup = json.loads((RAW / "lsoa_changes.json").read_text())
        if lookup.get("exceededTransferLimit"):
            raise ValueError("Truncated 2011 Census predecessor geography")
        predecessors = {f["attributes"]["LSOA11CD"] for f in lookup["features"]}
        if not predecessors or not all(predecessors):
            raise ValueError("Missing 2011 Census predecessor geography")
        expected |= predecessors
    found = defaultdict(dict)
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not {"GEOGRAPHY_CODE", field, "OBS_VALUE"} <= set(reader.fieldnames or []):
            raise ValueError("Missing historical Census columns")
        for row in reader:
            code, label = row["GEOGRAPHY_CODE"], row[field]
            if code not in expected or label not in required or label in found[code]:
                raise ValueError(f"Unexpected or duplicate historical Census cell: {code}, {label}")
            value = int(row["OBS_VALUE"])
            if value < 0:
                raise ValueError(f"Negative historical Census count: {code}, {label}")
            found[code][label] = value
    if found.keys() != expected:
        raise ValueError("Incomplete historical Census geography coverage")
    total = next(iter(groups))
    for code, counts in found.items():
        if counts.keys() != required:
            raise ValueError(f"Incomplete historical Census categories: {code}")
        if counts[total] <= 0:
            raise ValueError(f"Invalid historical Census denominator: {code}")
        if any(counts[parent] != sum(counts[label] for label in children) for parent, children in groups.items()):
            raise ValueError(f"Inconsistent historical Census counts: {code}")
        if CAR_COUNT in extra and counts[CAR_COUNT] < sum(i * counts[label] for i, label in enumerate(CAR_HOUSEHOLDS)):
            raise ValueError(f"Inconsistent historical Census car total: {code}")


def validate_source(path):
    name = path.name
    try:
        if path.suffix in (".xlsx", ".zip"):
            validate_archive(path)
        elif path.suffix == ".json":
            body = json.loads(path.read_bytes())
            rows = body["features"]
            if not rows or body.get("exceededTransferLimit"):
                raise ValueError("empty or truncated area response")
            if name in ("lsoa_changes.json", "ward_seats.json"):
                fields = ("LSOA11CD", "LSOA21CD") if name == "lsoa_changes.json" else ("WD26CD", "PCON24CD")
                if not all(r["attributes"][key] for r in rows for key in fields):
                    raise ValueError("missing lookup codes")
            else:
                field = "LSOA21CD" if name.startswith("lsoa_") else "WD26CD"
                codes = {r["properties"][field] for r in rows}
                if not all(r["geometry"]["coordinates"] for r in rows) or len(codes) != len(rows):
                    raise ValueError("missing geometry or duplicate code")
                if not name.startswith("land_"):
                    total = sum(p.areas if field == "LSOA21CD" else p.wards for p in PLACES.values())
                    if len(codes) != total:
                        raise ValueError(f"expected {total} areas")
        elif name in CENSUS_HISTORY:
            validate_historical_census(path)
        elif path.suffix == ".csv":
            columns = {
                "gambling.csv": {"Premises Activity", "Postcode"},
                "councillors.csv": {"Council", "Ward Name", "Councillor Name", "Party Name"},
            }.get(name, {"GEOGRAPHY_CODE", "OBS_VALUE"})
            with path.open(encoding="utf-8-sig", newline="") as f:
                if not columns <= next(csv.DictReader(f), {}).keys():
                    raise ValueError("missing columns or rows")
        elif path.suffix == ".pbf":
            with path.open("rb") as f:
                if b"OSMHeader" not in f.read(32):
                    raise ValueError("missing OSM header")
        else:
            raise ValueError("unsupported source format")
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, zipfile.BadZipFile, ET.ParseError) as error:
        raise ValueError(f"{name}: invalid download ({error})") from error


def fingerprint(path):
    with path.open("rb") as f:
        return {"bytes": path.stat().st_size, "sha256": hashlib.file_digest(f, "sha256").hexdigest()}


def verify_cache(path, log):
    entry = log.get(path.name)
    if not entry or not (entry.get("fetched") or (path.suffix == ".xml" and entry.get("validated"))):
        raise ValueError(f"{path.name}: missing manifest provenance. Restore the manifest or move the file aside and refetch.")
    if path.name.startswith(("electricity_", "gas_")) and path.name in SOURCES and entry.get("url"):
        if entry["url"] != SOURCES[path.name][0]:
            raise ValueError(f"{path.name}: source URL changed. Move the old file aside and refetch.")
    if path.name in releases.TABLES:
        if entry.get("url") != SOURCES[path.name][0] or entry.get("sha256") != releases.SHA256[path.name]:
            raise ValueError(f"{path.name}: unexpected VOA release")
    if path.name == "gps.csv":
        for name, url in (("patients", PATIENTS), ("workforce", GPS)):
            receipt = entry.get("inputs", {}).get(name, {})
            if (receipt.get("url"), receipt.get("period"), receipt.get("sha256")) != (
                url,
                str(releases.NHS[name]),
                releases.SHA256[name],
            ):
                raise ValueError(f"gps.csv: missing or stale {name} receipt, preserve and refetch")
    if any(entry.get(k) != v for k, v in fingerprint(path).items()):
        raise ValueError(f"{path.name}: checksum or size differs from manifest. Restore or refetch the file.")


def download(path, url, params):
    response = get(url, params=params)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        staged = Path(folder) / path.name
        staged.write_bytes(response.content)
        validate_source(staged)
        staged.replace(path)


def save_manifest(log):
    # Preserve provenance for completed downloads even if a later source fails.
    with tempfile.TemporaryDirectory(dir=RAW) as folder:
        staged = Path(folder) / "manifest.json"
        staged.write_text(json.dumps(log, indent=1))
        staged.replace(RAW / staged.name)


def validation_version(name):
    if name in releases.TABLES:
        return f"voa-{releases.STOCK}"
    # Recheck older workbook, Census archive and historical CSV validation receipts once.
    if name == "life_expectancy.xlsx" or name in ("electricity_bills.xlsx", "gas_bills.xlsx"):
        return 3
    if name.startswith(("electricity_", "gas_")) and name.endswith(("_areas.xlsx", "_councils.xlsx")):
        # A receipt for one published year cannot certify a different requested year.
        kind = name.split("_", 1)[0]
        return f"energy-v2-{periods.NOW['energy'][kind]}"
    return 2 if name in CENSUS_HISTORY or name.endswith(".xlsx") or (name.startswith("ts") and name.endswith(".zip")) else 1


def record(path, url, log, annual_sources=None, *, practice_sources=None):
    entry = {"url": url, "fetched": str(datetime.date.today()), **fingerprint(path)}
    if annual_sources is not None:
        entry["annual_sources"] = annual_sources
    if practice_sources is not None:
        entry.update(practice_sources)
    if path.name in releases.TABLES:
        entry["period"] = str(releases.STOCK)
    if path.name in SOURCES:
        entry["validated"] = validation_version(path.name)
    log[path.name] = entry
    save_manifest(log)


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--refresh-food", action="store_true", help="update only the food hygiene files")
    refresh = options.parse_args().refresh_food
    RAW.mkdir(exist_ok=True)
    log_path = RAW / "manifest.json"
    log = json.loads(log_path.read_text()) if log_path.exists() else {}
    if not refresh:
        for name in (*SOURCES, *PARTS):
            if (RAW / name).exists():
                verify_cache(RAW / name, log)
        # Older manifests predate format checks and sometimes omit the two FSA extracts.
        changed = False
        for council in NAMES:
            path = RAW / f"food_{council}.xml"
            if not path.exists():
                continue
            if path.name in log:
                verify_cache(path, log)
            else:
                ratings.records(path.read_bytes(), council)
                log[path.name] = {"fetched": None, "validated": True, **fingerprint(path)}
                print(f"{path.name}: validated legacy extract, retrieval date unknown")
                changed = True
        if changed:
            save_manifest(log)
        for name, (url, params) in SOURCES.items():
            path = RAW / name
            # Process in source order so the boundary lookup exists before workbook checks.
            if path.exists() and log[name].get("validated") != validation_version(name):
                validate_source(path)
                if name in releases.TABLES:
                    log[name]["period"] = str(releases.STOCK)
                log[name]["validated"] = validation_version(name)
                save_manifest(log)
            if not path.exists():
                download(path, url, params)
                record(path, url, log)
            print(f"{name:22} {path.stat().st_size:>11,}")
    for name, (make, url) in PARTS.items():
        path = RAW / name
        if refresh and make is not food:
            continue
        missing_food = make is food and any(not (RAW / f"food_{a}.xml").exists() for a in NAMES)
        # Older downloads only covered the two boroughs, leaving gaps near their boundaries.
        local_only = False
        if make in (stations, schools) and path.exists():
            with path.open(encoding="utf-8") as f:
                reader = csv.DictReader(f)
                local_only = (make is schools and "register_date" not in reader.fieldnames) or all(
                    row["council"] in NAMES for row in reader
                )
        # Old population extracts could omit every ward in a borough.
        missing_wards = False
        if make is population and path.exists():
            with path.open(encoding="utf-8") as f:
                cached = {r["code"] for r in csv.DictReader(f)}
            missing_wards = any(p["WD26CD"] not in cached for p in shapes("wards.json"))
        if refresh or missing_food or missing_wards or not path.exists() or local_only or (make is crime and old_crime(path)):
            annual_sources = practice_sources = None
            if make is food:
                log.update(food(path))
            else:
                result = make(path)
                if make is sales:
                    annual_sources = result
                elif make is gps:
                    practice_sources = result
            record(path, url, log, annual_sources, practice_sources=practice_sources)
        print(f"{name:22} {path.stat().st_size:>11,}")


if __name__ == "__main__":
    main()
