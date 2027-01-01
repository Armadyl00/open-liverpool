"""SpreadsheetML tab names identify parts via workbook relationships, independent of tab order."""

import zipfile
from types import SimpleNamespace
from xml.sax.saxutils import escape, quoteattr

import build
import facts
import fetch
import periods
import pytest

REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
SHEET = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def workbook(path, tabs, formats=()):
    names, rels = [], []
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{SHEET}"/>')
        if formats:
            custom = "".join(f'<numFmt numFmtId="{164 + i}" formatCode={quoteattr(fmt)}/>' for i, fmt in enumerate(formats))
            xfs = '<xf numFmtId="0"/>' + "".join(f'<xf numFmtId="{164 + i}"/>' for i in range(len(formats)))
            z.writestr(
                "xl/styles.xml", f'<styleSheet xmlns="{SHEET}"><numFmts>{custom}</numFmts><cellXfs>{xfs}</cellXfs></styleSheet>'
            )
        for i, (title, part, rows) in enumerate(tabs, 1):
            names.append(f'<sheet name="{title}" sheetId="{100 + i}" r:id="rel{i}"/>')
            rels.append(f'<Relationship Id="rel{i}" Type="{REL}/worksheet" Target="{part}"/>')
            body = ""
            for n, values in enumerate(rows, 1):
                cells = ""
                for j, value in enumerate(values):
                    if value is None:
                        continue
                    v, style = value if isinstance(value, tuple) else (value, 0)
                    cells += f'<c r="{chr(65 + j)}{n}" s="{style}" t="str"><v>{escape(v)}</v></c>'
                body += f"<row>{cells}</row>"
            z.writestr(
                part.lstrip("/") if part.startswith("/") else "xl/" + part,
                f'<worksheet xmlns="{SHEET}"><sheetData>{body}</sheetData></worksheet>',
            )
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{SHEET}" xmlns:r="{REL}"><sheets>{"".join(names)}</sheets></workbook>')
        z.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(rels)
            + "</Relationships>",
        )


@pytest.mark.parametrize("target", ["worksheets/sheet2.xml", "/xl/worksheets/estimate.xml"])
def test_year_uses_relationship(tmp_path, target):
    path = tmp_path / "years.xlsx"
    workbook(
        path,
        [
            ("2025", target, [["Year"], ["200"]]),
            ("2024", "worksheets/sheet1.xml", [["Year"], ["100"]]),
        ],
    )
    assert list(build.table(path, "2025", "Year")) == [{"Year": "200"}]


def test_missing_year_is_not_the_second_tab(tmp_path):
    path = tmp_path / "years.xlsx"
    workbook(path, [("2025", "worksheets/sheet2.xml", [["Year"], ["200"]])])
    with pytest.raises(ValueError, match="2027"):
        list(build.table(path, "2027", "Year"))


def test_validate_named_year_before_install(tmp_path, monkeypatch):
    path = tmp_path / "electricity_areas.xlsx"
    monkeypatch.setattr(fetch, "shapes", lambda name: [{"LSOA21CD": "A"}, {"LSOA21CD": "B"}])
    header = ["LSOA code", "Number of meters", "Median consumption (kWh per meter)"]
    rows = [header, ["A", "10", "2500"], ["B", "20", "3000"]]
    workbook(path, [("2025", "worksheets/sheet2.xml", rows[:-1]), ("2024", "worksheets/sheet1.xml", rows)])
    with pytest.raises(ValueError, match="coverage"):
        fetch.validate_source(path)


@pytest.mark.parametrize(
    "title,header", [("renamed", ["Period", "Area code", "Sex"]), ("4", ["Period"]), ("4", ["Period", "Area code", "Sex"])]
)
def test_exclusions_need_named_sheet_and_header_even_when_empty(tmp_path, monkeypatch, title, header):
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    (tmp_path / "msoa.csv").write_text("lsoa,msoa,name\nA,M,Example\n")
    path = tmp_path / "life_expectancy.xlsx"
    rows = [["Period", "Area code", "Sex", "LE", "LCI", "UCI", "LE imputed"]]
    rows += [
        ["2019 to 2023", code, sex, "80", "79", "81", "0"]
        for code in ("M", *fetch.CODES, fetch.ENGLAND)
        for sex in ("Male", "Female")
    ]
    workbook(path, [("1", "worksheets/sheet1.xml", rows), (title, "worksheets/sheet4.xml", [header])])
    if title == "4" and len(header) == 3:
        fetch.validate_source(path)
    else:
        with pytest.raises(ValueError, match="4"):
            fetch.validate_source(path)


