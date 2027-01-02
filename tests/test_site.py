"""Uses the site the way a person would. Runs over http, straight from disk, and as the single file."""

import csv
import functools
import http.server
import re
import threading
from pathlib import Path

import pytest
from periods import for_site
from playwright.sync_api import expect
from test_data import core, data, facts

GPS = facts["gps"]
ROOT = Path(__file__).resolve().parent.parent
BUNDLE = ROOT / "dist/Open-Liverpool.html"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


@pytest.fixture(scope="session")
def server():
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT / "site"))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}/index.html"
    s.shutdown()


@pytest.fixture(params=["http", "disk", "single file"])
def base(request, server):
    if request.param == "single file" and not BUNDLE.exists():
        pytest.skip("run pipeline/bundle.py first")
    return {"http": server, "disk": (ROOT / "site/index.html").as_uri(), "single file": BUNDLE.as_uri()}[request.param]


@pytest.fixture
def visit(browser, server):
    pages, errors = [], []

    def go(hash="#/", base=None, width=1280, **options):
        page = browser.new_context(viewport={"width": width, "height": 800}, accept_downloads=True, **options).new_page()
        page.on("pageerror", lambda e: errors.append(f"{e}\n{e.stack}"))
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))
        page.goto((base or server) + hash)
        page.wait_for_selector("h1", state="attached")
        pages.append(page)
        return page

    yield go
    for page in pages:
        page.context.close()
    assert not errors, "\n".join(errors)


def look_up(page, text):
    page.get_by_role("combobox", name="Street or postcode").fill(text)
    page.get_by_role("button", name="Search", exact=True).click()


def pick(page, topic):
    """Choose a topic from the list beside the city map."""
    page.locator(f"[data-key={topic}]").click()


def test_opens_every_way(visit, base):
    page = visit(base=base)
    look_up(page, "lark ln")
    expect(page.locator("h1")).to_have_text("Lark Lane")
    expect(page.locator(".parts")).to_contain_text("Livingston Drive")
    expect(page.get_by_role("tab")).to_have_count(4)
    page.wait_for_function("OL.store.streets && Object.keys(OL.store).some((k) => k.startsWith('E01'))")


@pytest.mark.parametrize(
    "text,title",
    [
        ("Bold Street", "Bold Street"),
        ("goodison rd", "Goodison Road"),
        ("Hildebrand Road", "Hildebrand Road"),
        ("PENNY LANE", "Penny Lane"),
        ("12 Penny Lane", "Penny Lane"),
        ("Flat 2, 14a Lark Lane", "Lark Lane"),
        ("Penny Lane, Liverpool", "Penny Lane"),
        ("12-14 Penny Lane, Liverpool L18", "Penny Lane"),
    ],
)
def test_street_search(visit, text, title):
    page = visit()
    look_up(page, text)
    if text in ("Bold Street", "Penny Lane, Liverpool", "12-14 Penny Lane, Liverpool L18"):
        expect(page.locator(".front")).to_be_visible()
        page.get_by_role("option").first.click()
    expect(page.locator("h1")).to_have_text(title)


@pytest.mark.parametrize("name,ward", [("Penny Lane", "E05015318"), ("Brownlow Hill", "E05015283")])
def test_council_qualified_same_name_street_and_ward_require_a_choice(visit, name, ward):
    page = visit(width=390, has_touch=True)
    field = page.get_by_role("combobox", name="Street or postcode")
    options = page.get_by_role("option").filter(has=page.locator("b", has_text=re.compile(f"^{name}$")))
    field.fill(name)
    expect(options).to_have_count(2)
    expect(options.filter(has_text="Ward in Liverpool")).to_be_visible()
    field.fill(f"{name}, Liverpool")
    expect(page.locator(".choice-hint")).to_contain_text("Choose the street or place")
    expect(options).to_have_count(2)
    expect(options.filter(has_text="Ward in Liverpool")).to_be_visible()
    expect(options.first).to_contain_text("area")
    field.press("Enter")
    expect(page.locator(".front")).to_be_visible()
    options.filter(has_text="Ward in Liverpool").tap()
    expect(page.locator("h1")).to_have_text(name)
    assert ward in page.url


@pytest.mark.parametrize("text", ["L4 0TH", "l40th", "L1 1JQ"])
def test_postcode_search_stays_out_of_the_link(visit, text):
    page = visit()
    look_up(page, text)
    expect(page.locator(".title")).to_contain_text("Includes L")
    code = text.replace(" ", "").upper()
    assert code not in page.url.upper().replace("%20", "").replace("+", "")


def test_tapping_a_postcode_does_not_open_the_example_behind_it(visit):
    page = visit(width=393, has_touch=True)
    postcode = "L4 0TH"
    page.get_by_role("combobox", name="Street or postcode").fill(postcode)
    suggestion = page.get_by_role("option", name=re.compile(f"^{postcode} "))
    expect(suggestion).to_be_visible()
    page.evaluate("document.fonts.ready.then(() => true)")
    example = page.get_by_role("button", name="Smithdown Road").bounding_box()
    assert example is not None
    x, y = example["x"] + example["width"] / 2, example["y"] + example["height"] / 2
    assert suggestion.evaluate("(row, [x, y]) => row.contains(document.elementFromPoint(x, y))", [x, y]), (
        "The tap must hit the postcode where it covers Smithdown Road"
    )
    page.touchscreen.tap(x, y)
    expect(page.locator(".title")).to_contain_text(f"Includes {postcode}")


@pytest.mark.parametrize("text,answer", [("CH41 1AA", "outside both council areas"), ("zzzz street", "in Liverpool or Sefton")])
def test_search_says_when_nothing_matches(visit, text, answer):
    page = visit()
    look_up(page, text)
    expect(page.locator(".none")).to_contain_text(answer)


def test_an_address_finds_its_postcode_and_a_number_alone_is_not_an_error(visit):
    page = visit()
    box = page.get_by_role("combobox", name="Street or postcode")
    box.fill("1 Some Road, Liverpool L4 0TH")
    expect(page.get_by_role("option")).to_have_count(1)
    expect(page.get_by_role("option")).to_contain_text("L4 0TH")
    for start in ("1", "12", "Flat 2", "12 "):
        box.fill(start)
        page.wait_for_timeout(100)
        expect(page.locator(".none")).to_be_hidden()
    box.fill("12 Pennny Lane")
    expect(page.get_by_role("option").first).to_contain_text("Penny Lane")


def test_a_district_name_lists_its_page_and_wards_first(visit):
    page = visit()
    box = page.get_by_role("combobox", name="Street or postcode")
    for name, wards in (("Everton", 3), ("Wavertree", 2), ("Penny Lane", 0)):
        box.fill(name)
        expect(page.get_by_role("option").first).to_contain_text(name)
        kinds = page.get_by_role("option").locator("span").all_inner_texts()
        first = [f"{wards} wards in Liverpool"] + ["Ward in Liverpool"] * wards if wards else []
        assert kinds[: len(first)] == first and "ward" not in kinds[len(first)].lower(), kinds


@pytest.mark.smoke
def test_search_by_keyboard(visit):
    page = visit()
    box = page.get_by_role("combobox", name="Street or postcode")
    box.press_sequentially("smithdown")
    expect(page.get_by_role("option").first).to_be_visible()
    box.press("ArrowDown")
    box.press("ArrowDown")
    second = page.get_by_role("option").nth(1)
    expect(second).to_have_attribute("aria-selected", "true")
    name = second.locator("b").inner_text()
    box.press("Enter")
    expect(page.locator("h1")).to_contain_text(name)
    assert page.evaluate("document.activeElement.tagName") == "H1"


TOPICS = [
    "older",
    "young",
    "alone",
    "shared",
    "claims",
    "electricity",
    "gas",
    "crimes",
    "crimeRate",
    "resale",
    "giga",
    "flood",
    "btl",
    "crime",
    "stops",
    "fires",
    "hurt",
    "market",
    "banks",
    "post",
    "pharmacy",
    "library",
    "rail",
    "take",
    "bets",
    "schools",
    "ofsted",
    "gps",
    "price",
    "old",
    "fuel",
    "decile",
    "sewage",
    "stations",
]
CITY_TOPICS = [t for t in TOPICS if t != "tax"]  # council tax is only on street and ward pages
CENSUS = ["owned", "private", "social", "nocar", "crowded"]


@pytest.mark.smoke
def test_figures_and_shared_link(visit):
    page = visit("#/area/E01006611")
    page.get_by_role("tab", name="Homes").click()
    page.get_by_role("button", name="Rented privately", exact=True).click()
    expect(page.locator(".detail h2")).to_contain_text("rented privately")
    expect(page.locator(".detail")).to_contain_text("2011")
    page.get_by_role("tab", name="People").click()
    page.get_by_role("button", name="Homes in fuel poverty").click()
    expect(page.locator(".detail h2")).to_contain_text("in fuel poverty")
    again = visit(page.url[page.url.index("#") :])
    expect(again.locator(".sheet tr.on")).to_contain_text("Homes in fuel poverty")
    again.get_by_role("button", name="Colour nearby areas").click()
    expect(again.locator(".shadekey")).to_be_visible()


