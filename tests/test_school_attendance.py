"""Public DfE aggregate school attendance, independent source counts and exact URN matching."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from playwright.sync_api import expect
from school_attendance import generate, school_record
from snapshot import attendance_metrics, differences
from test_data import ROOT, data

pytest_plugins = ["test_site"]
SOURCE = json.loads((Path(__file__).parent / "school-attendance-source-2025-26.json").read_text(encoding="utf-8"))
OFSTED_AUDIT = json.loads(Path(__file__).with_name("ofsted-provider-url-audit.json").read_text())


def test_published_attendance_matches_source():
    for prefix, code in (("", "E08000012"), ("sefton/", "E08000014")):
        published = data(prefix + "attendance")
        assert published["authority"] == code
        for key in ("source", "sha256", "release", "period"):
            assert published[key] == SOURCE[key]
        expected = SOURCE["schools"][code]
        assert set(published["schools"]) == set(expected)
        for urn, row in published["schools"].items():
            name, phase, total, persistent, rate = expected[urn]
            assert row == {"name": name, "phase": phase, "enrolments": total, "persistent": persistent}
            assert abs(Decimal(rate) - Decimal(100 * persistent) / total) <= Decimal("0.00001")
        # Separate official geographic aggregate, not a mean of school percentages.
        for phase, (schools, total, persistent, rate) in SOURCE["geography"]["rows"][code].items():
            rows = [row for row in published["schools"].values() if phase == "Total" or row["phase"] == phase]
            assert (len(rows), sum(r["enrolments"] for r in rows), sum(r["persistent"] for r in rows)) == (
                schools,
                total,
                persistent,
            )
            assert abs(Decimal(rate) - Decimal(100 * persistent) / total) <= Decimal("0.00001")
    liverpool = data("attendance")["schools"]
    # An old published source row remains available but does not belong to the successor.
    assert liverpool["148226"]["name"] == "Alsop High School"
    assert "152871" not in liverpool
    assert "104503" not in liverpool  # Chatham Place Nursery, outside this cohort


def test_attendance_snapshot_binds_school_ids_and_counts():
    fixture = {"source": "official", "schools": {"100000": {"enrolments": 10, "persistent": 2}}}
    before = attendance_metrics(fixture)
    fixture["schools"]["100000"]["persistent"] = 0
    report = differences(before, attendance_metrics(fixture))
    assert report["attendance.schools"]["changed"] == ["100000"]
    assert differences(attendance_metrics(None), attendance_metrics(fixture))["attendance.schools"]["added"] == ["100000"]


def source_row(**overrides):
    return {
        "school_urn": "100000",
        "school_name": "Example School",
        "education_phase": "State-funded primary",
        "enrolments": "10",
        "enrolments_pa_10_exact": "2",
        "enrolments_pa_10_exact_percent": "20",
        **overrides,
    }


@pytest.mark.parametrize("token", ["x", "z"])
def test_unavailable_counts_are_not_zero_or_recovered(token):
    _, row = school_record(source_row(enrolments_pa_10_exact=token))
    assert row["persistent"] is None and row["enrolments"] == 10
    _, row = school_record(source_row(enrolments_pa_10_exact="0", enrolments_pa_10_exact_percent="0"))
    assert row["persistent"] == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"school_urn": "not-a-urn"},
        {"enrolments_pa_10_exact": "11"},
        {"enrolments_pa_10_exact": "-1"},
        {"enrolments_pa_10_exact_percent": "99"},
        {"education_phase": "Nursery"},
    ],
)
def test_invalid_source_row_fails(changes):
    with pytest.raises(ValueError):
        school_record(source_row(**changes))


def test_unpinned_source_rejected(tmp_path):
    source = tmp_path / "wrong.csv"
    source.write_text("unverified", encoding="utf-8")
    with pytest.raises(ValueError, match="pinned"):
        generate(source, tmp_path / "stage")
    assert not (tmp_path / "stage").exists()


def test_rebuild_from_original_school_absence_csv(tmp_path):
    path = ROOT / "raw/school-absence-2025-26.csv"
    if not path.exists():
        pytest.skip("download the pinned DfE school absence CSV first")
    output = tmp_path / "stage"
    generate(path, output)
    for prefix in ("", "sefton/"):
        assert (output / (prefix + "attendance.js")).read_bytes() == (
            ROOT / "site/data" / (prefix + "attendance.js")
        ).read_bytes()


@pytest.mark.parametrize(
    "prefix,urn,text",
    [
        ("", "104516", "DfE persistent absence: 16.2% (37 of 229 enrolments)"),
        ("sefton/", "104853", "DfE persistent absence: 36.7% (44 of 120 enrolments)"),
        ("", "152871", "DfE persistent absence: no figure for this school identifier."),
        ("", "104503", "DfE persistent absence: no figure for this school identifier."),
    ],
)
@pytest.mark.parametrize("route", ["area", "ward"])
def test_school_attendance_current_urn_on_local_page(visit, prefix, urn, text, route):
    core, facts = data(prefix + "core"), data(prefix + "facts")
    school = next(s for s in facts["schools"] + facts["otherSchools"] if s["urn"] == urn)
    if route == "ward":
        code = core["wards"][school["w"]]["c"]
    else:
        code = next(a["c"] for a in core["areas"] if a["w"] == school["w"])
    page = visit(f"#/{prefix}{route}/{code}?show=schools", width=390)
    expect(page.locator(f'.school-attendance[data-urn="{urn}"]')).to_have_text(text)
    expect(page.get_by_role("heading", name="Ofsted results", exact=True)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_attendance_optional_failure_keeps_ofsted(browser, server):
    page = browser.new_page()
    try:
        page.route("**/attendance.js", lambda route: route.abort())
        page.goto(server + "#/ward/E05015296?show=schools")
        expect(page.get_by_role("heading", name="Ofsted results", exact=True)).to_be_visible()
        expect(page.locator(".school-attendance").first).to_have_text("DfE persistent absence: figures couldn’t load.")
        expect(page.get_by_role("heading", name="Schools with free school meal figures", exact=True)).to_be_visible()
    finally:
        page.close()


@pytest.mark.parametrize("prefix,urn", [("", "104516"), ("sefton/", "104853")])
def test_attendance_opens_in_http_disk_and_bundle(visit, base, prefix, urn):
    core, facts = data(prefix + "core"), data(prefix + "facts")
    school = next(s for s in facts["schools"] + facts["otherSchools"] if s["urn"] == urn)
    ward = core["wards"][school["w"]]["c"]
    page = visit(f"#/{prefix}ward/{ward}?show=schools", base=base)
    expect(page.locator(f'.school-attendance[data-urn="{urn}"]')).to_contain_text("enrolments")


def test_old_borough_attendance_response_does_not_replace_new_borough(browser, server):
    page = browser.new_page()
    held = []
    try:
        page.route("**/data/attendance.js", lambda route: held.append(route))
        page.goto(server + "#/ward/E05015296?show=schools", wait_until="domcontentloaded")
        expect(page.locator(".school-attendance").first).to_have_text("DfE persistent absence: loading…")
        assert len(held) == 1
        page.evaluate("() => location.hash = '#/sefton/ward/E05016325?show=schools'")
        expect(page.locator(".school-attendance").first).not_to_have_text("DfE persistent absence: loading…")
        core, facts = data("sefton/core"), data("sefton/facts")
        ward_index = next(i for i, w in enumerate(core["wards"]) if w["c"] == "E05016325")
        schools = [s for s in facts["schools"] + facts["otherSchools"] if s["w"] == ward_index]
        expected = OFSTED_AUDIT["boroughs"]["Sefton"]
        links = page.locator(".ofsted a")
        expect(links).to_have_count(len(schools))
        assert set(links.evaluate_all("(links) => links.map((a) => a.href)")) == {expected[s["urn"]] for s in schools}
        before = page.locator(".school-attendance").all_text_contents()
        held[0].fulfill(path=ROOT / "site/data/attendance.js", content_type="application/javascript")
        # Wait until the old response is registered, not a fixed delay.
        page.wait_for_function("Object.hasOwn(OL.store, 'attendance')")
        assert page.locator(".school-attendance").all_text_contents() == before
    finally:
        page.close()


def test_current_register_urn_coverage_is_not_the_publication_cohort():
    for prefix, expected in (("", (169, 162, 156)), ("sefton/", (103, 98, 98))):
        facts = data(prefix + "facts")
        register = facts["schools"] + facts["otherSchools"]
        registered = {s["urn"] for s in register}
        published = set(data(prefix + "attendance")["schools"])
        assert len(register) == len(registered)
        assert (len(registered), len(published), len(registered & published)) == expected
    # The 6 Liverpool historic URNs are retained in the source but never substituted into today's register.
    facts = data("facts")
    registered = {s["urn"] for s in facts["schools"] + facts["otherSchools"]}
    assert set(data("attendance")["schools"]) - registered == {"104554", "104555", "104624", "134471", "141103", "148226"}


@pytest.mark.parametrize(
    "prefix,urn,text",
    [
        ("", "104516", "37 of 229 enrolments"),
        ("sefton/", "104853", "44 of 120 enrolments"),
    ],
)
def test_borough_ofsted_lists_exact_attendance_and_keeps_school_filters(visit, prefix, urn, text):
    page = visit(f"#/{prefix}?show=ofsted", width=390)
    expect(page.locator(f'.school-attendance[data-urn="{urn}"]')).to_contain_text(text)
    assert page.locator(".school-attendance").count() == len(
        data(prefix + "facts")["schools"] + data(prefix + "facts")["otherSchools"]
    )
    page.get_by_role("button", name="Primary", exact=True).click()
    expect(page.locator(".school-attendance").first).not_to_contain_text("loading")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_school_absence_asset_lazy_on_default_home(visit):
    page = visit("#/")
    assert not page.evaluate("performance.getEntriesByType('resource').some(r => r.name.endsWith('/attendance.js'))")


@pytest.mark.parametrize(
    "prefix,urn,overall,pa",
    [("", "104516", "4.9%", "16.2%"), ("sefton/", "104853", "10.8%", "36.7%")],
)
def test_overall_and_persistent_absence_are_distinct(visit, prefix, urn, overall, pa):
    page = visit(f"#/{prefix}?show=ofsted", width=390)
    entry = page.locator(".ofsted li").filter(has=page.locator(f'a[href$="/{urn}"]'))
    expect(entry).to_contain_text(f"Sessions missed, autumn and spring 2025/26: {overall}")
    expect(entry.locator(".school-attendance")).to_contain_text(f"DfE persistent absence: {pa}")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