@pytest.mark.parametrize("missing", [*fetch.CODES, fetch.ENGLAND])
def test_life_expectancy_requires_borough_and_england_rows(tmp_path, monkeypatch, missing):
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    (tmp_path / "msoa.csv").write_text("lsoa,msoa,name\nA,M,Example\n")
    path = tmp_path / "life_expectancy.xlsx"
    rows = [["Period", "Area code", "Sex", "LE", "LCI", "UCI", "LE imputed"]]
    rows += [
        ["2019 to 2023", code, sex, "80", "79", "81", "0"]
        for code in ("M", *fetch.CODES, fetch.ENGLAND)
        if code != missing
        for sex in ("Male", "Female")
    ]
    workbook(path, [("1", "worksheets/sheet1.xml", rows), ("4", "worksheets/sheet4.xml", [["Period", "Area code", "Sex"]])])
    with pytest.raises(ValueError, match="coverage"):
        fetch.validate_source(path)


def test_imd_requires_rank_and_decile(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "shapes", lambda name: [{"LSOA21CD": "A"}])
    path = tmp_path / "imd.xlsx"
    workbook(path, [("IMD25", "worksheets/sheet2.xml", [["LSOA code (2021)"], ["A"]])])
    with pytest.raises(ValueError, match="rank or decile"):
        fetch.validate_source(path)


def test_missing_geography_before_legacy_workbook(tmp_path, monkeypatch):
    import json
    import sys
    from types import SimpleNamespace

    monkeypatch.setattr(fetch, "RAW", tmp_path)
    monkeypatch.setattr(fetch, "PARTS", {})
    monkeypatch.setattr(sys, "argv", ["fetch.py"])
    geography = "lsoa_wgs84.json"
    path = tmp_path / "electricity_areas.xlsx"
    monkeypatch.setattr(fetch, "SOURCES", {k: fetch.SOURCES[k] for k in (geography, path.name)})
    codes = [f"E{i:08d}" for i in range(sum(p.areas for p in fetch.PLACES.values()))]
    body = {"features": [{"properties": {"LSOA21CD": code}, "geometry": {"coordinates": [1, 2]}} for code in codes]}

    def download(url, **kwargs):
        assert url == fetch.SOURCES[geography][0]
        return SimpleNamespace(content=json.dumps(body).encode())

    monkeypatch.setattr(fetch, "get", download)
    header = ["LSOA code", "Number of meters", "Median consumption (kWh per meter)"]
    workbook(path, [("2025", "worksheets/sheet1.xml", [header, *[[code, "10", "2000"] for code in codes]])])
    receipt = {"validated": True, "fetched": "2026-12-30", **fetch.fingerprint(path)}
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({path.name: receipt}))
    fetch.main()
    log = json.loads(manifest.read_text())
    assert log[path.name] == receipt | {"validated": fetch.validation_version(path.name)}
    assert log[geography]["sha256"] == fetch.fingerprint(tmp_path / geography)["sha256"]


def energy_workbooks(folder, latest, stale=None):
    for kind in ("electricity", "gas"):
        year = latest[kind] if isinstance(latest, dict) else latest
        area_header = ["LSOA code", "Number of meters", "Median consumption (kWh per meter)"]
        council_header = [
            "Code",
            "Median consumption (kWh per meter): " + ("All Domestic" if kind == "electricity" else "Domestic"),
        ]
        for level, header in (("areas", area_header), ("councils", council_header)):
            name = f"{kind}_{level}.xlsx"
            rows = lambda value, header=header, level=level: (
                [header, ["A", "10", str(value)]]
                if level == "areas"
                else [header, *[[code, str(value)] for code in (*fetch.CODES, fetch.ENGLAND)]]
            )
            tabs = [("2025", "worksheets/old.xml", rows(100))]
            if name != stale:
                tabs.append((str(year), "worksheets/new.xml", rows(200)))
            workbook(folder / name, tabs)
        title, column = ("2.2.3", "Overall: Bill (Pounds)") if kind == "electricity" else ("2.3.3", "Overall: Bill (pounds)")
        workbook(
            folder / f"{kind}_bills.xlsx",
            [
                (
                    title,
                    "worksheets/bills.xml",
                    [
                        ["Year", "Region", column],
                        ["2025", "Merseyside & North Wales", "300"],
                        [str(2027 if kind == "electricity" else 2026), "Merseyside & North Wales", "400"],
                    ],
                )
            ],
        )


