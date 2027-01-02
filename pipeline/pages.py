"""Give every page its own address, so search engines and shared links can find them: dist/web/

Set SITE_URL to the address the site will have, such as https://example.org/, to add preview pictures and a sitemap.
Set ANALYTICS=cloudflare to let Cloudflare Web Analytics count visits. Without it, browsers block that script.
"""

import hashlib
import json
import os
import re
import shutil
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from notices import licences
from periods import for_site
from places import PLACES

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
OUT = ROOT / "dist" / "web"
SALES_PERIOD = for_site()["sales"]
URL = os.environ.get("SITE_URL", "").strip()
if URL:
    parts = urlsplit(URL)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None or parts.query or parts.fragment:
        raise ValueError("SITE_URL must be a public HTTP(S) address without credentials, query or fragment")
    if re.search(r'[\s<>"\x27&?#\\\\]', URL) or ".." in parts.path.split("/"):
        raise ValueError("Invalid characters in SITE_URL")
    URL = URL.rstrip("/") + "/"

TOP = urlsplit(URL).path or "/"
MAP = "Open Liverpool, beside a map of the wards in"
PREVIEWS = {  # drawn by previews.py
    "both": ("preview-both.png", f"{MAP} Liverpool and Sefton"),
    "liverpool": ("preview-liverpool.png", f"{MAP} Liverpool"),
    "sefton": ("preview-sefton.png", f"{MAP} Sefton"),
}

# Some hosts can't send security headers, so each page carries the rules itself. nginx.conf has the same ones.
# They aren't in site/index.html because that also opens straight from a folder, where 'self' may match nothing.
RULES = (
    "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
    "object-src 'none'; base-uri 'none'; form-action 'self'"
)
if os.environ.get("ANALYTICS") == "cloudflare":
    RULES += "; script-src 'self' https://static.cloudflareinsights.com"
# Only a real header can stop other sites from showing these pages inside their own.
HEADERS = f"""/*
  Content-Security-Policy: {RULES}; frame-ancestors 'none'
  Referrer-Policy: strict-origin-when-cross-origin
  X-Content-Type-Options: nosniff
"""
SAFETY = f"""<meta http-equiv="Content-Security-Policy" content="{RULES}">
<meta name="referrer" content="strict-origin-when-cross-origin">"""


RUNTIME = ("js", "data", "vendor", "style.css")


def move_runtime(root):
    """Immutable release paths keep lazy data and scripts from mixing across deployments."""
    digest = hashlib.sha256(b"open-liverpool-runtime-v1\0")
    files = sorted(
        path
        for name in RUNTIME
        for path in ((root / name).rglob("*") if (root / name).is_dir() else [root / name])
        if path.is_file()
    )
    for path in files:
        digest.update(path.relative_to(root).as_posix().encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    release = digest.hexdigest()
    target = root / "releases" / release
    target.mkdir(parents=True)
    for name in RUNTIME:
        shutil.move(root / name, target / name)
    for path in (target / "data").rglob("*.js"):
        text = path.read_text(encoding="utf-8")
        match = re.match(r'OL\.data\("([^"]+)",\s*', text)
        name = path.stem if path.parent.name == "homes" else path.relative_to(target / "data").with_suffix("").as_posix()
        if not match or match[1] != name:
            raise ValueError(f"Unexpected data registration: {path}")
        _, end = json.JSONDecoder().raw_decode(text, match.end())
        if text[end:].strip() != ");":
            raise ValueError(f"Unexpected data registration ending: {path}")
        path.write_text(text[:end] + "," + json.dumps(release) + text[end:], encoding="utf-8")
    return release


def load(name):
    text = (SITE / "data" / f"{name}.js").read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(text, text.index(",") + 1)[0]


def slug(name):  # the same as slug() in measures.js
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"['’]", "", name.lower())).strip("-")


# Match the browser and the ward summaries on values ending in £500 or half a percentage point.
whole = lambda v: int(v + 0.5)
pounds = lambda v: f"£{whole(v / 1000) * 1000:,}"
link = lambda kind, place: f'<a href="../../{kind}/{slug(place["n"])}/">{escape(place["n"])}</a>'
items = lambda rows: "<ul>" + "".join(f"<li>{row}</li>" for row in rows) + "</ul>"


def summary_of(told):
    return "".join(f"<p>{escape(line)}</p>" for line in told["say"]) + f'<p class="cap">{told["dates"]}</p>'