@pytest.mark.parametrize("topic", CITY_TOPICS)
def test_every_topic_opens_from_the_front_page(visit, topic):
    page = visit()
    page.locator(f".index a:is([href$='?show={topic}'], [href*='?show={topic}&'])").click()
    expect(page.locator(f"[data-key={topic}]")).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".headline")).to_contain_text(re.compile(r"\d"))
    assert page.locator(".lists li").count() >= 10 or topic in ("sewage", "bets", "gps", "stations", "ofsted", "banks")
    assert f"show={topic}" in page.url


@pytest.mark.parametrize("page_hash", ["#/area/E01006611", "#/area/E01006512", "#/ward/E05015280", "#/"])
def test_no_page_shows_a_broken_value(visit, page_hash):
    page = visit(page_hash)
    for key in TOPICS + CENSUS:
        page.evaluate("h => { location.hash = h }", f"{page_hash}?show={key}")
        page.wait_for_timeout(40)
        assert not re.search(r"undefined|NaN|null|\[object", page.inner_text("body")), key


@pytest.mark.smoke
def test_phone_picker_and_detail_under_the_row(visit):
    page = visit("#/?show=price", width=390)
    page.get_by_role("button", name="Crime", exact=True).click()
    expect(page.locator(".headline")).to_contain_text("crimes in Liverpool in a year")
    page.get_by_role("button", name="Crimes closed with no suspect").click()
    expect(page.locator(".headline")).to_contain_text("without identifying a suspect")
    page = visit("#/area/E01006611", width=390)
    page.get_by_role("tab", name="Local").click()
    page.locator("tr[data-key=take] button").click()
    assert page.evaluate(
        "document.querySelector('tr[data-key=take]').nextElementSibling.querySelector('.detail h2').textContent"
    ).endswith("takeaways")
    assert page.locator(".sheet .open").count() == 1


def test_low_hygiene_ratings(visit):
    page = visit("#/?show=take")
    rows = page.locator(".ratings tbody tr")
    expect(rows).to_have_count(15)
    page.locator(".ratings").get_by_role("button", name=re.compile("^Show all")).click()
    ratings = [int(x) for x in page.locator(".ratings tbody td:nth-child(2)").all_inner_texts()]
    assert len(ratings) > 100 and ratings == sorted(ratings) and ratings[0] == 0
    page.get_by_role("button", name="Takeaway", exact=True).click()
    assert set(page.locator(".ratings tbody td:nth-child(3)").all_inner_texts()) == {"Takeaway"}
    assert rows.first.locator("a").first.get_attribute("href").startswith("https://ratings.food.gov.uk/business/")


def test_front_page_has_one_figure_beside_each_topic(visit):
    page = visit()
    for topic in CITY_TOPICS:
        assert re.search(r"\d", page.locator(f".index a:is([href$='?show={topic}'], [href*='?show={topic}&']) b").inner_text()), (
            topic
        )
    claimant = page.locator(".index a[href$='?show=claims']")
    expect(claimant.locator("span")).to_have_text("Benefit claimants")
    expect(claimant.locator("b")).to_have_text(f"{facts['city']['claims']:.1f}%")
    shares = [b for b in page.locator(".index b").all_inner_texts() if "%" in b]
    assert len(shares) == 12
    other_shares = [b for b in page.locator(".index a:not([href$='?show=claims']) b").all_inner_texts() if "%" in b]
    assert len(other_shares) == 11 and all(re.search(r"% \w", b) for b in other_shares), (
        "a percentage other than the claimant rate has to say what it is a share of"
    )
    expect(page.locator(".index a[href$='show=stops']")).to_contain_text(f"{facts['city']['stopCount']:,} a year")


@pytest.mark.smoke
def test_front_page_search_and_map(visit):
    page = visit()
    page.get_by_role("button", name="Penny Lane").click()
    expect(page.locator("h1")).to_have_text("Penny Lane")
    page.go_back()
    expect(page.locator("h1")).to_have_text("Look up a street in Liverpool or Sefton")
    page.locator(".front .map").click(position={"x": 330, "y": 300})
    page.wait_for_url(re.compile("#/ward/E05"))


def test_topic_names_have_no_figures_in_the_picker(visit):
    page = visit("#/?show=price", width=390)
    names = page.locator("[data-key]").all_text_contents()
    assert len(names) == len(CITY_TOPICS) and not any(re.search(r": |%|£", n) for n in names)


def test_every_map_key_says_what_it_counts(visit):
    page = visit("#/?show=price")
    for topic in CITY_TOPICS:
        pick(page, topic)
        assert len(page.locator(".mapkey .keytitle").inner_text()) > 8, topic


def test_street_opens_on_who_lives_there(visit):
    page = visit("#/area/E01006553", width=390)
    i = next(i for i, a in enumerate(core["areas"]) if a["c"] == "E01006553")
    here, city = facts["areas"][i], facts["city"]
    expect(page.locator(".area-summary")).to_contain_text(f"{here['aged'][1]}% of people in this area are aged 15 to 24")
    expect(page.get_by_role("tab", name="People")).to_have_attribute("aria-selected", "true")
    alone = page.get_by_role("row", name="Living alone")
    expect(alone).to_contain_text(f"{here['living'][0]}%")
    expect(alone).to_contain_text(f"{city['living'][0]}%")
    expect(page.locator(".detail")).to_be_hidden()
    page = visit("#/area/E01006611?show=take")  # a link to one figure still opens that figure
    expect(page.get_by_role("tab", name="Local")).to_have_attribute("aria-selected", "true")
    expect(page.locator(".sheet tr.on")).to_contain_text("Takeaways")


def test_tabs_work_with_the_keyboard(visit):
    page = visit("#/area/E01006611")
    page.get_by_role("tab", name="People").focus()
    page.keyboard.press("ArrowRight")
    expect(page.get_by_role("tab", name="Homes")).to_be_focused()
    expect(page.locator(".sheet tr.on")).to_contain_text("Typical home price")
    page.keyboard.press("End")
    expect(page.get_by_role("tab", name="People")).to_be_focused()
    page.keyboard.press("ArrowRight")
    expect(page.get_by_role("tab", name="Homes")).to_be_focused()
    assert page.locator("[role=tab][tabindex='0']").count() == 1


def test_sections_follow_the_agreed_order(visit):
    area = visit("#/area/E01006611")
    assert area.locator("[role=tab]").all_inner_texts() == ["Homes", "Local", "Crime", "People"]
    front = visit()
    assert front.locator(".index h3").all_inner_texts() == ["Homes", "Local", "Crime", "People"]
    sections = front.locator(".index section")
    assert sections.nth(0).locator("a span").first.inner_text() == "Typical home price"
    assert sections.nth(1).locator("a span").all_inner_texts()[:2] == ["Ofsted results", "Free school meals"]
    assert sections.nth(3).locator("a span").first.inner_text() == "Most deprived areas"
    ward = visit("#/ward/E05015279")
    expect(ward.locator("#show")).to_have_value("price")
    expect(ward.locator("#show option").first).to_have_text("Typical home price")


def test_crime_leads_with_how_many_and_what_kind(visit):
    page = visit("#/area/E01006553?show=crimes")
    i = next(i for i, a in enumerate(core["areas"]) if a["c"] == "E01006553")
    here = facts["areas"][i]
    expect(page.locator(".figure b")).to_have_text(str(here["crimes"]))
    counts = [int(x.replace(",", "")) for x in page.locator(".mix .here").all_inner_texts()]
    assert sum(counts) == here["crimes"]
    expect(page.locator(".charted")).to_contain_text(f"{here['antisocial']} reports of anti-social behaviour")


def test_religion_and_ethnic_group_are_breakdowns(visit):
    words = "relig|christian|muslim|ethnic"
    assert not re.search(words, visit().inner_text("main").lower())
    page = visit("#/area/E01006553")
    assert not re.search(words, page.locator(".title").inner_text().lower())
    expect(page.get_by_role("heading", name="Religion")).to_be_visible()
    expect(page.get_by_role("heading", name="Ethnic group")).to_be_visible()
    assert not page.evaluate("Object.values(MEASURES).some((m) => /relig|christ|muslim|ethnic/i.test(m.name + m.unit))")


