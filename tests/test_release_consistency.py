"""Hosted releases reject inconsistent or missing data registrations; raw source stays unchanged."""

import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
from urllib.parse import urljoin, urlsplit

import pytest
from playwright.sync_api import expect
from test_pages import web, web_dir  # noqa: F401

# ruff: noqa: F811
from test_site import ROOT


def test_release_values_and_paths(web_dir):
    (release,) = (web_dir / "releases").iterdir()
    assert re.fullmatch(r"[0-9a-f]{64}", release.name)
    assert not any((web_dir / folder).exists() for folder in ("data", "js", "vendor", "style.css"))
    for path in (ROOT / "site/data").rglob("*.js"):
        source = path.read_text()
        text = (release / "data" / path.relative_to(ROOT / "site/data")).read_text()
        start = source.index(",") + 1
        raw, end = json.JSONDecoder().raw_decode(source, start)
        changed, changed_end = json.JSONDecoder().raw_decode(text, start)
        assert raw == changed
        assert text[:start] == source[:start]
        assert text[changed_end:] == "," + json.dumps(release.name) + source[end:]
    for path in (web_dir / "index.html", web_dir / "sefton/index.html", web_dir / "404.html"):
        assert f'data-release="{release.name}"' in path.read_text()


@pytest.mark.parametrize("borough", ["", "sefton/"])
@pytest.mark.parametrize("kind", ["missing", "wrong-release", "wrong-name"])
def test_invalid_registration_then_retry(web, web_dir, browser, borough, kind):
    (release,) = (web_dir / "releases").iterdir()
    name = borough + "food"
    filename = release / "data" / (name + ".js")
    correct = filename.read_text()
    bad = {
        "missing": "/* no registration */",
        "wrong-release": correct.replace(release.name, "0" * 64),
        "wrong-name": correct.replace('OL.data("' + name + '"', 'OL.data("unrelated"'),
    }[kind]
    page = browser.new_page()
    pattern = "**/data/" + name + ".js"
    try:
        page.route(pattern, lambda route: route.fulfill(status=200, content_type="application/javascript", body=bad))
        page.goto(web + borough + "food/")
        expect(page.get_by_role("alert")).to_contain_text("ratings couldn’t load")
        page.unroute(pattern)
        page.route(pattern, lambda route: route.fulfill(status=200, content_type="application/javascript", body=correct))
        page.get_by_role("button", name="Try again").click()
        expect(page.locator("table")).to_be_visible()
    finally:
        page.close()


@pytest.mark.parametrize("borough", ["", "sefton/"])
def test_old_core_rejects_later_reordered_facts_and_about(web, web_dir, browser, borough):
    (release,) = (web_dir / "releases").iterdir()
    page = browser.new_page()
    try:
        page.goto(web + "contact/")
        expect(page.get_by_role("heading", name="Contact", exact=True)).to_be_visible()
        # Load core as an old visitor; the later release has the same row count but reorders two rows.
        page.evaluate("(name) => OL.load(name).then(() => true)", borough + "core")
        for name, key in (("facts", "areas"), ("about", "wards")):
            filename = release / "data" / (borough + name + ".js")
            correct = filename.read_text()
            start = correct.index(",") + 1
            data, _ = json.JSONDecoder().raw_decode(correct, start)
            data[key][0], data[key][1] = data[key][1], data[key][0]
            wrong = correct[:start] + json.dumps(data) + "," + json.dumps("1" * 64) + ");"
            pattern = "**/data/" + borough + name + ".js"

            def replace(route, _request, body=wrong):
                route.fulfill(status=200, content_type="application/javascript", body=body)

            page.route(pattern, replace)
            result = page.evaluate(
                "(name) => Promise.all([OL.load(name), OL.load(name)].map(p => p.then(() => 'wrong', () => 'rejected')))",
                borough + name,
            )
            assert result == ["rejected", "rejected"]
            assert not page.evaluate("(name) => Object.hasOwn(OL.store, name)", borough + name)
            page.unroute(pattern)

            def restore(route, _request, body=correct):
                route.fulfill(status=200, content_type="application/javascript", body=body)

            page.route(pattern, restore)
            assert page.evaluate("(name) => OL.load(name).then(() => true)", borough + name)
            page.unroute(pattern)
        assert page.evaluate(
            "(prefix) => OL.store[prefix+'core'].areas.length === OL.store[prefix+'facts'].areas.length", borough
        )
    finally:
        page.close()


