"""Source-cohort reconciliation and user-visible GP appointment history."""

import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from gp_appointments import attach_codes
from playwright.sync_api import expect
from test_site import server, visit  # noqa: F401, F811

ROOT = Path(__file__).resolve().parent.parent


def data(name):
    text = (ROOT / "site/data" / f"{name}.js").read_text(encoding="utf-8")
    return json.loads(text[text.index(",") + 1 : text.rindex(")")])


@pytest.mark.parametrize(
    "prefix,number,expected",
    [
        ("", 85, (320818, 166462, 511, 67131, 51356, 95889, 63695, 79427)),
        ("sefton/", 38, (159692, 70942, 142, 34748, 26810, 37986, 21716, 28901)),
    ],
)
def test_gp_snapshot(prefix, number, expected):
    facts = data(prefix + "facts")
    records = data(prefix + "gpappointments")
    assert records["month"] == "2026-10"
    ids = {p["ods"] for p in facts["gps"]}
    assert len(ids) == len(facts["gps"]) == number
    assert ids == set(records["practices"])
    sums = [0] * 8
    for practice in records["practices"].values():
        a, u, n = [practice[k] for k in ("all", "urgent", "nonurgent")]
        assert all(len(x) == 8 and all(type(v) is int and v >= 0 for v in x) for x in (a, u, n))
        assert all(x + y <= z for x, y, z in zip(u, n, a))
        for i, value in enumerate((sum(a), a[0], a[7], sum(u), u[0], sum(n), sum(n[:3]), sum(n[:4]))):
            sums[i] += value
    assert tuple(sums) == expected


def test_identity_requires_unique_original_tuple():
    practice = {"n": "Example Practice", "p": "L1 2AB", "patients": 100, "gps": 1.2, "each": 83}
    key = ("L1 2AB", 100, 1.2, 83)
    with pytest.raises(ValueError, match="not uniquely verified"):
        attach_codes([practice], {key: ["N00001", "N00002"]})
    with pytest.raises(ValueError, match="not uniquely verified"):
        attach_codes([practice], {})
    attach_codes([practice], {key: ["N00001"]})
    assert practice["ods"] == "N00001"


@pytest.mark.parametrize(
    "prefix,code,name,total,width",
    [
        ("", "N82053", "Aintree Park Group Practice", "7,631", 1280),
        ("sefton/", "N84012", "Ainsdale Medical Centre", "5,891", 390),
    ],
)
def test_gp_appointment_browser(browser, server, prefix, code, name, total, width):  # noqa: F811
    requests, errors = [], []
    origin = server.rsplit("/", 1)[0] + "/"
    context = browser.new_context(viewport={"width": width, "height": 800})
    try:
        # Install both the observer and an external-request block before navigation.
        # Even a regression cannot send a real request to NHS England during this test.
        context.on("request", lambda request: requests.append(request.url))
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin) else route.abort())
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: message.type == "error" and errors.append(message.text))
        page.goto(f"{server}#/{prefix}?show=gps")
        box = page.locator(".gp-appointments")
        expect(box).to_have_count(1)
        assert not any("gpappointments.js" in url for url in requests)
        page.get_by_role("button", name=f"Show all {len(data(prefix + 'facts')['gps'])}").click()
        assert not any("gpappointments.js" in url for url in requests)
        box.locator("summary").click()
        row = box.locator("tbody tr").filter(has_text=name)
        expect(row).to_have_count(1)
        expect(row).to_contain_text(code)
        expect(row).to_contain_text(total)
        expect(row).to_contain_text("38.1%" if not prefix else "43.0%")
        expect(row).to_contain_text("86.6%" if not prefix else "85.5%")
        expect(row).to_contain_text("49.5%" if not prefix else "70.5%")
        appointment_requests = [urlsplit(url).path for url in requests if "gpappointments.js" in url]
        assert appointment_requests == [f"/data/{prefix}gpappointments.js"]
        assert all(url.startswith(origin) for url in requests)
        assert not errors, "\n".join(errors)
        if width == 390:
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            region = box.get_by_role("region", name="Recorded appointment statistics")
            expect(region).to_have_attribute("tabindex", "0")
        empty = box.locator("tbody tr").filter(has_text="N82671" if not prefix else "N84002")
        expect(empty.locator("td").nth(2 if not prefix else 3)).to_have_text("—")
    finally:
        context.close()


@pytest.mark.parametrize("prefix,code", [("", "N82053"), ("sefton/", "N84012")])
@pytest.mark.parametrize("width", [320, 390, 1280])
def test_gp_appointment_area(visit, prefix, code, width):  # noqa: F811
    f = data(prefix + "facts")
    i = next(g["i"] for g in f["gps"] if g["ods"] == code)
    area = data(prefix + "core")["areas"][i]["c"]
    page = visit(f"#/{prefix}area/{area}?show=gps", width=width)
    box = page.locator(".gp-appointments")
    expect(box).to_have_count(1)
    box.locator("summary").click()
    table = box.locator(".gp-local-table")
    row = table.locator("tbody tr").filter(has_text=code)
    expect(row).to_have_count(1)
    record = data(prefix + "gpappointments")["practices"][code]

    def share(part, all_count):
        return f"{100 * part / all_count:.1f}% ({part:,} / {all_count:,})" if all_count else "—"

    readings = [
        f"{sum(record['all']):,}",
        share(record["all"][0], sum(record["all"])),
        share(record["urgent"][0], sum(record["urgent"])),
        share(sum(record["nonurgent"][:3]), sum(record["nonurgent"])),
        share(sum(record["nonurgent"][:4]), sum(record["nonurgent"])),
    ]
    # All detailed cohorts and official practice codes remain present in the same accessible table.
    expect(row.locator(".gp-reading")).to_have_text(readings)
    labels = row.locator(".gp-mobile-label")
    expect(labels).to_have_text(
        [
            "Recorded appointments",
            "Booked same day",
            "Urgent: same day",
            "Non-urgent: within 7 days",
            "Non-urgent: within 14 days",
        ]
    )
    expect(labels.first).to_have_attribute("aria-hidden", "true")
    if width < 760:
        expect(labels.first).to_be_visible()
        region = box.get_by_role("region", name="Recorded appointment statistics")
        assert region.evaluate("el => el.scrollWidth <= el.clientWidth")
    else:
        expect(labels.first).to_be_hidden()
    expect(box).to_contain_text("not live availability")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("prefix,code", [("", "N82053"), ("sefton/", "N84012")])
def test_gp_appointments_offline(visit, prefix, code):  # noqa: F811
    bundle = ROOT / "dist/Open-Liverpool.html"
    if not bundle.exists():
        pytest.skip("run pipeline/bundle.py first")
    page = visit(f"#/{prefix}?show=gps", base=bundle.as_uri(), width=390)
    page.get_by_role("button", name=f"Show all {len(data(prefix + 'facts')['gps'])}").click()
    box = page.locator(".gp-appointments")
    box.locator("summary").click()
    expect(box.locator("tbody")).to_contain_text(code)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
