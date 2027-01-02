"""Checks the copy made by pipeline/pages.py, where every page has its own address."""

import functools
import http.server
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
from urllib.parse import urljoin

import pytest
from periods import for_site
from playwright.sync_api import expect
from test_data import core, data, facts
from test_site import BUNDLE, ROOT, Quiet, look_up


@pytest.fixture(scope="module")
def web_dir(tmp_path_factory):
    # Keep the generator's normal relative paths without touching a developer's preview.
    root = tmp_path_factory.mktemp("pages")
    shutil.copytree(ROOT / "pipeline", root / "pipeline", ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("site", "LICENSE", "DATA-LICENCES.md"):
        (root / name).symlink_to(ROOT / name, target_is_directory=name == "site")
    env = {**os.environ, "SITE_URL": "https://example.org/liverpool"}
    subprocess.run([sys.executable, root / "pipeline/pages.py"], check=True, env=env)
    return root / "dist/web"


def test_docker_pages_stage_matches_static_pages(web_dir, tmp_path):
    # Reproduce the pages stage's actual COPY inventory, not the full pipeline directory.
    # This deliberately handles only the simple local COPY syntax used by this Dockerfile.
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    pages = re.search(r"^FROM [^\n]+ AS pages\n(.*?)(?=^FROM |\Z)", dockerfile, re.M | re.S)
    assert pages, "Dockerfile has no pages stage"
    for line in pages[1].splitlines():
        if not line.startswith("COPY "):
            continue
        *sources, target = shlex.split(line.removeprefix("COPY "))
        assert sources and (len(sources) == 1 or target.endswith("/"))
        assert all(not name.startswith(("/", "-")) and ".." not in name.split("/") for name in (*sources, target))
        destination = tmp_path / target
        for name in sources:
            source = ROOT / name
            if source.is_dir():
                assert len(sources) == 1
                shutil.copytree(source, destination, dirs_exist_ok=True)
            else:
                out = destination / source.name if target.endswith("/") or destination.is_dir() else destination
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, out)

    # The pages image has no project Python packages installed. Ignore the host's PYTHONPATH
    # and site-packages so a missing COPY cannot be masked by imports from the checkout.
    env = {**os.environ, "SITE_URL": "https://example.org/liverpool"}
    subprocess.run([sys.executable, "-E", "-S", "pipeline/pages.py"], cwd=tmp_path, env=env, check=True)
    out = tmp_path / "dist/web"
    expected = {p.relative_to(web_dir) for p in web_dir.rglob("*") if p.is_file()}
    actual = {p.relative_to(out) for p in out.rglob("*") if p.is_file()}
    assert actual == expected
    for name in sorted(expected):
        assert (out / name).read_bytes() == (web_dir / name).read_bytes(), name


@pytest.fixture(scope="module")
def web(web_dir):
    # Served from inside a folder, as some hosts do.
    handler = functools.partial(Quiet, directory=web_dir.parent)
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}/web/"
    s.shutdown()


@pytest.fixture
def page(web, browser):
    errors = []
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    yield page
    page.close()
    assert not errors


def until(page, check):
    """Playwright's own wait_for_function runs text as code inside the page, which the page's rules forbid."""
    for _ in range(100):
        if page.evaluate(check):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"never true: {check}")


def test_generated_scripts_defer_in_the_original_order(web_dir):
    # Generated pages can fetch the application scripts in parallel. The source
    # HTML also runs from disk and is bundled inline, so leave it unchanged.
    source = (ROOT / "site/index.html").read_text(encoding="utf-8")
    scripts = re.findall(r'<script src="([^"]+)"></script>', source)
    assert scripts and all(path.startswith(("js/", "vendor/")) for path in scripts)
    site = "https://example.org/liverpool/"
    (release,) = (web_dir / "releases").iterdir()
    for page in web_dir.rglob("*.html"):
        html = page.read_text(encoding="utf-8")
        deferred = re.findall(r'<script defer src="([^"]+)"></script>', html)
        base = urljoin(site, page.relative_to(web_dir).as_posix())
        assert [urljoin(base, path) for path in deferred] == [
            urljoin(site, f"releases/{release.name}/{path}") for path in scripts
        ], page