@pytest.fixture(scope="module")
def next_release(tmp_path_factory, web_dir):
    root = tmp_path_factory.mktemp("new-release")
    shutil.copytree(ROOT / "pipeline", root / "pipeline", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "site", root / "site")
    for name in ("LICENSE", "DATA-LICENCES.md"):
        (root / name).symlink_to(ROOT / name)
    with (root / "site/style.css").open("a") as output:
        output.write("\n/* later valid release */\n")
    subprocess.run(
        [sys.executable, root / "pipeline/pages.py"],
        check=True,
        env={**os.environ, "SITE_URL": "https://example.org/liverpool"},
    )
    return root / "dist/web"


@pytest.mark.parametrize("borough", ["", "sefton/"])
def test_removed_release_requires_reload(web, web_dir, browser, borough, next_release):
    (old,) = (web_dir / "releases").iterdir()
    (new,) = (next_release / "releases").iterdir()
    assert old.name != new.name and not (next_release / "releases" / old.name).exists()
    page = browser.new_page()
    try:
        page.goto(web + "contact/")
        expect(page.get_by_role("heading", name="Contact", exact=True)).to_be_visible()
        assert page.evaluate("() => document.documentElement.dataset.release") == old.name

        def deployed(route):
            path = urlsplit(route.request.url).path.removeprefix("/web/")
            file = next_release / path
            if path.endswith("/") or not path:
                file /= "index.html"
            if file.is_file():
                route.fulfill(path=file, content_type=mimetypes.guess_type(file)[0] or "application/octet-stream")
            else:
                route.fulfill(status=404, body="Not found")

        page.route("**/web/**", deployed)
        page.evaluate("(url) => {go(url)}", web + borough + "food/")
        expect(page.get_by_role("alert")).to_contain_text("data couldn’t load")
        page.get_by_role("button", name="Reload the page").click()
        expect(page.locator("table")).to_be_visible()
        assert page.evaluate("() => document.documentElement.dataset.release") == new.name
    finally:
        page.close()


@pytest.mark.parametrize("borough", ["", "sefton/"])
@pytest.mark.parametrize("legacy", [False, True])
def test_old_html_without_runtime_has_working_reload(web, web_dir, browser, borough, next_release, legacy):
    (old,) = (web_dir / "releases").iterdir()
    (new,) = (next_release / "releases").iterdir()
    path = "" if legacy else borough + "food/"
    current_url = web + borough + "food/?q=coffee"
    url = web + "#/" + borough + "food?q=coffee" if legacy else current_url
    page = browser.new_page()
    document_requests = 0

    def deployed(route):
        nonlocal document_requests
        relative = urlsplit(route.request.url).path.removeprefix("/web/")
        file = next_release / relative
        if relative.endswith("/") or not relative:
            file /= "index.html"
        if route.request.is_navigation_request() and relative == path:
            document_requests += 1
            if document_requests == 1:
                file = web_dir / relative / "index.html"
        if file.is_file():
            route.fulfill(path=file, content_type=mimetypes.guess_type(file)[0] or "application/octet-stream")
        else:
            route.fulfill(status=404, body="Not found")

    try:
        page.route("**/web/**", deployed)
        page.goto(url)
        assert page.evaluate("() => document.documentElement.dataset.release") == old.name
        assert page.evaluate("() => typeof OL") == "undefined"
        expect(page.locator("h1")).to_be_visible()
        expect(page.locator("#release-status")).to_be_visible()
        if legacy:
            # Without any script, no HTML href can recover the visitor's client-only fragment.
            # The browser refresh control preserves it; normal route modernisation then runs.
            expect(page.locator("#release-status")).to_contain_text("browser’s refresh button")
            page.reload()
        else:
            page.locator("#release-status a").click()
        expect(page.locator("table")).to_be_visible()
        expect(page.locator("#release-status")).to_be_hidden()
        assert page.evaluate("() => document.documentElement.dataset.release") == new.name
        assert page.url == current_url and document_requests == 2
    finally:
        page.close()