@pytest.mark.parametrize("width", [1280, 360])
def test_all_ethnic_groups_open_as_a_table(visit, width):
    here = next(x for a, x in zip(core["areas"], facts["areas"]) if a["c"] == "E01006553")
    page = visit("#/area/E01006553", width=width)
    table = page.locator(".ethnic table")
    expect(table).to_be_hidden()
    page.locator("summary").get_by_text("Ethnicity", exact=True).click()
    expect(table.locator("tbody tr")).to_have_count(19)
    people = [int(x.replace(",", "")) for x in table.locator("tbody td:nth-child(2)").all_inner_texts()]
    assert people == here["ethnicity"]
    chinese = 100 * here["ethnicity"][6] / sum(here["ethnicity"])
    expect(table.get_by_role("row", name="Chinese")).to_contain_text(f"{chinese:.2f}".rstrip("0").rstrip(".") + "%")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_a_small_ethnic_share_stays_visible_in_the_headline(visit):
    ward = next(w for w in data("sefton/core")["wards"] if w["n"] == "Aintree & Maghull South")
    page = visit(f"#/sefton/ward/{ward['c']}?show=alone", width=360)
    row = page.locator(".mix").get_by_role("row", name="Asian", exact=False)
    expect(row.locator(".here")).to_have_text("0.59%")
    expect(page.locator(".mix").get_by_role("row", name="Other households without dependent children")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_all_crime_categories_show_their_counts(visit):
    area, x = next((a, x) for a, x in zip(core["areas"], facts["areas"]) if a["n"] == "Brampton Drive")
    page = visit(f"#/area/{area['c']}?show=crimes", width=360)
    rows = page.locator(".mix tbody tr")
    counts = dict(x["kinds"])
    expected = {name: counts.get(i, 0) for i, (name, _) in enumerate(facts["city"]["crimeTypes"])}
    expect(rows).to_have_count(13)
    assert {
        row.locator("th").inner_text(): int(row.locator(".here").inner_text().replace(",", "")) for row in rows.all()
    } == expected
    assert sum(expected.values()) == x["crimes"]


def test_every_house_drawing_exists(visit):
    page = visit("#/area/E01006611?show=old")
    missing = (
        """[...document.querySelectorAll("use")].map((u) => u.getAttribute("href")).filter((id) => !document.querySelector(id))"""
    )
    assert page.locator(".built use").count() == 5
    assert page.evaluate(missing) == []


@pytest.mark.parametrize("topic", ["price", "resale", "btl", "crime"])
def test_no_place_is_left_grey_for_having_few_cases(visit, topic):
    page = visit(f"#/?show={topic}")
    expect(page.locator(".mapkey li")).to_have_count(3)  # the three colours and no grey


def test_a_ward_with_few_resold_homes_shows_the_figure_and_the_count(visit):
    i, x = min(enumerate(facts["wards"]), key=lambda w: w[1]["twice"]["decade"]["all"][1])
    change, homes, *_ = x["twice"]["decade"]["all"]
    assert homes < 10
    ward = core["wards"][i]
    page = visit(f"#/ward/{ward['c']}?show=resale&period=decade", width=390)
    expect(page.locator(".sentence")).to_contain_text(f"The {homes} homes sold in {for_site()['resales']['decade']['from']}")
    expect(page.locator(".sentence")).to_contain_text(f"{abs(change)}%")
    # One unusual sale can move it a lot, so it isn't ranked.
    page = visit("#/?show=resale&period=decade")
    expect(page.locator(".lists")).not_to_contain_text(ward["n"])


def test_choosing_the_years_to_compare(visit):
    resales, twice = for_site()["resales"], facts["city"]["twice"]
    page = visit("#/", width=390)
    page.get_by_role("link", name="Price change when resold", exact=False).click()
    headline, periods = page.locator(".headline"), page.locator(".periods")
    expect(headline).to_contain_text(f"{twice['decade']['all'][0]}% more")
    expect(headline).to_contain_text(f"Inflation was {resales['decade']['inflation']}%")
    before = page.locator(".mapkey").inner_text()
    periods.get_by_role("button", name=resales["before"]["label"]).click()
    expect(headline).to_contain_text(f"{abs(twice['before']['all'][0])}% less")
    expect(headline).to_contain_text(f"Inflation was {resales['before']['inflation']}%")
    assert page.locator(".mapkey").inner_text() != before
    assert "period=before" in page.url
    expect(page.locator(".lists")).to_contain_text("Biggest fall")
    page.reload()
    expect(headline).to_contain_text(f"{abs(twice['before']['all'][0])}% less")
    expect(periods.locator("[aria-pressed=true]")).to_have_text(resales["before"]["label"])
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    # Both the borough switch and the detail links keep the selected period.
    assert "period=before" in page.locator(".boroughs a").last.get_attribute("href")
    page.locator(".lists a").first.click()
    expect(page.locator(".sentence")).to_contain_text(f"again in {resales['before']['to']}")
    page.reload()
    expect(page.locator(".sentence")).to_contain_text(f"again in {resales['before']['to']}")
    rows = page.locator(".resales > table tbody tr")
    expect(rows).to_have_count(3)
    for row, span in zip(rows.all(), resales.values()):
        expect(row).to_contain_text(f"+{span['inflation']}%")
    expect(visit("#/?show=price").locator(".periods")).to_be_hidden()


def test_an_area_with_few_sales_shows_its_share_and_the_count(visit):
    i, x = min(enumerate(facts["areas"]), key=lambda a: a[1]["sales"])
    page = visit(f"#/area/{core['areas'][i]['c']}?show=btl", width=390)
    expect(page.locator(".detail h2")).to_contain_text(f"{x['btlSales']} of {x['sales']} homes sold")
    expect(page.locator(".sheet tr[data-key=btl]")).to_contain_text(f"{x['btl']}%")


def test_stop_and_search_leads_with_how_many(visit):
    page = visit("#/?show=stops")
    expect(page.locator(".headline")).to_contain_text(f"{facts['city']['stopCount']:,} stop and searches")
    most = max(range(len(core["wards"])), key=lambda i: facts["wards"][i]["stopCount"])
    first = page.locator(".lists li").first
    expect(first).to_contain_text(core["wards"][most]["n"])
    expect(first).to_contain_text(f"{facts['wards'][most]['stopCount']:,}")


def test_top_lists_are_open_and_lead_to_every_place(visit):
    page = visit("#/?show=stops")
    for topic, rows in (("stops", 64), ("price", 302), ("decile", 302), ("schools", len(facts["schools"]))):
        pick(page, topic)
        expect(page.locator(".lists")).to_be_visible()
        page.locator(".top > .btn").click()
        expect(page.locator(".top tbody tr")).to_have_count(rows)
        page.get_by_role("button", name="Show fewer").click()
        expect(page.locator(".top tbody tr")).to_have_count(0)


def test_every_place_has_a_plain_summary(visit):
    said = visit().evaluate("[...core.areas, ...core.wards].map(summary)")
    assert len(set(said)) > 300
    assert all(s.endswith(".") and not re.search("undefined|null|NaN", s) for s in said)


def test_oldest_hygiene_ratings(visit):
    page = visit("#/?show=take", width=390)
    page.get_by_role("button", name="Oldest rating").click()
    page.get_by_role("button", name="Pub or bar", exact=True).click()
    years = [int(x[-4:]) for x in page.locator(".ratings tbody td:nth-child(5)").all_inner_texts()]
    assert len(years) == 15 and years == sorted(years) and years[-1] < 2022


def test_storm_overflows_stay_on_the_city_map(visit):
    page = visit("#/?show=sewage")
    assert page.locator(".home .map path.leaflet-interactive").count() == 17
    expect(page.locator(".facts tbody tr")).to_have_count(19)
    pick(page, "old")
    assert page.locator(".home .map path.leaflet-interactive").count() == 0
    assert "overflow" not in visit("#/area/E01006611").inner_text("main").lower()
    assert "overflow" not in visit("#/ward/E05015280").inner_text("main").lower()


def test_schools_on_the_map(visit):
    page = visit("#/?show=schools")
    assert page.locator(".home .map path.leaflet-interactive").count() == 142
    pick(page, "old")
    assert page.locator(".home .map path.leaflet-interactive").count() == 0


def test_gp_surgeries(visit):
    page = visit("#/?show=gps")
    assert page.locator(".home .map path.leaflet-interactive").count() == len({(s["x"], s["y"]) for s in GPS})
    expect(page.locator(".mapkey")).to_contain_text("No reliable figure")
    page.get_by_role("button", name=f"Show all {len(GPS)}").click()
    assert page.locator(".facts .grid tbody tr").count() == len(GPS)
    page.locator(".home .map path.leaflet-interactive").first.click(force=True)
    expect(page.locator(".detail h2")).to_have_text("GP surgeries")


@pytest.mark.parametrize("measure", ["private", "decile"])
def test_share_picture(visit, base, measure):
    page = visit(f"#/area/E01006611?show={measure}", base=base)
    page.get_by_role("button", name="Make a picture").click()
    image = page.locator("dialog img")
    expect(image).to_be_visible(timeout=15000)
    page.wait_for_function("document.querySelector('dialog img').naturalWidth === 1080")
    with page.expect_download() as d:
        page.get_by_role("button", name="Save picture").click()
    assert d.value.suggested_filename.endswith(".png") and Path(d.value.path()).stat().st_size > 50_000
    page.get_by_role("button", name="Close").click()
    expect(page.locator("dialog")).to_have_count(0)


def test_compare_keeps_the_measure(visit):
    page = visit("#/area/E01006512?show=private")
    page.get_by_role("link", name="Compare with another street").click()
    page.get_by_role("combobox", name="Second street").fill("Lark Lane")
    page.get_by_role("option").first.click()
    expect(page.locator(".diff")).to_be_visible()
    assert "show=private" in page.url
    expect(page.locator(".charts .terrace")).to_have_count(2)
    expect(page.locator(".charts")).to_contain_text("rented privately in 2021")
    page.locator("#show").select_option("decile")
    expect(page.locator(".charts")).to_contain_text("deprived")
    page.locator(".pair .parts a").first.click()
    expect(page.locator(".diff")).to_be_visible()
    assert "show=decile" in page.url


@pytest.mark.smoke
def test_ward_from_the_map(visit):
    page = visit("#/?show=resale")
    page.locator(".home .map").click(position={"x": 400, "y": 300})
    page.wait_for_url(re.compile("#/ward/E05"))
    page.locator("#show").select_option("tax")
    page.locator(".rank a").first.click()
    page.wait_for_url(re.compile("#/area/E01"))


def test_old_council_tax_link_opens_sold_prices(visit):
    page = visit("#/?show=tax")
    expect(page.locator("[data-key=price]")).to_have_attribute("aria-pressed", "true")
    assert page.locator("[data-key=tax]").count() == 0
    expect(visit("#/area/E01006611?show=tax").locator(".sheet tr.on")).to_contain_text("council tax bill")


def test_search_suggests_close_spellings_but_never_picks_one(visit):
    page = visit("#/")
    box = page.get_by_role("combobox", name="Street or postcode")
    box.fill("Smithdwon Road")
    expect(page.get_by_role("option").first).to_contain_text("Smithdown Road")
    page.get_by_role("button", name="Search", exact=True).click()
    page.wait_for_timeout(400)
    expect(page.get_by_role("option").first).to_be_visible()
    assert "/area/" not in page.url
    box.press("ArrowDown")
    box.press("Enter")
    expect(page.locator("h1")).to_have_text("Smithdown Road")
    box.fill("Xyzzyplugh Road")
    expect(page.locator(".find .none")).to_contain_text("in Liverpool or Sefton")


def test_compare_starts_with_neighbours(visit):
    page = visit("#/compare")
    expect(page.locator(".start li")).to_have_count(5)
    page.locator(".start a").first.click()
    expect(page.locator(".diff")).to_be_visible()


def test_ward_always_lists_its_areas(visit):
    page = visit("#/ward/E05015280?show=resale")
    areas = page.locator(".names", has=page.get_by_role("heading", name=re.compile("^Small areas in ")))
    link = areas.locator("a").first
    expect(link).to_have_attribute("href", re.compile("^#/area/E01"))
    link.click()
    page.wait_for_url(re.compile("#/area/E01"))


@pytest.mark.parametrize("topic", ["fuel", "decile", "old", "tax", "fires", "crimes"])
def test_ward_lists_split_areas(visit, topic):
    """Vauxhall shares most of its areas with other wards. It used to miss many of them."""
    i = next(i for i, w in enumerate(core["wards"]) if w["n"] == "Vauxhall")
    page = visit(f"#/ward/{core['wards'][i]['c']}?show={topic}")
    areas = facts["wards"][i]["areas"]
    expect(page.locator(".rank li")).to_have_count(len(areas))
    expect(page.locator(".rank small", has_text="partly in this ward")).to_have_count(sum(partly for _, partly in areas))
    if topic == "old":
        share = f"{facts['wards'][i]['old']:.1f}"
        expect(page.locator(".sentence")).to_contain_text(f"An estimated {share}% of homes with a recorded age")
        expect(page.locator(".sentence")).not_to_contain_text("allocated by household share")
        estimate = page.locator(".estimate-details")
        expect(estimate.locator(".cap")).not_to_be_visible()
        estimate.locator("summary").click()
        expect(estimate).to_contain_text("allocated by household share")
        expect(estimate).to_contain_text("known age and")
        expect(estimate.get_by_role("link", name="Sources and definitions")).to_be_visible()
        row = page.locator(".figures").get_by_role("row", name="Homes built before 1900")
        expect(row.locator("td").first).to_have_text(f"{share}%")
    if topic == "fires":
        fires = [facts["areas"][a]["fires"] for a, _ in areas]
        expect(page.locator(".sentence")).to_contain_text(f"{min(fires)} to {max(fires)} in each area")
        expect(page.locator(".figures").get_by_role("row", name="Outdoor fires")).to_contain_text(f"{min(fires)} to {max(fires)}")


def test_suppressed_ward_age_estimate_keeps_source_details(visit):
    page = visit("#/ward/E05015290?show=old", width=320)
    expect(page.locator("h1")).to_have_text("Clubmoor East")
    expect(page.locator(".sentence")).to_have_text("The pre-1900 share is suppressed.")
    row = page.locator(".figures").get_by_role("row", name="Homes built before 1900")
    expect(row.locator("td").first).to_have_text("Suppressed")
    detail = page.locator(".estimate-details")
    summary = detail.locator("summary")
    expect(detail.locator(".cap")).not_to_be_visible()
    summary.press("Enter")
    expect(summary).to_be_focused()
    expect(detail).to_have_attribute("open", "")
    expect(detail.locator(".cap")).to_contain_text("about 2,637 known age and suppressed unknown age")
    expect(detail.locator(".cap")).to_contain_text("Suppressed counts are excluded")
    expect(detail.get_by_role("link", name="Sources and definitions")).to_have_attribute("href", "#/sources")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    summary.press("Space")
    expect(detail.locator(".cap")).not_to_be_visible()


def test_ward_with_one_small_area_has_no_range(visit):
    [i] = [i for i, x in enumerate(facts["wards"]) if len(x["areas"]) == 1]
    page = visit(f"#/ward/{core['wards'][i]['c']}?show=fires")
    fires = facts["areas"][facts["wards"][i]["areas"][0][0]]["fires"]
    expect(page.locator(".sentence")).to_contain_text(f"March 2026: {fires}. Liverpool had")
    row = page.locator(".figures").get_by_role("row", name="Outdoor fires")
    expect(row).to_contain_text("In 1 small area")
    expect(row.locator("td").first).to_have_text(str(fires))


def test_every_ward_range_can_be_read(visit):
    said = visit().evaluate("core.wards.flatMap((w) => AREA_ONLY.flatMap((k) => [rangeOf(w, k), rangeSentence(w, k)]))")
    assert len(said) == 64 * 6 * 2 and not any(re.search(r"undefined|null|NaN|Infinity|Too few", s) for s in said)


def test_downloads(visit):
    page = visit("#/sources")
    expect(page.get_by_text("The Post Office distance column in both CSVs is for non-commercial use only.")).to_be_visible()
    for button, rows in (("302 Liverpool areas", 302), ("64 Liverpool wards", 64)):
        with page.expect_download() as got:
            page.get_by_role("button", name=button).click()
        table = list(csv.DictReader(got.value.path().read_text(encoding="utf-8").splitlines()))
        assert all(r["median_metres_to_post_office_straight_line_non_commercial_use_only"].isdigit() for r in table)
        assert len(table) == rows and not any("undefined" in r.values() or None in r for r in table)
        if rows == 302:
            areas = {r["area_code"]: r for r in table}
            assert areas["E01006512"]["council_tax_band_h_homes"] == "Suppressed"
            assert areas["E01006512"]["council_tax_band_g_homes"] == "0"
            assert areas["E01006514"]["built_unknown_age_homes"] == "70"
            assert float(areas["E01006514"]["built_before_1900_pct"]) == pytest.approx(70000 / 1180)
            assert areas["E01006512"]["census_private_rented_2011"] == "401"
            assert areas["E01006512"]["census_tenure_households_2011"] == "799"
            assert areas["E01034403"]["census_owned_2011"] == ""
    assert not any(k.endswith("_2011") for k in table[0])
    estimated = {
        "fuel_poverty_estimated_ward_pct_2024",
        "fuel_poverty_estimated_split_household_share_pct_2024",
        "estimated_built_before_1900_pct_2026",
        "estimated_built_known_age_homes_2026",
        "estimated_built_unknown_age_homes_2026",
        "estimated_built_age_suppression_2026",
        "estimated_built_before_1900_suppression_2026",
        "estimated_built_unknown_age_suppression_2026",
    }
    assert {k for k in table[0] if re.search("fuel|depriv|built|tax|fire", k)} == estimated
    for row, ward in zip(table, facts["wards"], strict=True):
        expected = ward["fuelEstimate"]
        assert int(row["fuel_poverty_estimated_ward_pct_2024"]) == int(100 * expected["poor"] / expected["households"] + 0.5)
        assert int(row["fuel_poverty_estimated_split_household_share_pct_2024"]) == int(
            100 * expected["splitHouseholds"] / expected["households"] + 0.5
        )
    assert [int(r["residents_2021"]) for r in table] == [w["v"][0] for w in core["wards"]]
    columns = ["crimes_two_years_earlier", "crimes_one_year_earlier", f"crimes_{for_site()['crimesColumns']}"]
    assert [[int(r[k]) for k in columns] for r in table] == [x["crimeYears"] for x in facts["wards"]]
    assert [int(r[columns[-1]]) for r in table] == [x["crimes"] for x in facts["wards"]]


def test_school_links_lead_to_that_school(visit):
    page = visit("#/?show=schools")
    links = page.evaluate("facts.schools.map((s) => [s.n, schoolUrl(s)])")
    moved = [i for i, s in enumerate(facts["schools"]) if s["i"] is not None and core["areas"][s["i"]]["w"] != s["w"]]
    assert moved
    for i in moved[:4]:
        name, url = links[i]
        expect(visit(url).locator("main")).to_contain_text(name)


def test_compare_tells_two_parts_of_a_street_apart(visit):
    page = visit("#/compare/E01006553/E01006556?a=Smithdown+Road&b=Smithdown+Road")
    names = page.locator(".charts h3").all_inner_texts()
    assert len(set(names)) == 2 and all(n.startswith("Smithdown Road, ") for n in names)
    assert page.locator(".diff tr:visible").count() == 5
    page.get_by_role("button", name=re.compile("^Show all")).click()
    assert page.locator(".diff tr:visible").count() > 10


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    ("streets", "street_count"),
    [("", 0), ("&a=Park+Street", 1), ("&b=Park+Street", 1), ("&a=Park+Street&b=Park+Street", 2)],
)
def test_compare_same_named_areas_in_different_boroughs(visit, reverse, streets, street_count):
    codes = ["E01006630", "E01006967"]
    names = ["Park Street area, Liverpool", "Park Street area, Sefton"]
    if reverse:
        codes.reverse()
        names.reverse()
    route = f"#/compare/{codes[0]}/{codes[1]}?show=price{streets}"
    page = visit(route, width=375)
    expect(page.locator(".pair h2 a")).to_have_text(names)
    expect(page.locator(".charts h3")).to_have_text(names)
    expect(page.locator(".maps h3")).to_have_text(names)
    expect(page).to_have_title(f"{names[0]} and {names[1]} | Open Liverpool")
    for k, label in enumerate(names):
        expect(page.locator(f'.map[data-side="{k}"]')).to_have_accessible_name(f"Map of {label}")
    row = page.locator(".diff tr", has_text="Typical home price")
    expect(row.locator("td").last).to_contain_text("higher in Park Street area, Liverpool")
    assert f"/compare/{codes[0]}/{codes[1]}?" in page.url
    assert page.locator(".street-price").count() == street_count