def test_every_place_has_its_own_page(web_dir):
    pages = [p.read_text() for kind in ("area", "ward", "place") for p in web_dir.glob(f"**/{kind}/*/index.html")]
    assert len(pages) == 379 + 218
    for pattern in (r"<title>(.*?)</title>", r'name="description" content="(.*?)"', r'rel="canonical" href="(.*?)"'):
        assert len({re.search(pattern, p)[1] for p in pages}) == len(pages)
    assert not any(re.search(r"\b(None|nan|False)\b", p) for p in pages)
    assert (web_dir / "sitemap.xml").read_text().count("<loc>https://example.org/liverpool/") == len(pages) + 9


def test_contact_from_sefton_and_after_reload(web, page):
    page.goto(web + "sefton/")
    expect(page.get_by_role("link", name="Sources", exact=True)).to_be_visible()
    page.get_by_role("link", name="Contact", exact=True).click()
    expect(page.get_by_role("heading", name="Contact", exact=True)).to_be_focused()
    assert page.url == web + "contact/"
    page.reload()
    email = page.get_by_role("link", name="contact@openliverpool.org")
    expect(email).to_have_attribute("href", "mailto:contact@openliverpool.org")
    expect(page.get_by_role("link", name="Open an issue on GitHub")).to_have_attribute(
        "href", "https://github.com/Armadyl00/open-liverpool/issues"
    )


@pytest.mark.parametrize("offline", [False, True])
def test_contact_without_datasets(web, page, offline):
    page.route("**/data/**", lambda route: route.abort())
    page.goto((ROOT / "site/index.html").as_uri() + "#/contact" if offline else web + "contact/")
    expect(page.get_by_role("heading", name="Contact", exact=True)).to_be_visible()
    expect(page.get_by_role("link", name="contact@openliverpool.org")).to_have_attribute(
        "href", "mailto:contact@openliverpool.org"
    )
    expect(page.get_by_role("link", name="Open an issue on GitHub")).to_have_attribute(
        "href", "https://github.com/Armadyl00/open-liverpool/issues"
    )


def test_opens_on_the_right_place(web, page):
    page.goto(web + "area/brampton-drive/")
    title = page.locator("title").text_content()
    expect(page.locator(".sheet")).to_be_visible()
    assert title.startswith(page.locator("h1").inner_text())
    page.locator(".streets summary").click()
    expect(page.locator(".streets li").first).to_be_visible()


def test_moves_between_pages_without_reloading(web, page):
    page.goto(web)
    page.locator(".index a", has_text="Typical home price").click()
    expect(page.locator("[data-key][aria-pressed=true]")).to_have_text("Typical home price")
    page.go_back()
    page.wait_for_selector(".index")
    page.evaluate("window.same = true")
    look_up(page, "L4 0TH")
    expect(page.locator(".title")).to_contain_text("Includes L4 0TH")
    assert re.search(r"/web/area/[a-z0-9-]+/", page.url) and "0TH" not in page.url.upper()
    area = page.url
    page.locator(".title a").first.click()
    page.wait_for_url("**/web/ward/*/")
    page.locator("#show").select_option("tax")
    page.get_by_role("link", name="Sources", exact=True).click()
    expect(page.locator("h1")).to_have_text("Sources and limits")
    assert page.url == f"{web}sources/"
    page.go_back()
    expect(page.locator("#show")).to_have_value("tax")
    page.go_back()
    expect(page.locator(".sheet")).to_be_visible()
    assert page.url == area and page.evaluate("window.same")
    page.reload()
    expect(page.locator(".sheet")).to_be_visible()


def test_chosen_street_and_figure_survive_a_reload(web, page):
    page.goto(web)
    look_up(page, "Lark Lane")
    expect(page.locator("h1")).to_have_text("Lark Lane")
    page.get_by_role("button", name="Homes in fuel poverty").click()
    page.reload()
    expect(page.locator("h1")).to_have_text("Lark Lane")
    expect(page.locator(".sheet tr.on")).to_contain_text("Homes in fuel poverty")


def test_compare(web, page):
    page.goto(f"{web}area/brampton-drive/")
    page.get_by_role("link", name="Compare with another street").click()
    page.get_by_role("combobox", name="Second street").fill("Lark Lane")
    page.get_by_role("option").first.click()
    expect(page.locator(".diff")).to_be_visible()


