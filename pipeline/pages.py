"""Give every area, ward and shared name its own address, so search engines and shared links can find them: dist/web/

Set SITE_URL to the address the site will have, such as https://example.org/, to add preview pictures and a sitemap.
"""

import json
import os
import re
import shutil
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from notices import licences

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
OUT = ROOT / "dist" / "web"
URL = os.environ.get("SITE_URL", "").strip()
if URL:
    parts = urlsplit(URL)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None or parts.query or parts.fragment:
        raise ValueError("SITE_URL must be a public HTTP(S) address without credentials, query or fragment")
    if re.search(r'[\s<>"\x27&?#\\\\]', URL) or ".." in parts.path.split("/"):
        raise ValueError("Invalid characters in SITE_URL")
    URL = URL.rstrip("/") + "/"

# GitHub Pages can't send security headers, so each page carries the rules itself. nginx.conf has the same ones.
# They aren't in site/index.html because that also opens straight from a folder, where 'self' may match nothing.
RULES = (
    "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
    "object-src 'none'; base-uri 'none'; form-action 'self'"
)
SAFETY = f"""<meta http-equiv="Content-Security-Policy" content="{RULES}">
<meta name="referrer" content="strict-origin-when-cross-origin">"""


def load(name):
    text = (SITE / "data" / f"{name}.js").read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(text, text.index(",") + 1)[0]


def slug(name):  # the same as slug() in measures.js
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"['’]", "", name.lower())).strip("-")


core, facts, search, about = load("core"), load("facts"), load("search"), load("about")
areas, wards = core["areas"], core["wards"]
for places in (areas, wards):
    assert len({slug(p["n"]) for p in places}) == len(places), "two places would share an address"
streets = [[] for _ in areas]
for name, found in search["streets"]:
    for i in found:
        streets[i].append(name)

# Match the browser and the ward summaries on values ending in £500 or half a percentage point.
whole = lambda v: int(v + 0.5)
pounds = lambda v: f"£{whole(v / 1000) * 1000:,}"
link = lambda kind, place: f'<a href="../../{kind}/{slug(place["n"])}/">{escape(place["n"])}</a>'
items = lambda rows: "<ul>" + "".join(f"<li>{row}</li>" for row in rows) + "</ul>"


summary_of = lambda told: "".join(f"<p>{escape(line)}</p>" for line in told["say"]) + f'<p class="cap">{about["dates"]}</p>'


def figures(place, extra):
    rows = [
        ("Typical sold price", place["sold"][0] and pounds(place["sold"][0])),
        ("Buy-to-let, company sales and repossessions", extra["btl"] is not None and f"{extra['btl']}%"),
        ("Homes owned by the people living there", f"{whole(place['v'][5])}%"),
        ("Homes rented privately", f"{whole(place['v'][3])}%"),
        ("Takeaways", str(extra["take"])),
    ]
    return [(name, value) for name, value in rows if value]


def body(title, under, rows, lists, told=None):
    said = f"<section><h2>{escape(told['ask'])}</h2>{summary_of(told)}</section>" if told else ""
    table = "".join(f'<tr><th scope="row">{name}</th><td>{value}</td></tr>' for name, value in rows)
    more = "".join(f"<section><h2>{name}</h2>{items(found)}</section>" for name, found in lists if found)
    top = f'<div class="w pad"><h1>{escape(title)}</h1><p class="mute">{under}</p>{said}'
    return f"{top}{table and f'<table>{table}</table>'}{more}</div>"


def page(path, title, description, content=None):
    up = "../" * path.count("/") or "./"
    head = {"og:type": "website", "og:site_name": "Open Liverpool", "og:title": title, "og:description": description}
    if URL:
        head |= {"og:url": URL + path, "og:image": f"{URL}preview.png", "og:image:width": "1200", "og:image:height": "630"}
    tags = [f'<meta property="{name}" content="{escape(value)}">' for name, value in head.items()]
    if URL:
        tags += [f'<link rel="canonical" href="{URL}{path}">', '<meta name="twitter:card" content="summary_large_image">']
    html = (SITE / "index.html").read_text(encoding="utf-8")
    swaps = [
        (r"<html ", f'<html data-root="{up}" '),
        (r'<meta charset="utf-8">', f'<meta charset="utf-8">\n{SAFETY}'),
        (r"<title>.*?</title>", f"<title>{escape(title)}</title>"),
        (r'<meta name="description"[^>]*>', "\n".join([f'<meta name="description" content="{escape(description)}">', *tags])),
        (r'href="#/', f'href="{up}#/'),
    ]
    if content:
        swaps.append((r'<p class="w pad">Loading Liverpool.</p>', content))
    for old, new in swaps:
        html, count = re.subn(old, lambda _, new=new: new, html)
        assert count == 1, old
    html = re.sub(r'(src|href)="(js/|vendor/|style\.css|icon\.svg)', rf'\1="{up}\2', html)
    (OUT / path).mkdir(parents=True, exist_ok=True)
    (OUT / path / "index.html").write_text(html, encoding="utf-8")
    return URL + path


