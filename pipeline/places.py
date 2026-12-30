"""The boroughs on the site, and everything that differs between them.

build.py, facts.py, about.py and council.py each run once for every borough. Set PLACE=sefton to run them for one.
"""

import os
import subprocess
import sys
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Place:
    name: str  # as the police, the Census and the Land Registry write it
    path: str  # the start of its web addresses, and its folder in site/data/
    code: str
    areas: int
    wards: int
    region: str  # "this part of ..."
    council: str  # its name in the gambling register
    beside: tuple  # councils whose land is drawn around it
    postcodes: tuple  # its files in Code-Point Open
    bills: tuple  # council tax for 2026/27, bands A to H, without any parish charge
    labels: tuple  # the kinds of OpenStreetMap place named on its maps
    water: str  # the waters whose storm overflows are counted
    libraries: dict  # the ones the council runs, with their postcodes, from its website on 30 December 2026
    margin: int = 9000  # metres of land drawn around it
    centre: tuple = ()  # stations that share one estimate
    gp_names: dict = field(default_factory=dict)  # official names that include a doctor's name, replaced with the building's


KNOWSLEY, LIVERPOOL, ST_HELENS, SEFTON, WIRRAL = (f"E080000{n}" for n in range(11, 16))
HALTON, BLACKPOOL, CHESHIRE_WEST, WIGAN = "E06000006", "E06000009", "E06000050", "E08000010"
CHORLEY, FYLDE, PRESTON, SOUTH_RIBBLE, WEST_LANCASHIRE = (f"E070001{n}" for n in (18, 19, 23, 26, 27))

PLACES = {
    "liverpool": Place(
        name="Liverpool",
        path="",
        code=LIVERPOOL,
        areas=302,
        wards=64,
        region="the city",
        council="Liverpool City Council",
        beside=(SEFTON, KNOWSLEY, ST_HELENS, WIRRAL, HALTON, CHESHIRE_WEST),
        postcodes=("l",),
        bills=(1782.39, 2079.46, 2376.52, 2673.59, 3267.72, 3861.85, 4455.98, 5347.18),
        labels=("suburb",),
        water="MERSEY",
        libraries={
            "Allerton Library": "L18 6HG",
            "Central Library": "L3 8EW",
            "Childwall Library": "L15 6UT",
            "Garston Library": "L19 1QN",
            "Kensington Library": "L7 2RJ",
            "Lee Valley Library": "L25 2RF",
            "Norris Green Library": "L11 5AF",
            "Old Swan Library": "L13 5XG",
            "Parklands Library": "L24 0TY",
            "Sefton Park Library": "L17 4JS",
            "Spellow Library": "L4 3QF",
            "Toxteth Library": "L8 1XF",
            "Wavertree Library": "L15 4LP",
            "West Derby Library": "L13 7HQ",
        },
        centre=("Liverpool Central", "Liverpool Lime Street", "Moorfields", "Liverpool James Street"),
        gp_names={
            "N82077": "Bousfield Surgery (N82077)",
            "N82078": "Bousfield Surgery (N82078)",
            "N82091": "Riverside (N82091)",
            "N82646": "Riverside (N82646)",
            "N82650": "Speke Health Centre (N82650)",
            "N82109": "Speke Health Centre (N82109)",
            "N83030": "Practice at L14 0JE",
        },
    ),
    "sefton": Place(
        name="Sefton",
        path="sefton/",
        code=SEFTON,
        areas=191,
        wards=22,
        region="the borough",
        council="Sefton Metropolitan Borough Council",
        beside=(
            *(LIVERPOOL, KNOWSLEY, ST_HELENS, WIRRAL, WIGAN),
            *(BLACKPOOL, CHORLEY, FYLDE, PRESTON, SOUTH_RIBBLE, WEST_LANCASHIRE),
        ),
        margin=24000,  # tall and thin, so its maps show more to each side
        postcodes=("l", "pr"),
        bills=(1709.82, 1994.79, 2279.76, 2564.73, 3134.67, 3704.61, 4274.55, 5129.46),
        labels=("town", "village", "suburb"),
        water="",  # all of them: the Mersey, the Irish Sea, the Alt, the Ribble and the brooks that feed them
        libraries={
            "Bootle Library": "L20 3EN",
            "Crosby Library": "L22 0LQ",
            "Formby Library": "L37 4AN",
            "Meadows Library": "L31 7BB",
            "Netherton Library": "L30 3TL",
            "Southport Library": "PR8 1DJ",
        },
        gp_names={
            "N84007": "Liverpool Road Medical Practice",
            "N84021": "St Marks Medical Centre",
            "N84613": "The Corner Surgery",
        },
    ),
}
HERE = PLACES[os.environ.get("PLACE") or "liverpool"]


def each(main):
    """Run a script's main() for the chosen borough, or the whole script again for every borough if none is chosen."""
    if os.environ.get("PLACE"):
        return main()
    for key, place in PLACES.items():
        print(f"\n{place.name}", flush=True)
        subprocess.run([sys.executable, *sys.argv], env=os.environ | {"PLACE": key}, check=True)