def test_every_link_in_the_plain_pages_works(web_dir):
    for path in web_dir.glob("*/*/index.html"):
        for href in set(re.findall(r'(?:href|src)="(\.\./[^"#]*)', path.read_text())):
            target = path.parent / href
            assert (target / "index.html" if href.endswith("/") else target).exists(), (path, href)


def test_plain_page_reads_without_scripts(web, browser):
    page = browser.new_context(java_script_enabled=False).new_page()
    page.goto(f"{web}area/brampton-drive/")
    expect(page.locator("h1")).to_have_text("Brampton Drive")
    expect(page.locator("main")).to_contain_text("Typical sold price")
    page.locator("main a").first.click()
    expect(page.locator("main")).to_contain_text("Small areas")
    page.context.close()


def test_figures_come_with_their_context(web, page):
    page.goto(f"{web}?show=resale")
    expect(page.locator(".headline")).to_contain_text(f"Inflation was {for_site()['resales']['whole']['inflation']}%")
    page.goto(f"{web}area/kingsthorne-park/?show=crime")
    expect(page.locator(".detail")).to_contain_text("The same mix of crimes across Liverpool would give 49%")


def test_deprivation_links_use_one_scale_on_a_phone(web, page):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(web + "?show=decile")
    key = page.locator(".mapkey")
    expect(key).to_contain_text("Deprivation compared with the rest of England")
    expect(key.locator("li")).to_have_text(["Average or lower", "High", "Very high"])

    page.goto(web + "area/greenbank-drive/?show=decile")
    summary = page.locator(".deprivation-summary")
    expect(summary).to_contain_text("Very high deprivation. Among the 20% most deprived neighbourhoods in England.")
    assert summary.bounding_box()["y"] < 844
    expect(page.locator(".detail")).to_contain_text("National rank 3,797 of 33,755")
    expect(page.locator(".detail")).to_contain_text("Nearby streets can fall into different neighbourhoods")
    page.get_by_role("tab", name="Homes").click()
    expect(summary).to_be_hidden()
    expect(page.locator(".area-summary")).to_be_visible()

    page.goto(web + "ward/greenbank-park/?show=decile")
    expect(page.locator(".sentence")).to_have_text(
        "Neighbourhoods with homes in this ward have very high to very low deprivation compared with the rest of England."
    )
    expect(page.locator(".rank li", has_text="Greenbank Drive")).to_contain_text("Very high")
    expect(page.locator(".rank li", has_text="Palmerston Road")).to_contain_text("Very low")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_deprivation_compare_names_each_level(web, page):
    page.goto(web + "compare/?areas=E01006551,E01006524&show=decile")
    charts = page.locator(".pair.charts")
    expect(charts).to_contain_text("Very high deprivation")
    expect(charts).to_contain_text("Very low deprivation")
    expect(charts).to_contain_text("Among the 20% most deprived neighbourhoods in England")
    expect(charts).to_contain_text("Among the 10% least deprived neighbourhoods in England")
    row = page.locator(".diff").get_by_role("row", name=re.compile("Deprivation"))
    expect(row).to_contain_text("Greenbank Drive area ranks as more deprived")


def test_picker_shows_whole_names_on_a_phone(web, page):
    page.set_viewport_size({"width": 390, "height": 800})
    page.goto(web + "?show=price")
    page.wait_for_selector("[data-group]")
    cut = "() => [...document.querySelectorAll('.on [data-key]')].filter((b) => b.scrollWidth > b.clientWidth).length"
    for group in ("People", "Homes", "Crime", "Local"):
        page.get_by_role("button", name=group, exact=True).click()
        assert page.locator("[data-key]:visible").count() >= 4 and page.evaluate(cut) == 0


def test_back_returns_to_the_same_place(web, page):
    page.goto(web + "?show=take")
    expect(page.locator(".home .map .leaflet-pane").first).to_be_attached()
    page.evaluate("window.scrollTo(0, 900)")
    until(page, "history.state && history.state.y === Math.round(scrollY) && scrollY > 200")
    page.locator("nav a").first.evaluate("a => a.click()")
    expect(page.locator(".compare")).to_be_visible()
    assert page.evaluate("scrollY") == 0
    page.go_back()
    until(page, "scrollY > 200")