def area_sale_sample(sold):
    price, count = sold[:2]
    if not count:
        return "No standard sales"
    return f"{pounds(price)} from {count:,} standard {'sale' if count == 1 else 'sales'}"


def figures(place, extra, *, area=False):
    sold = place["sold"]
    rows = [
        (f"Typical sold price (median), {SALES_PERIOD}", area_sale_sample(sold))
        if area
        else ("Typical sold price", sold[0] and pounds(sold[0])),
        ("Buy-to-let, company sales and repossessions", extra["btl"] is not None and f"{extra['btl']}%"),
        ("Homes owned by the people living there", f"{whole(place['v'][5])}%"),
        ("Homes rented privately", f"{whole(place['v'][3])}%"),
        ("Takeaways", str(extra["take"])),
    ]
    return [(name, value) for name, value in rows if value]


def area_figures(area, extra, core, facts, name):
    """An area's figures beside the same figures for its borough."""
    here, there = (
        dict(figures(p, x, area=True)) for p, x in ((area, extra), ({"v": core["city"], "sold": core["citySold"]}, facts["city"]))
    )
    for found, place, more in ((here, area["v"], extra), (there, core["city"], facts["city"])):
        found["Homes rented from the council or a housing association"] = f"{whole(place[4])}%"
        found["Homes without a car or van"] = f"{whole(place[2])}%"
        if more["bill"] is not None:
            found["Estimated average council tax bill before discounts, 2026/27"] = f"£{whole(more['bill']):,}"
        found["Crimes recorded in a year"] = f"{more['crimes']:,}"
    return [("Figure", "This area", name)] + [(label, value, there[label]) for label, value in here.items()]


def prices_by_type(sold, city_sold, borough, scope="This ward"):
    def value(sale):
        price, count = sale
        return f"{pounds(price)} ({count:,} {'sale' if count == 1 else 'sales'})" if count else "No sales"

    rows = "".join(
        f'<tr><th scope="row">{label}</th><td>{value(sold[4][kind])}</td><td>{value(city_sold[4][kind])}</td></tr>'
        for kind, label in (("T", "Terraced"), ("S", "Semi-detached"), ("D", "Detached"), ("F", "Flats"))
    )
    return (
        "<section><h2>Median sold prices by property type</h2><table><thead><tr>"
        f'<th scope="col">Property type</th><th scope="col">{scope}</th><th scope="col">{escape(borough)}</th>'
        f"</tr></thead><tbody>{rows}</tbody></table></section>"
    )


def body(title, under, rows, lists, told=None, detail=""):
    said = f"<section><h2>{escape(told['ask'])}</h2>{summary_of(told)}</section>" if told else ""
    table = "".join(
        f'<tr><th scope="row">{name}</th>{"".join(f"<td>{value}</td>" for value in values)}</tr>' for name, *values in rows
    )
    more = "".join(f"<section><h2>{name}</h2>{items(found)}</section>" for name, found in lists if found)
    top = f'<div class="w pad"><h1>{escape(title)}</h1><p class="mute">{under}</p>{said}'
    return f"{top}{table and f'<table>{table}</table>'}{detail}{more}</div>"