@pytest.mark.parametrize(
    "stale", [None, "electricity_areas.xlsx", "electricity_councils.xlsx", "gas_areas.xlsx", "gas_councils.xlsx"]
)
def test_energy_selects_the_intended_latest_release(tmp_path, monkeypatch, stale):
    monkeypatch.setattr(periods, "NOW", periods.NOW | {"energy": {"electricity": 2026, "gas": 2026}})
    monkeypatch.setattr(fetch, "shapes", lambda name: [{"LSOA21CD": "A"}])
    monkeypatch.setattr(facts, "RAW", tmp_path)
    monkeypatch.setattr(facts, "CITY", fetch.CODES[0])
    energy_workbooks(tmp_path, 2026, stale)
    for kind in ("electricity", "gas"):
        for level in ("areas", "councils", "bills"):
            name = f"{kind}_{level}.xlsx"
            if name == stale:
                with pytest.raises(ValueError, match="expected latest energy year 2026"):
                    fetch.validate_source(tmp_path / name)
            else:
                fetch.validate_source(tmp_path / name)
    city = SimpleNamespace(index={"A": 0}, areas=[{"c": "A"}], out={"city": {}, "areas": [{}]})
    if stale:
        with pytest.raises(ValueError, match=stale):
            facts.energy(city)
    else:
        facts.energy(city)
        for kind in ("electricity", "gas"):
            assert city.out["areas"][0][kind] == [200, 10]
            assert city.out["city"][kind] == city.out["city"][f"{kind}England"] == 200
        assert city.out["city"]["electricityBill"] == [2027, 400, 3400, False]
        assert city.out["city"]["gasBill"] == [2026, 400, 11200, False]
        dates = periods.for_site()
        assert dates["electricityYear"] == 2026
        assert dates["gasPeriod"] == "mid-May 2026 to mid-May 2027"
        assert dates["gasColumns"] == "may26_may27"


def test_energy_requires_release_metadata_to_move_with_workbook(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "shapes", lambda name: [{"LSOA21CD": "A"}])
    energy_workbooks(tmp_path, 2026)
    with pytest.raises(ValueError, match="expected latest energy year 2025, found 2026"):
        fetch.validate_source(tmp_path / "electricity_areas.xlsx")


@pytest.mark.parametrize(
    "name",
    [
        "electricity_areas.xlsx",
        "electricity_councils.xlsx",
        "electricity_bills.xlsx",
        "gas_areas.xlsx",
        "gas_councils.xlsx",
        "gas_bills.xlsx",
    ],
)
def test_energy_cache_cannot_keep_old_source_url(tmp_path, name):
    path = tmp_path / name
    path.write_bytes(b"old workbook")
    receipt = {"url": "https://example.org/old.xlsx", "fetched": "2026-12-31", **fetch.fingerprint(path)}
    with pytest.raises(ValueError, match="source URL changed"):
        fetch.verify_cache(path, {name: receipt})


def test_energy_receipt_is_specific_to_the_validated_year(tmp_path, monkeypatch):
    import json
    import sys

    monkeypatch.setattr(fetch, "RAW", tmp_path)
    monkeypatch.setattr(fetch, "PARTS", {})
    monkeypatch.setattr(fetch, "shapes", lambda name: [{"LSOA21CD": "A"}])
    monkeypatch.setattr(sys, "argv", ["fetch.py"])
    name = "electricity_areas.xlsx"
    monkeypatch.setattr(fetch, "SOURCES", {name: fetch.SOURCES[name]})
    path = tmp_path / name
    workbook(
        path,
        [
            (
                "2025",
                "worksheets/old.xml",
                [["LSOA code", "Number of meters", "Median consumption (kWh per meter)"], ["A", "10", "100"]],
            )
        ],
    )
    receipt = {
        "fetched": "2026-12-31",
        "url": fetch.SOURCES[name][0],
        "validated": fetch.validation_version(name),
        **fetch.fingerprint(path),
    }
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({name: receipt}))
    monkeypatch.setattr(periods, "NOW", periods.NOW | {"energy": {"electricity": 2026, "gas": 2025}})
    with pytest.raises(ValueError, match="expected latest energy year 2026"):
        fetch.main()
    assert json.loads(manifest.read_text())[name] == receipt


