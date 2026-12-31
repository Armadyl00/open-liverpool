import pytest

pytest_plugins = ["test_site"]


@pytest.mark.parametrize("borough", ["", "sefton/"])
@pytest.mark.parametrize(
    "topic", ["", "resale&period=decade", "resale&period=before", "resale&period=whole", "claims", "stops", "bets", "price"]
)
def test_map_geography_at_street_zoom(visit, borough, topic):
    page = visit(f"#/{borough}" + (f"?show={topic}" if topic else ""))
    page.wait_for_selector(".map canvas")
    page.evaluate("""() => {
        const {map, layer} = maps[0], view = layer.view, colour = view.colour;
        const [a,b,c,d] = core.areas[0].box;
        window.zoomFeatures = new Set();
        view.colour = feature => {
            zoomFeatures.add(feature.c);
            return colour(feature);
        };
        map.setView(OL.toLatLng((a+c)/2, (b+d)/2), 14, {animate:false});
    }""")
    geography = "areas" if topic == "price" else "wards"
    check = """kind => zoomFeatures.size > 0 && [...zoomFeatures].every(code => core[kind].some(x => x.c === code))"""
    assert page.evaluate(check, geography)
    page.wait_for_function("OL.store[borough.path + 'streets']")
    page.evaluate("maps[0].map.setZoom(17, {animate:false}); void 0")
    page.wait_for_function("OL.store[core.areas[0].c]")
    page.evaluate("maps[0].layer.redraw()")
    assert page.evaluate(check, geography)
    for zoom in (13, 14):
        page.evaluate("z => { zoomFeatures.clear(); maps[0].map.setZoom(z, {animate:false}); }", zoom)
        assert page.evaluate(check, geography)
    if not topic:
        url = page.evaluate("""() => {
            const [,x,y] = core.places.find(([,x,y]) => core.wards.some(w => OL.contains(w,x,y)));
            maps[0].map.panTo(OL.toLatLng(x,y), {animate:false});
            return wardUrl(core.wards.find(w => OL.contains(w,x,y)));
        }""")
        page.locator(".front .map").click()
        page.wait_for_url(f"**{url}")
