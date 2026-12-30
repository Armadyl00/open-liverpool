# Open Liverpool

Look up any street in Liverpool and see who lives there, what homes sell for, how much crime there is and what's nearby, all from public records.

![The page for Lark Lane, with a map of the area and figures for homes sold, crimes and food businesses](docs/street.png)

## What's in it

- **People:** ages, who lives alone or shares a home, religion, fuel poverty and deprivation
- **Homes:** sold prices, what the same homes sold for in 2005–07 and in the last few years, sales to landlords and companies, council tax, house ages, renting, gigabit broadband and flood risk
- **Crime:** what was recorded and what happened after it, stop and searches, and outdoor fires recorded as deliberate
- **Local:** food hygiene ratings, Ofsted results, free school meals, patients per GP, takeaways, betting shops, train stations and sewage spills into the Mersey

Search for a street or postcode, or open a ward or a name people use, such as Everton or the Baltic Triangle. Ward pages sum up what each one is like to live in. You can compare places side by side, or filter the map to areas that fit several things at once, such as homes under £140,000 where over half have no car.

It is a plain website with no server, database, accounts or tracking. Searches happen in the browser.

Many figures are for a small area rather than one street, and some are estimates. [About the figures](docs/figures.md) explains what each one counts and leaves out.

## Try it

Open `site/index.html` in a browser. That's it.

## Host it yourself

```sh
docker compose up -d
```

Then open http://localhost:8080. The container only serves files, so there is nothing to configure or back up. To use another port, set `PORT`, for example `PORT=9000 docker compose up -d`. When the site has a public address, set it too, for example `SITE_URL=https://example.org/ docker compose up -d --build`. That adds a sitemap, and a picture and summary when someone shares a link.

For any other web server or static host, run `python pipeline/pages.py` (with `SITE_URL` set) and point it at `dist/web/`. That copy has a real page for each area, ward and everyday name such as Everton, so search engines can find them. Those pages also tell browsers to run only the site's own code, as hosts such as GitHub Pages can't send that rule themselves. To use GitHub Pages, see [Publishing on GitHub Pages](docs/publishing.md).

## Work on it

| Folder | What it holds |
| --- | --- |
| `site/js/` | The website's code. `measures.js` defines every figure, `map.js` draws the maps, `pages/` has one file per page |
| `site/data/` | Built data, ready to serve |
| `pipeline/` | Scripts that download and build the data. See [Building and updating the data](docs/data.md) |
| `tests/` | Checks on the data and the website |

Run the tests with Python 3.12 or newer:

```sh
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium
.venv/bin/pytest   # BROWSER=firefox or webkit tests another browser
```

Changes go through a pull request, which GitHub tests in Chromium and Firefox. Bring the branch up to date with `main` before merging, as `main` isn't tested again afterwards. It doesn't have the source downloads, so if you change the figures, run the tests with `raw/` in place first.

## Licences

The code is under the [MIT licence](LICENSE). The data has its own licences and credits, listed in [DATA-LICENCES.md](DATA-LICENCES.md).

This is an independent project. It isn't run by Liverpool City Council.
