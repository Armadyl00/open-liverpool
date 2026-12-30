"""Checks the copy made by pipeline/pages.py, where every area and ward has its own address."""

import functools
import http.server
import os
import re
import shutil
import subprocess
import sys
import threading

import pytest
from playwright.sync_api import expect
from test_site import ROOT, Quiet, look_up


@pytest.fixture(scope="module")
def web_dir(tmp_path_factory):
    # Keep the generator's normal relative paths without touching a developer's preview.
    root = tmp_path_factory.mktemp("pages")
    (root / "pipeline").mkdir()
    shutil.copyfile(ROOT / "pipeline/pages.py", root / "pipeline/pages.py")
    (root / "site").symlink_to(ROOT / "site", target_is_directory=True)
    env = {**os.environ, "SITE_URL": "https://example.org/liverpool"}
    subprocess.run([sys.executable, root / "pipeline/pages.py"], check=True, env=env)
    return root / "dist/web"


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


def test_every_place_has_its_own_page(web_dir):
    pages = [p.read_text() for kind in ("area", "ward", "place") for p in web_dir.glob(f"{kind}/*/index.html")]
    assert len(pages) == 379
    for pattern in (r"<title>(.*?)</title>", r'name="description" content="(.*?)"', r'rel="canonical" href="(.*?)"'):
        assert len({re.search(pattern, p)[1] for p in pages}) == 379
    assert not any(re.search(r"\b(None|nan|False)\b", p) for p in pages)
    assert (web_dir / "sitemap.xml").read_text().count("<loc>https://example.org/liverpool/") == 380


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
    assert page.url == f"{web}#/sources"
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
    page.goto(f"{web}#/?show=resale")
    expect(page.locator(".headline")).to_contain_text("Inflation was 72%")
    page.goto(f"{web}area/kingsthorne-park/?show=crime")
    expect(page.locator(".detail")).to_contain_text("The same mix of crimes across Liverpool would give 49%")


def test_picker_shows_whole_names_on_a_phone(web, page):
    page.set_viewport_size({"width": 390, "height": 800})
    page.goto(web + "#/?show=price")
    page.wait_for_selector("[data-group]")
    cut = "() => [...document.querySelectorAll('.on [data-key]')].filter((b) => b.scrollWidth > b.clientWidth).length"
    for group in ("People", "Homes", "Crime", "Local"):
        page.get_by_role("button", name=group, exact=True).click()
        assert page.locator("[data-key]:visible").count() >= 4 and page.evaluate(cut) == 0


def test_back_returns_to_the_same_place(web, page):
    page.goto(web + "#/?show=take")
    page.mouse.wheel(0, 900)
    until(page, "history.state && history.state.y === Math.round(scrollY) && scrollY > 200")
    page.locator("nav a").first.evaluate("a => a.click()")
    expect(page.locator(".compare")).to_be_visible()
    assert page.evaluate("scrollY") == 0
    page.go_back()
    until(page, "scrollY > 200")


def test_front_page_reaches_every_place_without_scripts(web, browser):
    page = browser.new_context(java_script_enabled=False).new_page()
    page.goto(web)
    expect(page.locator("main li a")).to_have_count(77)
    page.get_by_role("link", name="Everton", exact=True).click()
    expect(page.locator("main")).to_contain_text("What is Everton, Liverpool like to live in?")
    page.get_by_role("link", name="Everton West").click()
    expect(page.locator("main")).to_contain_text("for every 1,000 residents")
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


def test_every_page_carries_the_same_rules_as_nginx(web_dir):
    sent = re.search(r'Content-Security-Policy "([^"]+)"', (ROOT / "nginx.conf").read_text())[1].split("; ")
    pages = [web_dir / "index.html", *(p for kind in ("area", "ward", "place") for p in web_dir.glob(f"{kind}/*/index.html"))]
    for p in pages:
        html = p.read_text()
        rules = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', html)
        assert set(sent) <= set(rules[1].split("; "))
        assert rules.start() < html.index("<link") < html.index("<script"), "the rules only cover what comes after them"


def test_blocks_added_code_but_keeps_pictures_and_downloads(web, browser):
    page = browser.new_page(accept_downloads=True)
    blocked, asked = [], []
    page.on("console", lambda m: m.type == "error" and blocked.append(m.text))
    page.on("request", lambda r: asked.append(r.url))
    page.goto(web + "area/brampton-drive/?show=private")
    expect(page.locator(".sheet")).to_be_visible()
    page.get_by_role("button", name="Make a picture").click()
    until(page, "document.querySelector('dialog img')?.naturalWidth > 0")
    page.goto(web + "#/sources")
    with page.expect_download() as got:
        page.locator(".csv").click()
    assert got.value.suggested_filename == "open-liverpool.csv"
    expect(page.locator("main")).to_contain_text("records visitors’ IP addresses")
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