def test_electricity_and_gas_can_use_different_complete_releases(tmp_path, monkeypatch):
    years = {"electricity": 2027, "gas": 2026}
    monkeypatch.setattr(periods, "NOW", periods.NOW | {"energy": years})
    monkeypatch.setattr(fetch, "shapes", lambda name: [{"LSOA21CD": "A"}])
    monkeypatch.setattr(facts, "RAW", tmp_path)
    monkeypatch.setattr(facts, "CITY", fetch.CODES[0])
    energy_workbooks(tmp_path, years)
    for kind in years:
        for level in ("areas", "councils"):
            fetch.validate_source(tmp_path / f"{kind}_{level}.xlsx")
    city = SimpleNamespace(index={"A": 0}, areas=[{"c": "A"}], out={"city": {}, "areas": [{}]})
    facts.energy(city)
    assert city.out["areas"][0] == {"electricity": [200, 10], "gas": [200, 10]}
    assert city.out["city"]["electricity"] == city.out["city"]["gas"] == 200
    dates = periods.for_site()
    assert dates["electricityYear"] == 2027
    assert dates["gasPeriod"] == "mid-May 2026 to mid-May 2027"
    assert dates["gasColumns"] == "may26_may27"


@pytest.mark.parametrize(
    "kind,title,column,marker",
    [
        ("electricity", "2.2.3", "Overall: Bill (Pounds)", r"\ \ 0\ \p"),
        ("gas", "2.3.3", "Overall: Bill (pounds)", r"0\ \p"),
    ],
)
@pytest.mark.parametrize("where", ["year", "value", "older", "other-region", "none"])
def test_bill_provisional_status_uses_the_selected_fuel_year_and_cell(tmp_path, kind, title, column, marker, where):
    path = tmp_path / f"{kind}_bills.xlsx"
    workbook(
        path,
        [
            (
                title,
                "worksheets/bill.xml",
                [
                    ["Year", "Region", column],
                    [("2025", 1 if where == "older" else 0), "Merseyside & North Wales", "300"],
                    [("2026", 1 if where == "year" else 0), "Merseyside & North Wales", ("401", 1 if where == "value" else 0)],
                    [("2026", 1 if where == "other-region" else 0), "London", "500"],
                ],
            )
        ],
        [marker],
    )
    fetch.validate_source(path)
    assert build.regional_bill(path, title, column) == (2026, 401, where in ("year", "value"))


@pytest.mark.parametrize("kind", ["electricity", "gas"])
@pytest.mark.parametrize("count,median", [(None, None), (None, "100"), ("10", None), ("0", "100"), ("10", "0"), ("10", "NaN")])
def test_energy_blank_pair_is_unavailable_but_invalid_partial_or_zero_is_rejected(tmp_path, monkeypatch, kind, count, median):
    monkeypatch.setattr(periods, "NOW", periods.NOW | {"energy": {"electricity": 2026, "gas": 2026}})
    monkeypatch.setattr(fetch, "shapes", lambda name: [{"LSOA21CD": "A"}])
    monkeypatch.setattr(facts, "RAW", tmp_path)
    monkeypatch.setattr(facts, "CITY", fetch.CODES[0])
    energy_workbooks(tmp_path, 2026)
    path = tmp_path / f"{kind}_areas.xlsx"
    workbook(
        path,
        [
            (
                "2026",
                "worksheets/areas.xml",
                [["LSOA code", "Number of meters", "Median consumption (kWh per meter)"], ["A", count, median]],
            )
        ],
    )
    city = SimpleNamespace(index={"A": 0}, areas=[{"c": "A"}], out={"city": {}, "areas": [{}]})
    if count is None and median is None:
        fetch.validate_source(path)
        facts.energy(city)
        assert city.out["areas"][0][kind] is None
        assert city.out["areas"][0]["gas" if kind == "electricity" else "electricity"] == [200, 10]
    else:
        with pytest.raises(ValueError, match="Invalid energy value"):
            fetch.validate_source(path)
        with pytest.raises(ValueError, match="Invalid energy value"):
            facts.energy(city)


def test_bill_missing_latest_value_cannot_silently_use_previous_year(tmp_path):
    path = tmp_path / "gas_bills.xlsx"
    workbook(
        path,
        [
            (
                "2.3.3",
                "worksheets/bills.xml",
                [
                    ["Year", "Region", "Overall: Bill (pounds)"],
                    ["2025", "Merseyside & North Wales", "300"],
                    ["2026", "Merseyside & North Wales", None],
                ],
            )
        ],
    )
    with pytest.raises(ValueError, match="Invalid energy value"):
        fetch.validate_source(path)