def test_front_page_reaches_every_place_without_scripts(web, browser):
    page = browser.new_context(java_script_enabled=False).new_page()
    page.goto(web)
    expect(page.locator("main li a")).to_have_count(78)  # with a link to Sefton
    page.get_by_role("link", name="Everton", exact=True).click()
    expect(page.locator("main")).to_contain_text("What is Everton, Liverpool like to live in?")
    page.get_by_role("link", name="Everton West").click()
    expect(page.locator("main")).to_contain_text("per 1,000 residents in mid-2025")
    page.context.close()


@pytest.mark.parametrize("path", ["ward/toxteth/", "place/west-derby/", "place/ropewalks/"])
def test_plain_and_live_pages_say_the_same(web, web_dir, page, path):
    plain = (web_dir / path / "index.html").read_text()
    page.goto(web + path)
    expect(page.locator(".like h2")).to_be_visible()
    assert re.search(r"<title>(.*?)</title>", plain)[1] == page.title()
    first = page.locator(".like p").first.inner_text()
    assert f"<p>{first}</p>" in plain
    page.reload()
    expect(page.locator(".like h2")).to_be_visible()


@pytest.mark.parametrize(
    ("path", "dataset", "code"),
    [
        ("ward/west-derby-deysbrook/", "core", "E05015336"),
        ("sefton/ward/dukes/", "sefton/core", "E05016332"),
    ],
)
def test_ward_sold_prices_show_the_mix_and_counts(web, browser, page, path, dataset, code):
    published = data(dataset)
    ward = next(w for w in published["wards"] if w["c"] == code)
    local, borough = ward["sold"], published["citySold"]

    def price(value):
        return f"£{((value + 500) // 1000) * 1000:,}"

    def result(sold):
        value, count = sold[:2]
        return f"{price(value)} ({count:,} {'sale' if count == 1 else 'sales'})" if count else "No sales"

    with browser.new_context(java_script_enabled=False) as context:
        plain = context.new_page()
        plain.goto(web + path)
        page.goto(web + path)
        summary = page.locator(".like p").first
        expect(summary).to_contain_text("mix of property types sold")
        for value, count, *_ in (local, borough):
            expect(summary).to_contain_text(f"{price(value)} from {count:,} sales")
        assert summary.inner_text() in plain.locator('meta[name="description"]').get_attribute("content")
        expect(plain.get_by_text(summary.inner_text(), exact=True)).to_be_visible()

        page.get_by_role("tab", name="Homes").click()
        for view in (plain, page):
            table = view.locator("section", has=view.get_by_role("heading", name="Median sold prices by property type"))
            for kind, label in (("T", "Terraced"), ("S", "Semi-detached"), ("D", "Detached"), ("F", "Flats")):
                row = table.get_by_role("row").filter(has=view.get_by_role("rowheader", name=label, exact=True))
                expect(row.get_by_role("cell")).to_have_text([result(sold) for sold in (local[4][kind], borough[4][kind])])


def test_every_page_carries_the_same_rules_as_nginx(web_dir):
    sent = re.search(r'Content-Security-Policy "([^"]+)"', (ROOT / "nginx.conf").read_text())[1].split("; ")
    sent.remove("frame-ancestors 'none'")  # browsers only accept this one as a header
    pages = [web_dir / "index.html", *(p for kind in ("area", "ward", "place") for p in web_dir.glob(f"{kind}/*/index.html"))]
    for p in pages:
        html = p.read_text()
        rules = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', html)
        assert set(sent) <= set(rules[1].split("; "))
        assert rules.start() < html.index("<link") < html.index("<script"), "the rules only cover what comes after them"


def test_cloudflare_sends_the_same_headers_as_nginx(web_dir):
    ours = dict(re.findall(r"^  ([\w-]+): (.+)$", (web_dir / "_headers").read_text(), re.M))
    nginx = dict(re.findall(r'add_header ([\w-]+) "([^"]+)"', (ROOT / "nginx.conf").read_text()))
    nginx.pop("Cache-Control")
    assert ours == nginx