def page(path, title, description, content=None, canonical=None):
    """Write one page. A canonical address marks it as a copy of another page, and keeps it out of the sitemap."""
    error = path == "404.html"
    # A missing page can be asked for at any depth, so its links start from the top of the site.
    up = TOP if error else "../" * path.count("/") or "./"
    key = "sefton" if path.startswith("sefton/") else "liverpool" if re.match("(area|ward|place)/", path) else "both"
    head = {"og:type": "website", "og:site_name": "Open Liverpool", "og:title": title, "og:description": description}
    if URL and not error:
        shown, name = PREVIEWS[key]
        head |= {"og:url": URL + (canonical or path), "og:image": f"{URL}{shown}", "og:image:alt": name}
        head |= {"og:image:width": "1200", "og:image:height": "630"}
    tags = [f'<meta property="{name}" content="{escape(value)}">' for name, value in head.items()]
    if error:
        tags = ['<meta name="robots" content="noindex">']
    elif URL:
        tags += [
            f'<link rel="canonical" href="{URL}{canonical or path}">',
            '<meta name="twitter:card" content="summary_large_image">',
        ]
    html = (SITE / "index.html").read_text(encoding="utf-8")
    swaps = [
        (r"<html ", f'<html data-root="{up}" data-release="{RELEASE}" '),
        (r'<meta charset="utf-8">', f'<meta charset="utf-8">\n{SAFETY}'),
        (r"<title>.*?</title>", f"<title>{escape(title)}</title>"),
        (r'<meta name="description"[^>]*>', "\n".join([f'<meta name="description" content="{escape(description)}">', *tags])),
        (r'href="#/contact"', f'href="{up}contact/"'),
        (r'href="#/sources"', f'href="{up}{"sefton/" if key == "sefton" else ""}sources/"'),
    ]
    swaps.append(
        (
            r'<main id="main"',
            '<div id="release-status" class="w pad" role="status"><span>If the interactive page has not loaded, '
            "use your browser’s refresh button or</span> "
            '<a href="" target="_self">reload this page</a>.</div><main id="main"',
        )
    )
    if content:
        swaps.append((r'<p class="w pad">Loading the figures.</p>', content))
    for old, new in swaps:
        html, count = re.subn(old, lambda _, new=new: new, html)
        assert count == 1, old
    # Download the ordered application scripts in parallel on web pages. The source
    # HTML is also used from disk and for the single-file build, so only change this copy.
    html = re.sub(r'<script src="(?=(?:js|vendor)/)', '<script defer src="', html)
    html = re.sub(r'(src|href)="(js/|vendor/|style\.css)', rf'\1="{up}releases/{RELEASE}/\2', html)
    html = re.sub(r'(src|href)="(icon\.svg|apple-touch-icon\.png)', rf'\1="{up}\2', html)
    target = OUT / path if error else OUT / path / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding="utf-8")
    if not error and not canonical:
        addresses.append(URL + path)


