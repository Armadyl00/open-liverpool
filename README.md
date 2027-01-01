# Open Liverpool

**Use it now at [openliverpool.org](https://openliverpool.org/).** It's free and there's nothing to install.

Explore Liverpool and Sefton by street, postcode or ward. Search for a road to see matching home sales and food businesses, then use the map to explore the surrounding area. Police records cover an area or a ward and can't give a reliable count for a single street.

Covers **493 neighbourhoods, 86 council wards and 17,331 postcodes** across Liverpool and Sefton. The figures describe their published statistical geography, not individual households.

**Try it:** [Aigburth Road street sales](https://openliverpool.org/area/minehead-road/?street=Aigburth%20Road) · [Ainsdale ward](https://openliverpool.org/sefton/ward/ainsdale/) · [Compare places](https://openliverpool.org/compare/).

![Aigburth Road with the Minehead Road area outlined on the map. The street and the surrounding area each have their own sold price.](docs/street.png)

Map © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Source: Office for National Statistics. Contains OS data © Crown copyright and database right 2026. Contains HM Land Registry data © Crown copyright and database right 2021. Food ratings from the Food Standards Agency. [Data credits and licences](DATA-LICENCES.md).

## What's in it

- **People:** ages, who lives alone or shares a home, ethnic group, religion, fuel poverty and deprivation
- **Homes:** sold prices, how much the same homes sold for around 2006, 2015 and 2025, set against inflation, buy-to-let and company purchases and repossessions, council tax, house ages, renting, gigabit broadband and flood risk
- **Crime:** what was recorded and what happened after it, stop and searches, and outdoor fires recorded as deliberate
- **Local:** food hygiene ratings, Ofsted results, free school meals, patients per GP, road injuries, distance to the nearest state primary and secondary schools, supermarket, bank, Post Office, pharmacy, council library and train station, bank branches, takeaways, betting shops, train stations and sewage spills

Search for a street or postcode, or open a ward or a name people use, such as Everton, Southport or the Baltic Triangle. One search covers both boroughs, and each place is compared with its own. Ward pages sum up what each one is like to live in. You can compare places side by side, or filter the map to areas that fit several things at once, such as homes under £140,000 where over half have no car.

The site runs in your browser. It has no accounts. Postcode searches stay on your device. The public site at [openliverpool.org](https://openliverpool.org/) counts visits with Cloudflare Web Analytics, which doesn’t use cookies. Copies you host yourself have no analytics. Any web host can log page requests and IP addresses.

Many figures are for a small area rather than one street, and some are estimates. [About the figures](docs/figures.md) explains what each one counts and leaves out.

## Run your own copy

```sh
git clone https://github.com/Armadyl00/open-liverpool.git
cd open-liverpool
docker compose up -d
```

Then open http://localhost:8080. The container only serves files, so there is nothing to configure or back up. To use another port, set `PORT`, for example `PORT=9000 docker compose up -d`. When the site has a public address, set it too, for example `SITE_URL=https://example.org/ docker compose up -d --build`. That adds a sitemap, and a picture and summary when someone shares a link.

To look around without Docker, open `site/index.html` from the downloaded folder.

For any other web server or static host, run `python pipeline/pages.py` (with `SITE_URL` set) and point it at `dist/web/`. That copy has a real page for everything, including each area, ward and everyday name such as Everton, so search engines can find them. It also has a `404.html` for wrong addresses, and older links with a `#` still open the right page. Those pages also tell browsers to run only the site's own code, as some hosts can't send that rule themselves. The public site is on Cloudflare: see [Publishing](docs/publishing.md).

## Work on it

| Folder | What it holds |
| --- | --- |
| `site/js/` | The website's code. `measures.js` defines every figure, `map.js` draws the maps, `pages/` has one file per page |
| `site/data/` | Built data, ready to serve |
| `pipeline/` | Scripts that download and build the data. See [Building and updating the data](docs/data.md) |
| `tests/` | Checks on the data and the website |

Run `./check smoke` for a quick check. See [Contributing](CONTRIBUTING.md) for setup and the full test workflow.

## Contribute

Found a discrepancy in the data, a website bug or something that could be better? [Report it on GitHub](https://github.com/Armadyl00/open-liverpool/issues/new/choose) or use the [contact page](https://openliverpool.org/contact/). Where possible, include the place or page, measure, date and source so the result can be reproduced.

If you'd like to help with the code, start with the [good first issues](https://github.com/Armadyl00/open-liverpool/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) or [help wanted](https://github.com/Armadyl00/open-liverpool/issues?q=is%3Aissue+is%3Aopen+label%3A%22help+wanted%22). Comment on an issue before starting so work can be coordinated, fork the repository, and open a focused pull request. [Contributing](CONTRIBUTING.md) explains how to run the checks and verify changes to published figures.

## Licences

The code is under the [MIT licence](LICENSE). The data has its own licences and credits, listed in [DATA-LICENCES.md](DATA-LICENCES.md).

This is an independent project. It isn't run by Liverpool City Council or Sefton Council.