def test_blocks_added_code_but_keeps_pictures_and_downloads(web, browser):
    page = browser.new_page(accept_downloads=True)
    blocked, asked = [], []
    page.on("console", lambda m: m.type == "error" and blocked.append(m.text))
    page.on("request", lambda r: asked.append(r.url))
    page.goto(web + "area/brampton-drive/?show=private")
    expect(page.locator(".sheet")).to_be_visible()
    page.get_by_role("button", name="Make a picture").click()
    until(page, "document.querySelector('dialog img')?.naturalWidth > 0")
    page.goto(web + "sources/")
    with page.expect_download() as got:
        page.locator(".csv").click()
    assert got.value.suggested_filename == "open-liverpool.csv"
    expect(page.locator("main")).to_contain_text("handles visitors’ IP addresses")
    assert not blocked
    page.evaluate("""() => {
        const inline = document.createElement("script");
        inline.textContent = "window.ran = true";
        const outside = document.createElement("script");
        outside.src = "https://example.com/bad.js";
        document.body.append(inline, outside);
        document.body.insertAdjacentHTML("beforeend", '<img src="missing.png" onerror="window.ran = true">');
    }""")
    page.wait_for_timeout(500)
    assert blocked and not page.evaluate("window.ran")
    assert all(url.startswith((web, "blob:", "data:")) for url in asked if "example.com" not in url)
    page.close()


def test_central_places_show_counts_and_the_rate(web, web_dir, page):
    for kind, name in (
        ("ward", "waterfront-north"),
        ("ward", "city-centre-south"),
        ("place", "liverpool-city-centre"),
        ("place", "ropewalks"),
    ):
        path = f"{kind}/{name}/"
        html = (web_dir / path / "index.html").read_text()
        assert "Police recorded" in html and "per 1,000 residents in mid-2025" in html
        page.goto(web + path)
        expect(page.locator(".like")).to_contain_text("Police recorded")
        if kind == "ward":
            page.get_by_role("tab", name="Crime").click()
        expect(page.locator(".figures")).to_be_visible()
        expect(page.locator(".figures")).to_contain_text("Crimes per 1,000 residents in mid-2025")


def test_static_pages_match_crime_counts_and_round_half_thousands_up(web_dir):
    rounded = 0
    for kind in ("areas", "wards"):
        for place, extra in zip(core[kind], facts[kind], strict=True):
            slug = re.sub(r"[^a-z0-9]+", "-", re.sub(r"['’]", "", place["n"].lower())).strip("-")
            html = (web_dir / kind[:-1] / slug / "index.html").read_text()
            if kind == "wards":
                assert f"Police recorded {extra['crimes']:,} crimes" in html
            price = place["sold"][0]
            if price and price % 1000 == 500:
                rounded += 1
                assert f"£{price + 500:,}" in html
    assert rounded


def test_plain_area_pages_compare_with_the_borough(web_dir):
    for area, extra in zip(core["areas"], facts["areas"], strict=True):
        slug = re.sub(r"[^a-z0-9]+", "-", re.sub(r"['’]", "", area["n"].lower())).strip("-")
        html = (web_dir / "area" / slug / "index.html").read_text()
        crimes = f"<td>{extra['crimes']:,}</td><td>{facts['city']['crimes']:,}</td>"
        assert f'<th scope="row">Crimes recorded in a year</th>{crimes}' in html
        assert "<td>This area</td><td>Liverpool</td>" in html


@pytest.mark.parametrize("prefix", ["", "sefton/"])
def test_static_area_sale_samples_and_previews(web_dir, prefix):
    published = data(prefix + "core")
    period = for_site()["sales"]

    def sample(sold):
        price, count = sold[:2]
        if not count:
            return "No standard sales"
        return f"£{((price + 500) // 1000) * 1000:,} from {count:,} standard {'sale' if count == 1 else 'sales'}"

    borough = sample(published["citySold"])
    for area in published["areas"]:
        slug = re.sub(r"[^a-z0-9]+", "-", re.sub(r"['’]", "", area["n"].lower())).strip("-")
        html = (web_dir / prefix / "area" / slug / "index.html").read_text(encoding="utf-8")
        local = sample(area["sold"])
        assert f"{period}</th><td>{local}</td><td>{borough}</td>" in html
        assert '<th scope="col">Property type</th><th scope="col">This area</th>' in html
        for tag in ('name="description"', 'property="og:description"'):
            preview = re.search(rf'{tag} content="([^"]+)"', html)[1]
            assert "surrounding area" in preview.lower()
            assert local in preview and period in preview