def test_compare_keeps_prices(visit):
    page = visit("#/area/E01006512?show=price")
    page.get_by_role("link", name="Compare with another street").click()
    page.get_by_role("combobox", name="Second street").fill("Lark Lane")
    page.get_by_role("option").first.click()
    expect(page.locator(".charts .bar")).to_have_count(2)
    assert "show=price" in page.url
    expect(page.locator("#show")).to_have_value("price")


def test_other_parts_of_a_street_keep_the_figure(visit):
    page = visit("#/")
    look_up(page, "Smithdown Road")
    page.get_by_role("button", name="Homes without a car").click()
    page.locator(".parts summary").click()
    page.locator(".parts a").first.click()
    expect(page.locator(".sheet tr.on")).to_contain_text("Homes without a car")
    expect(page.locator("h1")).to_have_text("Smithdown Road")


def test_a_small_price_change_still_draws_a_bar(visit):
    ward = next(i for i, w in enumerate(facts["wards"]) if abs(w["twice"]["decade"]["all"][0]) < 10)
    code = next(a["c"] for a in core["areas"] if a["w"] == ward)
    page = visit(f"#/area/{code}?show=resale&period=decade")
    assert page.locator("tr[data-key=resale] .meter i").bounding_box()["width"] > 1


def test_limits_open_by_topic(visit):
    page = visit("#/sources", width=390)
    titles = page.locator(".limits summary").all_text_contents()
    assert len(titles) == len(set(titles))
    expect(page.locator(".limits summary", has_text="General health")).to_be_visible()
    expect(page.locator(".limits summary", has_text="Life expectancy")).to_be_visible()
    expect(page.locator(".limits summary", has_text="Road injuries")).to_be_visible()
    page.locator(".limits summary", has_text="Crimes").click()
    expect(page.locator(".limits")).to_contain_text("Police move each crime")