@pytest.mark.parametrize("borough,street", [("", "Lark Lane"), ("sefton/", "Sandbrook Road")])
@pytest.mark.parametrize("kind", ["network", "version"])
def test_optional_street_asset_error_is_visible_and_recovers(web, web_dir, browser, borough, street, kind):
    (release,) = (web_dir / "releases").iterdir()
    filename = release / "data" / (borough + "onstreet.js")
    correct = filename.read_text()
    pattern = "**/data/" + borough + "onstreet.js"
    page = browser.new_page()
    try:
        page.goto(web + borough)
        expect(page.get_by_role("combobox", name="Street or postcode")).to_be_visible()
        expect(page.locator("#release-status")).to_be_hidden()
        if kind == "version":
            wrong = correct.replace(release.name, "0" * 64)
            page.route(pattern, lambda route: route.fulfill(status=200, content_type="application/javascript", body=wrong))
        else:
            page.route(pattern, lambda route: route.fulfill(status=404, body="Not found"))
        # Sandbrook Road is ambiguous between boroughs; supply its public ward
        # rather than bypassing the explicit choice introduced since the first prototype.
        page.get_by_role("combobox", name="Street or postcode").fill(street + (", Ainsdale" if borough else ""))
        page.get_by_role("button", name="Search", exact=True).click()
        expect(page.locator("h1")).to_have_text(street)
        expect(page.locator(".sheet")).to_be_visible()  # optional onStreet failure must not block the area
        expect(page.locator("#release-status")).to_contain_text(
            "data version doesn’t match" if kind == "version" else "Some data couldn’t load"
        )
        expect(page.locator("#release-status")).to_be_visible()
        page.unroute(pattern)
        page.route(pattern, lambda route: route.fulfill(status=200, content_type="application/javascript", body=correct))
        url = page.url
        page.locator("#release-status a").click()
        expect(page.locator(".onstreet")).to_be_visible()
        expect(page.locator("#release-status")).to_be_hidden()
        assert page.url == url
    finally:
        page.close()


def test_offline_has_no_hosted_reload_banner(browser):
    page = browser.new_page()
    try:
        page.goto((ROOT / "site/index.html").as_uri() + "#/")
        expect(page.get_by_role("combobox", name="Street or postcode")).to_be_visible()
        expect(page.locator("#release-status")).to_have_count(0)
    finally:
        page.close()


@pytest.mark.parametrize(
    "borough,route,actual", [("", "area/penny-lane/", "£922"), ("sefton/", "area/stuart-road-north/", "£944")]
)
@pytest.mark.parametrize("kind", ["network", "version"])
def test_optional_indicators_reject_wrong_release_and_recover(web, web_dir, browser, borough, route, actual, kind):
    (release,) = (web_dir / "releases").iterdir()
    name = borough + "indicators"
    correct = (release / "data" / (name + ".js")).read_text()
    pattern = "**/data/" + name + ".js"
    page = browser.new_page(viewport={"width": 390, "height": 800})
    try:
        if kind == "version":
            wrong = correct.replace(release.name, "0" * 64)
            page.route(pattern, lambda route: route.fulfill(status=200, content_type="application/javascript", body=wrong))
        else:
            page.route(pattern, lambda route: route.fulfill(status=404, body="Not found"))
        page.goto(web + borough + route)
        page.get_by_role("tab", name="Homes").click()
        expect(page.locator(".extra")).to_contain_text("Additional local figures unavailable.")
        expect(page.locator(".housing-affordability")).to_be_visible()
        expect(page.locator("#release-status")).to_contain_text(
            "data version doesn’t match" if kind == "version" else "Some data couldn’t load"
        )
        assert not page.evaluate("(name) => Object.hasOwn(OL.store, name)", name)
        url = page.url
        page.unroute(pattern)
        page.locator("#release-status a").click()
        expect(page.locator(".indicators")).to_contain_text(actual)
        expect(page.locator("#release-status")).to_be_hidden()
        assert page.url == url
    finally:
        page.close()