@pytest.mark.parametrize("prefix", ["", "sefton/"])
def test_static_council_tax_estimates_round_to_pounds(web_dir, prefix):
    local_facts = data(prefix + "facts")
    for area, extra in zip(data(prefix + "core")["areas"], local_facts["areas"], strict=True):
        slug = re.sub(r"[^a-z0-9]+", "-", re.sub(r"['’]", "", area["n"].lower())).strip("-")
        html = (web_dir / prefix / "area" / slug / "index.html").read_text()
        label = '<th scope="row">Estimated average council tax bill before discounts, 2026/27</th>'
        if extra["bill"] is None:
            assert label not in html
        else:
            expected = f"<td>£{int(extra['bill'] + 0.5):,}</td><td>£{int(local_facts['city']['bill'] + 0.5):,}</td>"
            assert label + expected in html


def test_release_carries_licences_and_no_source_downloads(web, web_dir, page):
    assert (web_dir / ".nojekyll").is_file()
    assert {p.name for p in web_dir.iterdir() if p.is_dir()} == {
        *("area", "ward", "place", "food", "sources", "contact", "compare", "census", "sefton", "releases")
    }
    assert not any(p.suffix in {".csv", ".py", ".zip", ".env"} for p in web_dir.rglob("*"))
    page.goto(web + "sources/")
    link = page.get_by_role("link", name="Software licences and data credits")
    expect(link).to_have_attribute("href", re.compile(r"licences[.]txt$"))
    notices = (web_dir / "licences.txt").read_text()
    for name in ("LICENSE", "DATA-LICENCES.md", "site/vendor/leaflet-LICENSE.txt", "site/vendor/cabin-OFL.txt"):
        assert (ROOT / name).read_text().strip() in notices


def test_offline_licences_travel_with_the_file(web, page):
    if not BUNDLE.exists():
        pytest.skip("run pipeline/bundle.py first")
    page.goto(BUNDLE.as_uri() + "#/sources")
    page.locator(".notices summary").click()
    for term in ("OpenStreetMap contributors", "HM Land Registry data", "leaflet-LICENSE", "cabin-OFL"):
        expect(page.locator(".notices pre")).to_contain_text(term)


def test_search_keeps_the_postcode_out_of_requests_and_urls(web, page):
    requested = []
    page.on("request", lambda r: requested.append(r.url))
    page.goto(web)
    look_up(page, "L1 4DN")
    expect(page.locator(".title")).to_contain_text("L1 4DN")
    page.get_by_role("tab", name="Crime").click()
    expect(page.locator(".charted")).to_contain_text("Crimes recorded in this area")
    assert all(u.startswith((web, "data:", "blob:")) for u in requested)
    assert all("L14DN" not in u.upper().replace("%20", "").replace("+", "") for u in [page.url, *requested])


@pytest.mark.parametrize("invalid", ["https://someone@example.org/", "https://bad.example/?private", "file:///tmp/"])
def test_rejects_invalid_site_address_before_replacing_output(web_dir, invalid):
    before = (web_dir / "index.html").read_bytes()
    proc = subprocess.run(
        [sys.executable, web_dir.parents[1] / "pipeline/pages.py"], env={**os.environ, "SITE_URL": invalid}, capture_output=True
    )
    assert proc.returncode != 0 and b"SITE_URL" in proc.stderr
    assert before == (web_dir / "index.html").read_bytes()


def test_only_an_analytics_build_allows_the_visit_counter(web_dir):
    rules = "https://static.cloudflareinsights.com"
    assert rules not in (web_dir / "index.html").read_text()


BRAMPTON, OTHER = (next(a for a in core["areas"] if a["n"] == name) for name in ("Brampton Drive", "Kingsthorne Park"))
PAIR = f"{BRAMPTON['c']},{OTHER['c']}"