def test_download(visit):
    page = visit("#/sources")
    with page.expect_download() as d:
        page.get_by_role("button", name="Download all 302 Liverpool areas").click()
    lines = Path(d.value.path()).read_text().splitlines()
    assert len(lines) == 303 and lines[1].startswith("E01")


@pytest.mark.parametrize("hash", ["#/area/E01999999", "#/ward/nope", "#/place/nope", "#/constructor", "#/nonsense"])
def test_broken_links(visit, hash):
    expect(visit(hash).locator("h1")).to_have_text("We can’t find that page")


def test_link_text_cannot_add_markup(visit):
    page = visit("#/area/E01006512?street=%3Cimg%20src%3Dx%20onerror%3Dalert(1)%3E")
    assert page.locator("#main img").count() == 0


@pytest.mark.parametrize("width", [320, 390, 800, 1280])
@pytest.mark.parametrize(
    "hash",
    [
        "#/",
        "#/?show=btl",
        "#/?show=take",
        "#/?show=banks",
        "#/?show=schools",
        "#/?show=gps",
        "#/?show=sewage",
        "#/?show=stations",
        "#/area/E01006512",
        "#/area/E01006611?show=price",
        "#/compare/E01006512/E01006514",
        "#/ward/E05015280",
        "#/place/west-derby",
        "#/sources",
    ],
)
def test_nothing_runs_off_the_side(visit, width, hash):
    page = visit(hash, width=width)
    assert page.evaluate("document.documentElement.scrollWidth") <= width


def test_only_talks_to_its_own_server(visit, server):
    page = visit()
    asked = []
    page.on("request", lambda r: asked.append(r.url))
    look_up(page, "Lark Lane")
    page.wait_for_timeout(500)
    assert asked and all(u.startswith(server.rsplit("/", 1)[0]) or u.startswith("data:") for u in asked)


def test_ward_shows_every_figure_beside_the_city(visit):
    page = visit("#/ward/E05015279")
    i = next(i for i, w in enumerate(core["wards"]) if w["c"] == "E05015279")
    inside = [core["areas"][a] for a, _ in facts["wards"][i]["areas"]]
    fuel = [f"{v:.1f}%" if v < 10 else f"{int(v + 0.5)}%" for v in sorted(a["v"][6] for a in inside)]
    table = page.locator(".figures")
    rows = 0
    for tab in ("People", "Homes", "Crime", "Local"):
        page.get_by_role("tab", name=tab).click()
        rows += table.locator(":scope > table > tbody > tr").count()
        if tab == "People":
            expect(table.get_by_role("row", name="Homes in fuel poverty")).to_contain_text(f"{fuel[0]} to {fuel[-1]}")
        if tab == "Crime":
            expect(table.get_by_role("row", name="Stop and searches")).to_contain_text(str(facts["wards"][i]["stopCount"]))
    charted = page.evaluate("CHARTED.length")
    assert rows + charted == page.locator("#show option").count() + 1  # and crimes per 1,000 residents


def test_ward_key_is_under_the_map_on_a_phone(visit):
    page = visit("#/ward/E05015279", width=390)
    assert page.locator(".legend").bounding_box()["y"] > page.locator(".ward .map").bounding_box()["y"]


def test_compare_rounds_like_the_street_page(visit):
    page = visit("#/area/E01006611?show=nocar")
    here = page.locator(".sheet tr[data-key=nocar] .here").inner_text()
    page = visit("#/compare/E01006611/E01006522")
    page.get_by_role("button", name=re.compile("^Show all")).click()
    expect(page.locator(".diff").get_by_role("row", name="Homes without a car")).to_contain_text(here)


