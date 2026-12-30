"""Draw the pictures shown beside shared links, and the icon for a phone's home screen: site/*.png

Run it again when ward boundaries change or a borough is added.
"""

from pathlib import Path

from playwright.sync_api import sync_playwright

SITE = Path(__file__).resolve().parent.parent / "site"
FONT = (SITE / "vendor/cabin.woff2").as_uri()
PICTURES = {
    "both": ("Liverpool and Sefton", "liverpool", "sefton"),
    "liverpool": ("Liverpool", "liverpool"),
    "sefton": ("Sefton", "sefton"),
}
STYLE = """
* { box-sizing: border-box; margin: 0 }
body { width: 1200px; height: 630px; display: flex; background: #fff; color: #22282c; font-family: Cabin }
.say { width: 548px; padding: 118px 0 0 64px }
.say svg { height: 100px; display: block; margin-left: -7px }
h1 { font-size: 88px; line-height: 80px; letter-spacing: -2px; margin: 20px 0 32px; font-weight: 700 }
p { font-size: 31px; line-height: 38px }
.map { width: 652px; background: #eaf1f3; position: relative }
.map svg { position: absolute; left: 40px; top: 24px; width: 572px; height: 552px }
.map path { fill: #236c84; stroke: #eaf1f3; stroke-width: 1.500; vector-effect: non-scaling-stroke }
small { position: absolute; right: 14px; bottom: 10px; text-align: right; font-size: 14px; line-height: 17px; color: #3f4a4f }
"""
WARDS = """async (names) => {
    const places = names.map((name) => PLACES[name]);
    await Promise.all(places.map(ready));
    const rings = places.flatMap((place) => place.core.wards.map((ward) => ward.rings));
    const [a, b, c, d] = OL.bounds(rings.flat());
    const paths = rings.map((ward) => `<path d="${ward.map((ring) => "M" + ring.join("L") + "Z").join("")}"/>`);
    return `<svg viewBox="${a} ${b} ${c - a} ${d - b}">${paths.join("")}</svg>`;
}"""

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1200, "height": 630})
    for name, (where, *places) in PICTURES.items():
        page.goto((SITE / "index.html").as_uri())
        wards, logo = page.evaluate(WARDS, places), page.evaluate("LOGO")
        page.set_content(f"""<!doctype html><style>
            @font-face {{ font-family: Cabin; src: url({FONT}); font-weight: 400 700 }}{STYLE}</style>
            <div class="say">{logo}<h1>Open<br>Liverpool</h1><p>Explore your street and ward<br>in {where}.</p></div>
            <div class="map">{wards}<small>Ward boundaries · Office for National Statistics, OGL v3.0<br>
            Contains OS data © Crown copyright and database right 2026.</small></div>""")
        page.evaluate("document.fonts.ready")
        assert page.evaluate("document.fonts.check('700 88px Cabin')")
        page.screenshot(path=SITE / f"preview-{name}.png")
    page.set_viewport_size({"width": 180, "height": 180})
    style = "body { margin: 0; background: #fff } svg { display: block; height: 124px; margin: 28px auto }"
    page.set_content(f"<style>{style}</style>{logo}")
    page.screenshot(path=SITE / "apple-touch-icon.png")
    browser.close()