@pytest.mark.parametrize(
    "old, new",
    [
        ("#/", ""),
        ("#/?show=price&only=price-0", "?show=price&only=price-0"),
        ("#/?show=banks", "?show=banks"),
        ("#/sefton/?show=banks", "sefton/?show=banks"),
        ("#/sources", "sources/"),
        ("#/food", "food/"),
        (f"#/food?place={BRAMPTON['c']}", f"food/?place={BRAMPTON['c']}"),
        ("#/compare", "compare/"),
        (f"#/compare/{BRAMPTON['c']}/{OTHER['c']}?show=price", f"compare/?areas={PAIR}&show=price"),
        (f"#/compare/{BRAMPTON['c']}/{OTHER['c']}?show=price&type=D", f"compare/?areas={PAIR}&show=price&type=D"),
        (f"#/compare/-/{OTHER['c']}", f"compare/?areas=-,{OTHER['c']}"),
        (f"#/area/{BRAMPTON['c']}?show=crime", "area/brampton-drive/?show=crime"),
        ("#/ward/toxteth", "ward/toxteth/"),
        ("#/place/everton", "place/everton/"),
        ("#/sefton/", "sefton/"),
        ("index.html#/sefton/?show=price", "sefton/?show=price"),
        ("#/sefton/?show=price", "sefton/?show=price"),
        ("#/sefton/sources", "sefton/sources/"),
        ("#/sefton/food", "sefton/food/"),
        ("#/sefton/ward/dukes", "sefton/ward/dukes/"),
        ("sefton/#/", ""),
    ],
)
def test_old_links_move_to_plain_addresses_that_reload(web, page, old, new):
    page.goto(web + old)
    page.wait_for_url(web + new)
    expect(page.locator("h1").first).to_be_visible()
    heading, title = page.locator("h1").first.inner_text(), page.title()
    assert "find that page" not in heading
    assert page.reload().status in (200, 304)  # 304 when the browser checks its own copy
    until(page, "document.querySelector('nav')")
    expect(page.locator("h1").first).to_have_text(heading)
    assert (page.url, page.title()) == (web + new, title)


def test_an_old_link_keeps_its_street_and_back_leaves_the_site(web, page):
    page.goto(web + "sources/", wait_until="networkidle")
    page.goto(f"{web}#/area/{BRAMPTON['c']}?street=Brampton+Drive&show=price", wait_until="networkidle")
    page.wait_for_url(f"{web}area/brampton-drive/?street=Brampton+Drive&show=price")
    page.go_back(wait_until="networkidle")
    assert page.url == web + "sources/"


@pytest.mark.parametrize(
    "path", ["", "sefton/", "sources/", "sefton/sources/", "food/", "sefton/food/", "compare/", "census/", "sefton/census/"]
)
def test_main_pages_have_the_same_title_before_and_after_loading(web, web_dir, page, path):
    title = re.search(r"<title>(.*?)</title>", (web_dir / path / "index.html").read_text())[1]
    page.goto(web + path)
    until(page, "document.querySelector('nav')")
    until(page, "!document.querySelector('main').innerText.includes('needs JavaScript')")
    assert page.title() == title


def test_links_and_the_borough_switch_have_no_hash(web, page):
    for path in ("", "?show=price", "sefton/", f"compare/?areas={PAIR}", "food/", "sources/", "area/brampton-drive/"):
        page.goto(web + path)
        until(page, "document.querySelector('nav')")
        links = page.evaluate("[...document.querySelectorAll('a[href]')].map((a) => a.href)")
        assert links and not [a for a in links if "#/" in a]
    page.goto(web + "?show=price")
    page.locator(".boroughs a", has_text="Sefton").click()
    page.wait_for_url(web + "sefton/?show=price")


def test_link_previews_show_the_right_borough(web_dir):
    for path, name in (("", "both"), ("ward/toxteth/", "liverpool"), ("sefton/", "sefton"), ("sefton/ward/dukes/", "sefton")):
        html = (web_dir / path / "index.html").read_text()
        assert f'content="https://example.org/liverpool/preview-{name}.png"' in html and "og:image:alt" in html
        assert (web_dir / f"preview-{name}.png").is_file()


@pytest.fixture
def hosted(web_dir, tmp_path):
    """The site at the top of an address, answering a wrong link with 404.html as Cloudflare does."""
    shutil.copytree(web_dir.parents[1] / "pipeline", tmp_path / "pipeline")
    for name in ("site", "LICENSE", "DATA-LICENCES.md"):
        (tmp_path / name).symlink_to(ROOT / name, target_is_directory=name == "site")
    env = {**os.environ, "SITE_URL": "https://example.org/"}
    subprocess.run([sys.executable, tmp_path / "pipeline/pages.py"], check=True, env=env)
    out = tmp_path / "dist/web"

    class Host(Quiet):
        def send_error(self, code, *_):
            body = (out / "404.html").read_bytes()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Host, directory=out))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}/"
    s.shutdown()