@pytest.mark.parametrize(
    "route",
    [
        "#/",
        "#/?show=price&only=price-0",
        "#/?show=shared",
        "#/?show=crimes",
        "#/area/E01006512?show=price",
        "#/area/E01006553?show=alone",
        "#/area/E01006553?show=crimes",
        "#/area/E01006553?show=take",
        "#/ward/E05015279",
        "#/ward/E05015279?show=crimes",
        "#/food",
    ],
)
def test_text_can_be_twice_as_big_on_a_phone(visit, route):
    page = visit(route, width=390)
    before = page.locator("h1").evaluate("e => parseFloat(getComputedStyle(e).fontSize)")
    page.evaluate("document.documentElement.style.fontSize = '200%'")
    assert page.locator("h1").evaluate("e => parseFloat(getComputedStyle(e).fontSize)") == pytest.approx(2 * before, rel=0.01)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize(
    "hash",
    [
        "#/",
        "#/?show=take",
        "#/?show=price&only=price-0,old-2",
        "#/?show=crime",
        "#/area/E01006512",
        "#/ward/E05015280",
        "#/place/everton",
        "#/compare/E01006512/E01006514",
        "#/food",
    ],
)
def test_headings_and_tables_make_sense_read_aloud(visit, hash):
    page = visit(hash)
    page.wait_for_timeout(300)
    page.evaluate("document.querySelectorAll('details').forEach((d) => (d.open = true))")
    levels = page.evaluate("[...document.querySelectorAll('h1, h2, h3')].filter((h) => h.offsetParent).map((h) => +h.tagName[1])")
    assert levels.count(1) == 1 and all(b - a <= 1 for a, b in zip(levels, levels[1:])), levels
    assert page.evaluate("[...document.querySelectorAll('th')].filter((h) => !h.textContent.trim()).length") == 0
    unnamed = "[...document.querySelectorAll('select, input')].filter((x) => !x.labels.length && !x.ariaLabel).length"
    assert page.evaluate(unnamed) == 0


def test_everyday_name_opens_its_wards_side_by_side(visit):
    page = visit()
    look_up(page, "Everton")
    expect(page.locator("h1")).to_have_text("Everton")
    expect(page.locator(".figures thead th")).to_have_text(["Name", "Everton East", "Everton North", "Everton West", "Liverpool"])
    page.locator(".figures thead a").first.click()
    expect(page.locator("h1")).to_have_text("Everton East")
    page.locator(".side").get_by_role("link", name="Everton").click()
    expect(page.locator("h1")).to_have_text("Everton")


def test_compare_only_offers_streets(visit):
    page = visit("#/compare")
    page.get_by_role("combobox", name="First street").fill("Everton")
    expect(page.get_by_role("option").first).to_be_visible()
    assert not any(re.search(r"\bwards?$", o, re.I) for o in page.get_by_role("option").all_inner_texts())


@pytest.mark.parametrize("name, parts", [("Baltic Triangle", 3), ("Georgian Quarter", 3), ("Ropewalks", 1)])
def test_quarters_that_match_no_ward(visit, name, parts):
    page = visit()
    look_up(page, name)
    expect(page.locator("h1")).to_have_text(name)
    expect(page.locator(".like")).to_contain_text("No council ward matches")
    expect(page.locator(".figures thead th")).to_have_count(parts + 2)
    page.locator(".figures thead a").first.click()
    page.wait_for_url(re.compile("#/area/E01"))


def test_ward_gives_its_price_once_above_the_tabs(visit):
    page = visit("#/ward/E05015279")
    expect(page.locator(".side .lead")).to_contain_text("in this ward")
    expect(page.locator(".side .lead")).not_to_contain_text("£")
    price = page.locator(".like p").filter(has_text=re.compile(r"median sold price was £[\d,]+ from [\d,]+ sales"))
    expect(price).to_have_count(1)
    expect(price).to_contain_text("mix of property types sold")
    expect(visit("#/area/E01006512").locator(".area-summary")).to_contain_text("£")


def test_skip_to_content_preserves_the_page_when_sharing_a_link(visit, base):
    page = visit("#/area/E01034404?show=crimes", base)
    expect(page.locator(".charted")).to_contain_text("Crimes recorded in this area")
    url = page.url
    page.keyboard.press("Tab")
    expect(page.locator(".skip")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("main")).to_be_focused()
    assert page.url == url


@pytest.mark.parametrize(
    "route, name", [("#/place/liverpool-city-centre", "Crimes recorded"), ("#/ward/E05015280?show=crimes", "Crimes closed")]
)
def test_dates_sit_under_the_names_in_tables(visit, route, name):
    small = visit(route).locator(".grid tbody th", has_text=name).locator("small").first
    expect(small).to_have_css("display", "block")


@pytest.mark.parametrize("width", [320, 390])
@pytest.mark.parametrize("size", ["100%", "200%"])
def test_topic_names_wrap_between_words(visit, width, size):
    page = visit("#/", width=width)
    page.evaluate("size => document.documentElement.style.fontSize = size", size)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_partial_postcode_requires_a_choice(visit):
    page = visit(width=375)
    box = page.get_by_role("combobox")
    box.fill("L1")
    options = page.get_by_role("option")
    expect(options.first).to_be_visible()
    box.press("Enter")
    expect(options.first).to_be_visible()
    assert all(text.startswith("L1 ") for text in options.all_inner_texts())
    box.fill("L1 1")
    expect(options.first).to_contain_text("L1 1")
    assert all(text.startswith("L1 1") for text in options.all_inner_texts())
    box.press("ArrowDown")
    box.press("Enter")
    expect(page.locator(".title")).to_contain_text("Includes L1 ")


def test_postcode_scope_survives_refresh_and_comparison(visit):
    page = visit()
    look_up(page, "L4 0TH")
    expect(page.locator(".title")).to_contain_text("L4 0TH")
    page.get_by_role("link", name="Compare with another street").click()
    second = page.get_by_role("combobox", name="Second street")
    second.fill("L18 1DG")
    page.get_by_role("option").first.click()
    expect(page.locator(".charts")).to_contain_text("L4 0TH")
    expect(page.locator(".charts")).to_contain_text("L18 1DG")
    assert "L4" not in page.url and "L18" not in page.url
    page.locator(".pair h2 a").first.click()
    expect(page.locator(".around")).to_contain_text("streets")
    page.reload()
    expect(page.locator(".around")).to_contain_text("streets")
    expect(page.locator(".onstreet")).to_be_hidden()


@pytest.mark.parametrize("width,text_size", [(1280, "100%"), (390, "100%"), (390, "200%")])
def test_flat_street_price_and_address_count(visit, width, text_size):
    page = visit(width=width)
    look_up(page, "Seel Street")
    box = page.locator(".onstreet")
    expect(box.locator(".value").first).to_have_text("£58,000 median flat price")
    expect(box).to_contain_text("26 residential sales matched.")
    expect(box).to_contain_text("The price uses 9 standard sales.")
    expect(box).to_contain_text("All 9 sales are at 2 addresses.")
    page.evaluate("size => document.documentElement.style.fontSize = size", text_size)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_numbered_street_and_duplicate_comparison(visit):
    page = visit()
    look_up(page, "10 Smithdown Road, Liverpool")
    expect(page.locator(".title")).to_contain_text("matched the street only")
    expect(page.locator(".area-summary")).to_contain_text("area median")
    expect(page.locator(".onstreet")).to_contain_text("street median")
    page.get_by_role("link", name="Compare with another street").click()
    page.get_by_role("combobox", name="Second street").fill("Smithdown Road")
    page.get_by_role("option").first.click()
    expect(page.locator(".result")).to_contain_text("same place twice")
    expect(page.locator(".pair .map")).to_have_count(1)
    expect(page.locator(".charts")).to_have_count(0)
    page.locator(".parts a").first.click()
    expect(page.locator(".charts")).to_be_visible()


def test_repossessions_in_sales_headline(visit):
    page = visit("#/?show=btl")
    expect(page.locator("h1")).to_contain_text("repossessions")


def test_a_postcode_keeps_its_ward_through_a_refresh(visit):
    page = visit()
    look_up(page, "L3 1BJ")
    title, searches = page.locator(".title"), page.locator(".sheet tr[data-key=stops] .here")
    expect(title).to_contain_text("Waterfront South ward")
    page.get_by_role("tab", name="Crime").click()
    before = searches.inner_text()
    link = page.url
    page.mouse.wheel(0, 300)  # remembering the place on the page must not forget the ward
    page.wait_for_function("history.state?.y > 0")
    page.reload()
    expect(title).to_contain_text("Waterfront South ward")
    expect(title).not_to_contain_text("L3 1BJ")
    expect(searches).to_have_text(before)
    assert page.url == link and "Waterfront" not in link and "E05" not in link
    assert "L3" not in page.evaluate("JSON.stringify(history.state)")
    # Compare keeps it too, before and after another refresh.
    page.get_by_role("link", name="Compare with another street").click()
    side = page.locator(".pair section").first
    expect(side).to_contain_text("Waterfront South ward")
    page.reload()
    expect(side).to_contain_text("Waterfront South ward")
    page.get_by_role("combobox", name="Second street").fill("Lark Lane")
    page.get_by_role("option").first.click()
    expect(page.locator(".charts")).to_be_visible()
    expect(side).to_contain_text("Waterfront South ward")
    side.locator("h2 a").click()
    expect(title).to_contain_text("Waterfront South ward")
    # Someone else who opens the link only gets the area, so its main ward.
    expect(visit(link[link.index("#") :]).locator(".title")).to_contain_text("City Centre North ward")