shutil.rmtree(OUT, ignore_errors=True)
shutil.copytree(SITE, OUT)
(OUT / "licences.txt").write_text(licences(), encoding="utf-8")
(OUT / ".nojekyll").touch()
summary = re.search(r'name="description" content="([^"]+)"', (SITE / "index.html").read_text(encoding="utf-8"))[1]
everywhere = sorted([("place", p) for p in about["names"]] + [("ward", w) for w in wards], key=lambda p: p[1]["n"])
front = [link(*p).replace("../../", "./") for p in everywhere]
addresses = [page("", "Open Liverpool", summary, body("Look up a street in Liverpool", escape(summary), [], [("Areas", front)]))]
sentence = lambda rows: ", ".join(f"{name[0].lower()}{name[1:]} {value}" for name, value in rows[:3])
for i, area in enumerate(areas):
    ward = wards[area["w"]]
    rows = figures(area, facts["areas"][i])
    beside = [link("area", a) for a in areas if a["w"] == area["w"] and a is not area]
    addresses.append(
        page(
            f"area/{slug(area['n'])}/",
            f"{area['n']}, Liverpool {area['pc']} | Open Liverpool",
            f"Public records for the streets around {area['n']} in {ward['n']}: {sentence(rows)}.",
            body(
                area["n"],
                f"{link('ward', ward)}, {area['pc']}. Figures cover the surrounding area. {about['dates']}",
                rows,
                [("Streets in this area", [escape(s) for s in streets[i]]), (f"More of {escape(ward['n'])}", beside)],
            ),
        )
    )
for i, ward in enumerate(wards):
    told = about["wards"][i]
    rows = figures(ward, facts["wards"][i])
    rows.insert(1, ("Crimes recorded in a year", f"{facts['wards'][i]['crimes']:,}"))
    if told["rate"] is not None:
        rows.append(("Crimes per 1,000 residents counted in 2021", f"{told['rate']:,}"))
    inside = [link("area", areas[a]) + (" (partly in this ward)" if partly else "") for a, partly in facts["wards"][i]["areas"]]
    shared = [link("place", name) for name in about["names"] if i in name.get("wards", [])]
    addresses.append(
        page(
            f"ward/{slug(ward['n'])}/",
            f"{told['ask']} | Open Liverpool",
            f"{ward['n']} ward from public records: {sentence(rows)}. {about['dates']}",
            body(ward["n"], "Ward in Liverpool", rows, [("Small areas", inside), ("Part of", shared)], told),
        )
    )
for name in about["names"]:
    split = "wards" in name
    inside = [link("ward", wards[i]) for i in name["wards"]] if split else [link("area", areas[i]) for i in name["areas"]]
    kind = ("council ward" if split else "small area") + ("s" if len(inside) > 1 else "")
    addresses.append(
        page(
            f"place/{slug(name['n'])}/",
            f"{name['ask']} | Open Liverpool",
            " ".join([*name["say"][1:], about["dates"]]),
            body(name["n"], f"{len(inside)} {kind}", [], [("Wards" if split else "Small areas", inside)], name),
        )
    )
if URL:
    entries = "".join(f"<url><loc>{a}</loc></url>\n" for a in addresses)
    start = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
    sitemap = f"{start}\n{entries}</urlset>\n"
    (OUT / "sitemap.xml").write_text(sitemap, encoding="utf-8")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {URL}sitemap.xml\n", encoding="utf-8")
print(OUT, f"{len(addresses)} pages", "" if URL else "(no SITE_URL, so no preview pictures or sitemap)")