def test_explicit_index_files_open_the_borough_map(hosted, web, page):
    for base in (hosted, web):
        for path, name in (("", "Liverpool"), ("sefton/", "Sefton")):
            url = base + path + "index.html"
            assert page.goto(url).status == 200
            current = page.locator(".boroughs [aria-current]")
            expect(current).to_have_text(name)
            page.goto(url + "?show=price")
            expect(page.get_by_role("button", name="Typical home price", pressed=True)).to_be_visible()
            expect(current).to_have_text(name)


def test_a_wrong_address_gets_our_own_page(hosted, browser):
    page = browser.new_page()
    for path in ("nonsense", "nonsense/index.html", "area/no-such-street/", "sefton/ward/nowhere/deeper/"):
        assert page.goto(hosted + path).status == 404
        expect(page.locator("nav a")).to_have_count(2)
        expect(page.locator("h1")).to_have_text("We can’t find that page")
        assert page.locator('meta[name="robots"]').get_attribute("content") == "noindex"
    page.get_by_role("link", name="start from the map").click()
    expect(page.locator(".index")).to_be_visible()
    look_up(page, "Lark Lane")
    expect(page.locator("h1")).to_have_text("Lark Lane")
    page.close()


def test_a_postcodes_ward_survives_a_refresh_without_reaching_the_address(web, page):
    page.goto(web + "?show=price")
    look_up(page, "L3 1BJ")
    note = page.locator(".postcode-note").first
    expect(note).to_contain_text("This area also crosses into")
    kept, ward = note.inner_text(), page.evaluate("history.state.ward")
    assert ward not in page.url and "1BJ" not in page.url.upper()
    page.reload()
    expect(note).to_have_text(kept)
    # Swapping an old link must not lose what this tab remembers.
    page.evaluate(
        """([ward, name]) => {
        history.replaceState({ ...history.state, y: 0 }, "", `${ROOT}#/area/${name}${location.search}`);
        return route();
    }""",
        [ward, page.url.split("/area/")[1].split("/")[0]],
    )
    expect(note).to_have_text(kept)
    assert "#" not in page.url and page.evaluate("history.state.ward") == ward
    page.locator(".with").click()
    page.wait_for_url(re.compile(r"/web/compare/\?areas="))
    page.get_by_role("combobox", name="Second street").fill("Lark Lane")
    page.get_by_role("option").first.click()
    expect(page.locator(".diff")).to_be_visible()
    wards = page.locator(".pair section > .mute")
    before = wards.all_inner_texts()
    page.reload()
    expect(page.locator(".diff")).to_be_visible()
    assert wards.all_inner_texts() == before and page.evaluate("history.state.wards")[0] == ward
    assert ward not in page.url


def test_census_search_and_shared_links(web, web_dir, page):
    url = "https://example.org/liverpool/census/"
    assert (web_dir / "sitemap.xml").read_text().count(f"<loc>{url}</loc>") == 1
    heading = "Compare Liverpool and Sefton council areas and wards | Census 2001–2021"
    for path in ("index.html", "sefton/index.html"):
        assert "Compare council areas and wards" in (web_dir / path).read_text()
    for path in ("census/", "sefton/census/"):
        html = (web_dir / path / "index.html").read_text()
        assert f'rel="canonical" href="{url}"' in html
        assert f'property="og:url" content="{url}"' in html
        assert f"<title>{heading} | Open Liverpool</title>" in html
        assert heading in html.split("<main")[-1]
        assert "Compare households and general health across Liverpool and Sefton council areas and wards" in html
        assert "housing and car ownership changed in each council area" in html
    page.goto(web + "compare/?view=census&left=Sefton&right=Liverpool")
    expect(page).to_have_title(f"{heading} | Open Liverpool")
    first = page.locator(".census-pickers select").first
    expect(first).to_have_value("Sefton")
    first.select_option("E05015288")
    page.wait_for_url(web + "census/?left=E05015288&right=Liverpool")
    page.reload()
    expect(first).to_have_value("E05015288")