def borough(place):
    """Every page of one borough. Liverpool's start at the top, and the others in a folder of their own."""
    core, facts, search, about = (load(place.path + name) for name in ("core", "facts", "search", "about"))
    areas, wards = core["areas"], core["wards"]
    for some in (areas, wards):
        assert len({slug(p["n"]) for p in some}) == len(some), "two places would share an address"
    streets = [[] for _ in areas]
    for name, found in search["streets"]:
        for i in found:
            streets[i].append(name)
    for told in (*about["wards"], *about["names"]):
        told["dates"] = about["dates"]

    everywhere = sorted([("place", p) for p in about["names"]] + [("ward", w) for w in wards], key=lambda p: p[1]["n"])
    front = [link(*p).replace("../../", "./") for p in everywhere]
    others = [p for p in PLACES.values() if p is not place]
    up = "../" * place.path.count("/") or "./"
    beside = [f'<a href="{up}{p.path}">{p.name}</a>' for p in others]
    tools = (
        '<section><h2>Explore the data</h2><p class="actions">'
        f'<a href="{up}compare/">Compare two streets</a>'
        f'<a href="{up}census/">Compare council areas and wards</a>'
        f'<a href="./food/">Food hygiene ratings in {escape(place.name)}</a>'
        "</p></section>"
    )
    lists = [(f"Areas of {place.name}", front), ("Also on this site", beside)]
    covers = place.name if place.path else "Liverpool and Sefton"
    title = f"House prices, crime and food ratings in {covers} | Open Liverpool"  # the same as in front.js
    page(place.path, title, summary, body("Look up a street in Liverpool or Sefton", escape(summary), [], lists, detail=tools))
    for name, heading, about_it in (
        ("food", f"Food hygiene ratings in {place.name}", f"Look up the food hygiene rating of any business in {place.name}."),
        (
            "sources",
            f"Sources and limits for {place.name}",
            f"Where the figures for {place.name} come from, and what they can’t tell you.",
        ),
        (
            "census",
            "Compare Liverpool and Sefton council areas and wards | Census 2001–2021",
            "Compare households and general health across Liverpool and Sefton council areas and wards in 2021. "
            "See how housing and car ownership changed in each council area from 2001 to 2021.",
        ),
        ("compare", "Compare", "Compare two streets in Liverpool or Sefton side by side."),
    ):
        text = body(heading, f"{about_it} This page needs JavaScript.", [], [])
        copy = f"{name}/" if name in ("compare", "census") and place.path else None  # the same page in every borough
        page(f"{place.path}{name}/", f"{heading} | Open Liverpool", about_it, text, copy)
    sentence = lambda rows: ", ".join(f"{name[0].lower()}{name[1:]} {value}" for name, value in rows[:3])
    for i, area in enumerate(areas):
        ward = wards[area["w"]]
        rows = figures(area, facts["areas"][i], area=True)
        sample = rows[0][1]
        price = f"Median sold price {sample}" if area["sold"][1] else sample
        near = [link("area", a) for a in areas if a["w"] == area["w"] and a is not area]
        page(
            f"{place.path}area/{slug(area['n'])}/",
            f"{area['n']}, {place.name} {area['pc']} | Open Liverpool",
            f"{area['n']} and the surrounding area in {ward['n']}, {place.name}. "
            f"{price} ({SALES_PERIOD}). Other figures include {sentence(rows[1:3])}.",
            body(
                area["n"],
                f"{link('ward', ward)}, {place.name}, {area['pc']}. Figures cover the surrounding area. {about['dates']}",
                area_figures(area, facts["areas"][i], core, facts, place.name),
                [("Streets in this area", [escape(s) for s in streets[i]]), (f"More of {escape(ward['n'])}", near)],
                detail=prices_by_type(area["sold"], core["citySold"], place.name, "This area"),
            ),
        )
    for i, ward in enumerate(wards):
        told = about["wards"][i]
        rows = figures(ward, facts["wards"][i])
        has_sales = bool(ward["sold"][1])
        rows.insert(int(has_sales), ("Crimes recorded in a year", f"{facts['wards'][i]['crimes']:,}"))
        if told["rate"]:
            rows.append((f"Crimes per 1,000 residents in mid-{facts['city']['residentsYear']}", f"{told['rate']:,}"))
        partly = {0: "", 1: " (partly in this ward)"}
        inside = [link("area", areas[a]) + partly[part] for a, part in facts["wards"][i]["areas"]]
        shared = [link("place", name) for name in about["names"] if i in name.get("wards", [])]
        page(
            f"{place.path}ward/{slug(ward['n'])}/",
            f"{told['ask']} | Open Liverpool",
            " ".join(
                [f"{ward['n']} ward in {place.name} from public records."]
                + ([told["say"][0]] if has_sales else [])
                + [f"{sentence(rows[int(has_sales) :])}. {about['dates']}"]
            ),
            body(
                ward["n"],
                f"Ward in {place.name}",
                rows,
                [("Small areas", inside), ("Part of", shared)],
                told,
                prices_by_type(ward["sold"], core["citySold"], place.name),
            ),
        )
    for name in about["names"]:
        split = "wards" in name
        inside = [link("ward", wards[i]) for i in name["wards"]] if split else [link("area", areas[i]) for i in name["areas"]]
        kind = ("council ward" if split else "small area") + ("s" if len(inside) > 1 else "")
        page(
            f"{place.path}place/{slug(name['n'])}/",
            f"{name['ask']} | Open Liverpool",
            " ".join([*name["say"][1:], about["dates"]]),
            body(
                name["n"],
                f"{len(inside)} {kind} in {place.name}",
                [],
                [("Wards" if split else "Small areas", inside)],
                name,
            ),
        )


shutil.rmtree(OUT, ignore_errors=True)
shutil.copytree(SITE, OUT)
RELEASE = move_runtime(OUT)
(OUT / "licences.txt").write_text(licences(), encoding="utf-8")
(OUT / ".nojekyll").touch()
# Only Cloudflare reads this. Other hosts can ignore it.
(OUT / "_headers").write_text(HEADERS, encoding="utf-8")
index = (SITE / "index.html").read_text(encoding="utf-8")
summary = re.search(r'name="description" content="([^"]+)"', index)[1]
addresses = []
for each in PLACES.values():
    borough(each)
contact = re.search(r'<template id="contact-content">\s*(.*?)\s*</template>', index, re.S)[1]
page("contact/", "Contact Open Liverpool", "Report a data error or suggest an improvement to Open Liverpool.", contact)
lost = f'<p>The link may be incomplete. <a href="{TOP}">Start from the map</a>.</p>'
page("404.html", "Not found | Open Liverpool", summary, f'<div class="w text"><h1>We can’t find that page</h1>{lost}</div>')
if URL:
    entries = "".join(f"<url><loc>{a}</loc></url>\n" for a in addresses)
    start = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
    sitemap = f"{start}\n{entries}</urlset>\n"
    (OUT / "sitemap.xml").write_text(sitemap, encoding="utf-8")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {URL}sitemap.xml\n", encoding="utf-8")
print(OUT, f"{len(addresses)} pages", "" if URL else "(no SITE_URL, so no preview pictures or sitemap)")
