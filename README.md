# Open Liverpool

Explore Liverpool by street, postcode or ward. Search for a road to see matching home sales and food businesses, then use the map to explore the surrounding area. Police records cover an area or a ward and can't give a reliable count for a single street.

![Aigburth Road with the Minehead Road area outlined on the map. The street and the surrounding area each have their own sold price.](docs/street.png)

Map © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Source: Office for National Statistics. Contains OS data © Crown copyright and database right 2026. Contains HM Land Registry data © Crown copyright and database right 2021. Food ratings from the Food Standards Agency. [Data credits and licences](DATA-LICENCES.md).

## What's in it

- **People:** ages, who lives alone or shares a home, religion, fuel poverty and deprivation
- **Homes:** sold prices, what the same homes sold for in 2005–07 and in the last few years, buy-to-let and company purchases and repossessions, council tax, house ages, renting, gigabit broadband and flood risk
- **Crime:** what was recorded and what happened after it, stop and searches, and outdoor fires recorded as deliberate
- **Local:** food hygiene ratings, Ofsted results, free school meals, patients per GP, takeaways, betting shops, train stations and sewage spills into the Mersey

Search for a street or postcode, or open a ward or a name people use, such as Everton or the Baltic Triangle. Ward pages sum up what each one is like to live in. You can compare places side by side, or filter the map to areas that fit several things at once, such as homes under £140,000 where over half have no car.

The site runs in your browser. It has no accounts or analytics. Postcode searches stay on your device. The web host can log page requests and IP addresses.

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
.venv/bin/python pipeline/bundle.py
.venv/bin/pytest   # BROWSER=firefox or webkit tests another browser
```

Changes go through a pull request, which GitHub tests in Chromium and Firefox. Bring the branch up to date with `main` before merging, as `main` isn't tested again afterwards. It doesn't have the source downloads, so if you change the figures, run the tests with `raw/` in place first.

## Licences

The code is under the [MIT licence](LICENSE). The data has its own licences and credits, listed in [DATA-LICENCES.md](DATA-LICENCES.md).

This is an independent project. It isn't run by Liverpool City Council.