def test_compare_shows_figures_before_maps_on_a_phone(visit):
    link = "#/compare/E01006553/E01006512?a=Smithdown+Road"
    top = lambda page, at: page.locator(at).first.bounding_box()["y"]
    phone, wide = visit(link, width=390), visit(link)
    for page in (phone, wide):
        expect(page.locator(".compare .map")).to_have_count(2)
    assert top(phone, ".charts") < 800 and top(phone, ".diff") < top(phone, ".compare .map")
    assert top(wide, ".compare .map") < top(wide, ".charts")
    expect(phone.locator(".maps h3")).to_have_count(2)
    phone.set_viewport_size({"width": 1280, "height": 800})
    expect(phone.locator(".maps")).to_have_count(0)
    expect(phone.locator(".compare .map")).to_have_count(2)


PHONE = dict(
    width=390, has_touch=True, user_agent="Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/130.0 Mobile Safari/537.36"
)


def test_street_areas_say_what_deprivation_is_compared_with(visit):
    page = visit("#/area/E01034404?show=price", width=390)
    along = page.locator("details:has(.along)")
    along.locator("summary").click()
    note = along.get_by_text("Compared with the rest of England.")
    along.locator("select").select_option("price")
    expect(note).to_be_hidden()
    along.locator("select").select_option("decile")
    expect(note).to_be_visible()
    expect(along.locator("strong")).to_have_text(["Very low", "Average", "Average"])


def test_key_ends_match_the_colours(visit):
    page = visit("#/?show=price")
    expect(page.locator(".mapkey + .map")).to_be_visible()
    expect(page.locator(".mapkey .ends-of span")).to_have_text(["Cheaper", "Dearer"])
    assert page.evaluate("bandOf('price', cityGet('price') / 10)") == 0
    pick(page, "decile")
    expect(page.locator(".mapkey .ends-of")).to_have_count(0)
    expect(page.locator(".mapkey li").first).to_have_text("Average or lower")
    assert page.evaluate("[1, 2, 3, 4, 5, 10].map(d => bandOf('decile', d))") == [2, 2, 1, 1, 0, 0]
    levels = ["Very high", "High", "Average", "Low", "Very low"]
    assert page.evaluate("[...Array(10).keys()].map(i => deprivationLevel(i + 1))") == [x for x in levels for _ in range(2)]


@pytest.mark.parametrize(
    "route,borough,kind,figure,width",
    [
        ("#/?show=price", "Liverpool", "area", r"£|No sales", 390),
        ("#/sefton/?show=resale", "Sefton", "ward", r"%|No", 320),
        ("#/?show=crimeRate", "Liverpool", "area", r"[0-9,]+|Unavailable", 390),
        ("#/sefton/?show=crimeRate", "Sefton", "area", r"[0-9,]+|Unavailable", 320),
    ],
)
def test_tapping_the_map_on_a_phone_shows_the_figure_before_the_page(visit, route, borough, kind, figure, width):
    page = visit(route, **(PHONE | {"width": width}))
    card = page.locator(".mapcard")
    map_region = page.locator(".home .map")
    # Find an inland point near the middle. Sefton's map also covers part of the coast.
    point = page.evaluate(
        """kind => {
            const { map } = maps[0];
            const places = kind === 'area' ? core.areas : core.wards;
            const size = map.getSize();
            for (const y of [0.50, 0.40, 0.60, 0.30, 0.70]) {
              for (const x of [0.50, 0.60, 0.40, 0.70, 0.30]) {
                const point = {x: Math.round(size.x * x), y: Math.round(size.y * y)};
                const [localX, localY] = OL.toLocal(map.containerPointToLatLng([point.x, point.y]));
                if (places.some(place => OL.contains(place, localX, localY))) return point;
              }
            }
        }""",
        kind,
    )
    assert point
    assert page.evaluate("document.documentElement.scrollWidth") == width
    map_region.tap(position=point)
    expect(page).to_have_url(re.compile(re.escape(route) + "$"))
    expect(card).to_be_in_viewport()
    expect(card.locator("b")).to_have_text(re.compile(figure))
    expect(card).to_contain_text(f"{borough}:")
    if route.endswith("crimeRate"):
        expect(card).to_contain_text("recorded crimes")
        expect(card).to_contain_text("per 1,000 residents")
        expect(card).to_contain_text("residents in mid-2025")
        expect(card.get_by_role("link", name="Open area")).to_have_attribute("href", re.compile("show=crimeRate"))
    card.get_by_role("button", name="Close").tap()
    expect(card).to_have_count(0)
    map_region.tap(position=point)
    name = card.locator("h2").inner_text()
    card.get_by_role("link", name=f"Open {kind}").tap()
    expect(page.locator("h1")).to_contain_text(name.removesuffix(" area"))


@pytest.mark.parametrize(
    "topic, link",
    [("schools", "Open school"), ("gps", "Open area"), ("banks", "Open area"), ("ofsted", "Open school"), ("sewage", None)],
)
def test_tapping_a_dot_on_a_phone_opens_a_card(visit, topic, link):
    page = visit(f"#/?show={topic}", **PHONE)
    page.locator(".home .map path.leaflet-interactive").last.tap()
    expect(page.locator(".mapcard p")).not_to_be_empty()
    expect(page.locator(".mapcard a")).to_have_count(1 if link else 0)
    if link:
        page.locator(".mapcard").get_by_role("link", name=link).tap()
        expect(page.locator(".home")).to_have_count(0)


@pytest.mark.parametrize(
    "path,old,current",
    [
        ("area/E01006512?show=private", "50.2% · 799 households", "544 households"),
        ("sefton/area/E01007002?show=nocar", "16.4% · 585 households", "907 households"),
        ("sefton/area/E01007002?show=owned", "87.9% · 585 households", "906 households"),
        ("area/E01034404?show=owned", "20.4% · 1,463 households", "429 households"),
        ("area/E01034403?show=owned", "2011 area was split", "2021"),
    ],
)
def test_history_detail(visit, path, old, current):
    page = visit("#/" + path, width=360)
    detail = page.locator(".detail")
    expect(detail).to_contain_text(old)
    expect(detail.locator("figcaption").first).to_contain_text(current)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_voa_coverage(visit):
    page = visit("#/area/E01006512?show=tax")
    expect(page.locator(".detail .grid tbody tr")).to_have_count(8)
    expect(page.locator(".detail .grid tbody tr").last).to_contain_text("Suppressed")
    expect(page.locator(".detail")).to_contain_text("790 in published bands")
    page = visit("#/area/E01006514?show=old")
    expect(page.locator(".detail")).to_contain_text("59.3% (700)")
    expect(page.locator(".detail")).to_contain_text("1,180. Unknown age: 70")
    page = visit("#/area/E01006537?show=old")
    expect(page.locator(".detail .built li").first).to_contain_text("Suppressed")
    expect(page.locator(".detail .built li")).to_have_count(5)
    page = visit("#/ward/E05015290?show=old")
    expect(page.locator(".sentence")).to_contain_text("pre-1900 share is suppressed")
    page = visit("#/compare/E01006514/E01006537?show=old")
    expect(page.locator(".charts")).to_contain_text("Suppressed")
    expect(page.locator(".charts")).to_contain_text("59.3%")
    expect(page.locator(".diff")).to_contain_text("No comparison")


@pytest.mark.parametrize("prefix, unavailable, pending", [("", "5,778", "2,502"), ("sefton/", "1,860", "802")])
def test_police_statuses(visit, prefix, unavailable, pending):
    page = visit(f"#/{prefix}?show=crime", width=375)
    chart = page.locator(".facts .chart")
    expect(chart).to_contain_text("cannot show conviction rates")
    expect(chart).to_contain_text("Court result pending or unavailable")
    chart.get_by_role("button", name="Show all 12", exact=True).click()
    expect(chart.get_by_role("row", name="Court result unavailable")).to_contain_text(unavailable)
    expect(chart.get_by_role("row", name="Awaiting court outcome")).to_contain_text(pending)


def test_ward_crime_geographies(visit):
    page = visit("#/ward/E05015280?show=crimes")
    expect(page.locator(".sentence")).to_contain_text("crimes mapped to this ward")
    expect(page.locator(".sentence")).to_contain_text("Police assigned 61,941 crimes to Liverpool")


@pytest.mark.parametrize(
    "url, prices, counts, area_price, flats",
    [
        (
            "#/compare/E01006594/E01006594?a=Lynnbank+Road&b=Troutbeck+Road&show=price",
            ("£615,000", "£169,500"),
            ("8 standard sales", "6 standard sales"),
            "£488,000",
            False,
        ),
        (
            "#/compare/E01006524/E01006524?a=Lyndhurst+Road&b=Mosslea+Park&show=price",
            ("£450,000", "£160,242"),
            ("5 standard sales", "8 standard sales"),
            "£230,000",
            True,
        ),
        (
            "#/sefton/compare/E01007040/E01007040?a=Chapel+Lane&b=Dapple+Heath+Avenue&show=price",
            ("£364,995", "£135,998"),
            ("10 standard sales", "6 standard sales"),
            "£250,000",
            False,
        ),
    ],
)
@pytest.mark.parametrize("width", [390, 1280])
def test_compare_street_sales_differ_from_area(visit, url, prices, counts, area_price, flats, width):
    page = visit(url, width=width)
    cards = page.locator(".street-price")
    for k in range(2):
        expect(cards.nth(k)).to_contain_text(prices[k])
        expect(cards.nth(k)).to_contain_text(counts[k])
        expect(page.locator(".charts .bar").nth(k)).to_contain_text(area_price)
        if flats:
            expect(cards.nth(k)).to_contain_text("flat median")
    expect(page.locator(".result .lead")).to_contain_text("Surrounding-area figures are the same")
    expect(page.locator(".charts")).to_contain_text("Surrounding area median")
    price_diff = page.locator(".diff tr", has_text="Typical home price")
    expect(price_diff).to_contain_text("Surrounding areas")
    expect(price_diff.locator("td").last).to_have_text("About the same")
    assert all(area_price in text for text in price_diff.locator(".bar").all_inner_texts())
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.reload()
    expect(cards.nth(1)).to_contain_text(prices[1])