@pytest.mark.parametrize("borough,practice", [("", "N82053"), ("sefton/", "N84012")])
def test_optional_gp_appointments_reject_wrong_release_and_recover(web, web_dir, browser, borough, practice):
    (release,) = (web_dir / "releases").iterdir()
    name = borough + "gpappointments"
    correct = (release / "data" / (name + ".js")).read_text()
    wrong = correct.replace(release.name, "0" * 64)
    pattern = "**/data/" + name + ".js"
    page = browser.new_page(viewport={"width": 390, "height": 800})
    try:
        page.route(pattern, lambda route: route.fulfill(status=200, content_type="application/javascript", body=wrong))
        page.goto(web + borough + "?show=gps")
        page.get_by_role("button", name="Show all", exact=False).click()
        box = page.locator(".gp-appointments")
        box.locator("summary").click()
        expect(box).to_contain_text("Recorded appointment data unavailable.")
        expect(page.locator("#release-status")).to_contain_text("data version doesn’t match")
        assert not page.evaluate("(name) => Object.hasOwn(OL.store, name)", name)
        page.unroute(pattern)
        page.locator("#release-status a").click()
        page.get_by_role("button", name="Show all", exact=False).click()
        box.locator("summary").click()
        expect(box.locator("tbody")).to_contain_text(practice)
        expect(page.locator("#release-status")).to_be_hidden()
    finally:
        page.close()


@pytest.mark.parametrize("width", [320, 390, 1280])
def test_release_startup_uses_no_space_while_waiting_for_data(web, web_dir, browser, width):
    (release,) = (web_dir / "releases").iterdir()
    page = browser.new_page(viewport={"width": width, "height": 800})
    app = "**/js/app.js"
    try:
        page.route(app, lambda route: route.abort())
        page.goto(web)
        status = page.locator("#release-status")
        expect(status).to_be_hidden()
        # Compare the static content with and without the entire fallback element.
        bounds = status.evaluate("""el => {
            const main = document.querySelector('main');
            const before = main.getBoundingClientRect().top;
            const height = el.getBoundingClientRect().height;
            el.hidden = true;
            const after = main.getBoundingClientRect().top;
            el.hidden = false;
            return {height, before, after};
        }""")
        assert bounds["height"] == 0 and bounds["before"] == bounds["after"]
        expect(page.locator("main h1")).to_be_visible()

        # Allow the real app to start, but pause its first data request.
        page.evaluate("""() => {
            const load = OL.load;
            OL.load = (name, ...args) => name === 'core'
                ? new Promise(resolve => { window.resumeCore = () => resolve(load(name, ...args)); })
                : load(name, ...args);
        }""")
        page.unroute(app)
        page.add_script_tag(url=urljoin(web, f"releases/{release.name}/js/app.js"))
        page.wait_for_function("typeof window.resumeCore === 'function'")
        assert status.evaluate("(el) => el.hidden")
        assert status.evaluate("(el) => el.getBoundingClientRect().height") == 0
        expect(page.locator("main h1")).to_be_visible()
        page.evaluate("window.resumeCore()")
        expect(page.get_by_role("combobox", name="Street or postcode")).to_be_visible()
        expect(status).to_be_hidden()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    finally:
        page.close()


def test_missing_app_with_styles_reveals_delayed_reload(web, browser):
    page = browser.new_page(viewport={"width": 390, "height": 800})
    app = "**/js/app.js"
    try:
        page.route(app, lambda route: route.abort())
        page.goto(web + "contact/")
        status = page.locator("#release-status")
        expect(status).to_be_hidden()
        expect(page.get_by_role("heading", name="Contact", exact=True)).to_be_visible()
        expect(status).to_be_visible(timeout=12000)
        expect(status.get_by_role("link", name="reload this page")).to_be_visible()
        page.unroute(app)
        status.get_by_role("link", name="reload this page").click()
        expect(page.get_by_role("heading", name="Contact", exact=True)).to_be_visible()
        expect(status).to_be_hidden()
    finally:
        page.close()


def test_started_app_surfaces_unexpected_render_failure(web, browser):
    page = browser.new_page()
    try:
        # app.js still starts, but a required page script is absent.
        page.route("**/js/pages/front.js", lambda route: route.abort())
        page.goto(web)
        expect(page.locator("main [role=alert]")).to_contain_text("The data couldn’t load")
        expect(page.get_by_role("button", name="Reload the page")).to_be_visible()
    finally:
        page.close()
