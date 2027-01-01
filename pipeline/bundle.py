"""Pack the whole site into one HTML file that opens without a server: dist/Open-Liverpool.html"""

import base64
import re
from html import escape
from pathlib import Path

from notices import licences

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
read = lambda name: (SITE / name).read_text(encoding="utf-8")
uri = lambda name, kind: f"data:{kind};base64," + base64.b64encode((SITE / name).read_bytes()).decode()
script = lambda text: "<script>" + text.replace("</script", "<\\/script") + "</script>"

page = read("index.html")
css = read("style.css").replace("vendor/cabin.woff2", uri("vendor/cabin.woff2", "font/woff2"))
leaflet_css = re.sub(r"url\(images/[^)]+\)", "none", read("vendor/leaflet.css"))
# Data files are JSON values passed to OL.data(). Escape every less-than sign in the
# JSON strings so the HTML parser cannot treat source names as script tags or comments.
# JSON unicode escapes preserve the original values when JavaScript reads them.
data = "\n".join(p.read_text(encoding="utf-8").replace("<", r"\u003c") for p in sorted((SITE / "data").rglob("*.js")))
swaps = {
    '<link rel="icon" href="icon.svg" type="image/svg+xml">': f'<link rel="icon" href="{uri("icon.svg", "image/svg+xml")}">',
    '<link rel="apple-touch-icon" href="apple-touch-icon.png">\n': "",
    '<link rel="stylesheet" href="vendor/leaflet.css">': f"<style>{leaflet_css}</style>",
    '<link rel="stylesheet" href="style.css">': f"<style>{css}</style>",
    '<script src="vendor/leaflet.js"></script>': script(
        read("vendor/leaflet.js").replace("//# sourceMappingURL=leaflet.js.map", "")
    ),
}
for name in re.findall(r'<script src="(js/[^"]+)">', page):
    swaps[f'<script src="{name}"></script>'] = script(read(name)) + (script(data) if name == "js/map.js" else "")
for old, new in swaps.items():
    assert page.count(old) == 1, old
    page = page.replace(old, new)
# Licence notices must still travel with the single file when it is copied out of the repository.
# A direct visit to #/sources can render before the parser reaches the end of the document.
page = page.replace("<body>", f'<body><template id="licences">{escape(licences())}</template>', 1)
out = ROOT / "dist" / "Open-Liverpool.html"
out.parent.mkdir(exist_ok=True)
out.write_text(page, encoding="utf-8")
print(out, f"{out.stat().st_size / 1e6:.1f} MB")