def test_compare_street_sample_keeps_duplicate_names_and_sections_apart(visit):
    page = visit("#/compare/E01006657/E01006712?a=Albany+Road&b=Albany+Road&show=price")
    expect(page.locator(".street-price").first).to_contain_text("£125,000")
    expect(page.locator(".street-price").last).to_contain_text("£227,000")
    page = visit("#/compare/E01006748/E01006746?a=Adelaide+Road&b=Adelaide+Road&show=price")
    expect(page.locator(".street-price").first).to_contain_text("£141,000")
    expect(page.locator(".street-price").last).to_contain_text("£141,000")
    expect(page.locator(".street-price").last).to_contain_text("6 standard sales")
    expect(page.locator(".street-price").last).to_contain_text("Whole street")


def test_compare_explicit_street_named_like_area(visit):
    page = visit("#/sefton/compare/E01006939/E01006929?a=Alexandra+Road&b=Lyndhurst+Road&show=price")
    expect(page.locator(".street-price").first).to_contain_text("£267,000")
    expect(page.locator(".street-price").last).to_contain_text("£265,000")
    assert "a=Alexandra+Road" in page.url and "b=Lyndhurst+Road" in page.url
    page.reload()
    expect(page.locator(".street-price").last).to_contain_text("£265,000")
    page = visit("#/sefton/compare/E01006939/E01006929?show=price")
    expect(page.locator(".charts .bar")).to_have_count(2)
    expect(page.locator(".street-price")).to_have_count(0)
    assert "area0=" not in page.url and "area1=" not in page.url


def test_compare_street_sales_no_sales_single_additional(visit):
    page = visit("#/compare/E01006689/E01006580?a=Abbotts+Close&b=Abbey+View&show=price")
    expect(page.locator(".street-price").first).to_contain_text("No sales independently matched")
    expect(page.locator(".street-price").last).to_contain_text("£420,000")
    expect(page.locator(".street-price").last).to_contain_text("1 standard sale")
    page = visit("#/compare/E01034401/E01006520?a=Alexandra+Road&b=Alexandra+Drive&show=price")
    expect(page.locator(".street-price").first).to_contain_text("£142,500")
    expect(page.locator(".street-price").first).to_contain_text("2 additional sales")
    expect(page.locator(".street-price").last).to_contain_text("25 standard sales")
    expect(page.locator(".street-price").last).to_contain_text("27 residential sales matched")


def test_compare_postcode_never_gets_a_street_sample(visit):
    page = visit("#/")
    look_up(page, "L4 0TH")
    page.get_by_role("link", name="Compare with another street").click()
    page.get_by_role("combobox", name="Second street").fill("Lark Lane")
    page.get_by_role("option").first.click()
    page.locator("#show").select_option("price")
    expect(page.locator(".street-price")).to_have_count(1)
    assert "L4" not in page.url
    page.reload()
    expect(page.locator(".street-price")).to_have_count(1)


def test_compare_street_sample_failed_or_late_load(visit):
    page = visit("#/")
    page.evaluate("""() => {
      const original = OL.load;
      OL.load = function(key, ...args) {
        return key === "onstreet"
          ? new Promise((resolve, reject) => { (window.rejectStreet ||= []).push(reject); })
          : original.call(this, key, ...args);
      };
    }""")
    page.evaluate("go(HOME + 'compare/E01006594/E01006594?a=Lynnbank+Road&b=Troutbeck+Road&show=price')")
    expect(page.locator(".street-price").first).to_contain_text("Loading")
    page.locator("#show").select_option("nocar")
    page.evaluate("rejectStreet.splice(0).forEach(reject => reject(new Error('test failure')))")
    expect(page.locator(".street-price")).to_have_count(0)
    page.locator("#show").select_option("price")
    page.evaluate("rejectStreet.splice(0).forEach(reject => reject(new Error('test failure')))")
    expect(page.locator(".street-price").first).to_contain_text("Street sales unavailable")
    expect(page.locator(".charts .bar").first).to_contain_text("£488,000")


def test_compare_cross_borough_street_prices(visit):
    page = visit("#/compare/E01006594/E01007040?a=Lynnbank+Road&b=Chapel+Lane&show=price")
    expect(page.locator(".street-price").first).to_contain_text("£615,000")
    expect(page.locator(".street-price").last).to_contain_text("£364,995")
    expect(page.locator(".charts")).to_contain_text("October 2023 to September 2026")
    page.locator("#show").select_option("nocar")
    expect(page.locator(".street-price")).to_have_count(0)
    page.locator("#show").select_option("price")
    expect(page.locator(".street-price").last).to_contain_text("£364,995")


@pytest.mark.parametrize("prefix", ["", "sefton/"])
def test_repeat_sales_table_uses_real_transaction_median_or_clear_fallback(visit, prefix):
    snapshot = data(prefix + "facts")
    page = visit(f"#/{prefix}?show=resale", width=390)
    table = page.locator(".resales > table")
    expect(table).to_be_visible()
    values = [snapshot["city"]["twice"][span]["all"] for span in for_site()["resales"]]
    if len(values[0]) == 4:
        expect(table).to_contain_text("Median real change")
        for i, entry in enumerate(values):
            value = entry[3]
            expect(table.locator("tbody tr").nth(i).locator("td").nth(2)).to_have_text(
                f"{'−' if value < 0 else '+'}{abs(value)}%"
            )
        expect(page.locator(".resales > .cap")).to_contain_text("each transaction’s own CPI month")
        # Simulate the previous three-slot assets: their old approximation must be explicit.
        page.evaluate("""() => {
            const twice = Object.fromEntries(Object.entries(facts.city.twice).map(([period, kinds]) =>
                [period, Object.fromEntries(Object.entries(kinds).map(([kind, values]) => [kind, values.slice(0, 3)]))]));
            document.querySelector('.resales').outerHTML = resaleTables({twice});
        }""")
        expect(table).to_contain_text("After inflation")
        expect(page.locator(".resales > .cap")).to_contain_text("not a transaction-month median")
    else:
        expect(table).to_contain_text("After inflation")
        expect(page.locator(".resales > .cap")).to_contain_text("not a transaction-month median")


@pytest.mark.parametrize("width", [390, 1366])
def test_broad_lane_selection_and_header(visit, width):
    page = visit(width=width)
    page.get_by_role("combobox").first.fill("Broad Lane")
    page.get_by_role("option").filter(has_text="Norris Green").click()
    expect(page.locator(".onstreet")).to_contain_text("£260,000")
    page.locator(".parts summary").click()
    page.get_by_text("Lorenzo Drive area", exact=True).first.click()
    expect(page.locator(".onstreet")).to_contain_text("£260,000")
    page.reload()
    expect(page.locator(".onstreet")).to_contain_text("11 residential sales")
    page.locator("#top nav a").first.click()
    expect(page.get_by_role("combobox").first).to_have_value("Broad Lane")
    page.locator(".pair h2 a").first.click()
    expect(page.locator(".onstreet")).to_contain_text("£260,000")


def test_front_neighbourhood_finder(visit):
    page = visit(width=390)
    page.get_by_text("Find neighbourhoods", exact=True).click()
    expect(page.locator(".limits-finder")).to_be_visible()


@pytest.mark.parametrize("width", [390, 1280])
def test_compare_distinct_manor_way_sections_in_same_area(visit, width):
    page = visit("#/compare/-/-?show=price", width=width)
    for slot, parts in enumerate(["3 parts", "2 parts"]):
        page.get_by_role("combobox").nth(slot).fill("Manor Way")
        page.get_by_role("option").filter(has_text=parts).first.click()
    expect(page.locator(".pair h2 a")).to_have_count(2)
    page.reload()
    prices = page.locator(".street-price")
    expect(prices.nth(0)).to_contain_text("£285,750")
    expect(prices.nth(1)).to_contain_text("No sales independently matched")
    page.get_by_role("combobox").nth(1).fill("Manor Way ")
    page.get_by_role("option").filter(has_text="3 parts").first.click()
    expect(page.locator(".pair h2 a")).to_have_count(1)
