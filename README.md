# Open Liverpool

Facts about Liverpool from public records, for the whole city and for any street:

- ages, who lives alone or shares a home, and religion, from the Census
- what the same homes sold for in 2005–07 and again in the last few years
- where homes go to landlords and companies
- average council tax bills, and their share of what homes sell for
- how many crimes were recorded, what kinds, and what happened after them
- how many stop and searches there were, and how they ended
- outdoor fires recorded as deliberate, and what burned
- food hygiene ratings by business, street or ward, with dates and links to the official records
- betting shops on the gambling register
- storm overflows into the Mersey, with spills and hours for each one
- how busy each train station is
- free school meals, empty places and the latest Ofsted result for each school
- how many homes could get gigabit broadband
- how many addresses are at risk of flooding
- registered patients for each full-time GP
- sold prices, house ages, fuel poverty, deprivation and Census figures

"Filter the map" narrows the map to places that fit several of these at once, such as homes under £140,000 where over half have no car.

It is a plain website with no server, database, accounts or tracking. Searches happen in the browser.

## Try it

Open `site/index.html` in a browser. That's it.

## Host it yourself

```sh
docker compose up -d
```

Then open http://localhost:8080. The container only serves files, so there is nothing to configure or back up. To use another port, set `PORT`, for example `PORT=9000 docker compose up -d`. When the site has a public address, set it too, for example `SITE_URL=https://example.org/ docker compose up -d --build`. That adds a sitemap, and a picture and summary when someone shares a link.

For any other web server or static host, run `python pipeline/pages.py` (with `SITE_URL` set) and point it at `dist/web/`. That copy has a real page for each area, ward and everyday name such as Everton, so search engines can find them.

To download the sources and rebuild the data without installing Python:

```sh
docker compose run --rm data
docker compose up -d --build
```

## Rebuild the data with Python

You need Python 3.12 or newer.

```sh
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python pipeline/fetch.py    # downloads the sources into raw/ (about 300 MB kept)
.venv/bin/python pipeline/build.py    # writes site/data/
.venv/bin/python pipeline/facts.py    # adds site/data/facts.js
.venv/bin/python pipeline/about.py    # adds site/data/about.js, the summary of each ward
.venv/bin/python pipeline/pages.py    # writes dist/web/, the copy to put on a server
.venv/bin/python pipeline/bundle.py   # optional: one HTML file in dist/
```

`fetch.py` records the address, date and checksum of every download in `raw/manifest.json`.

To refresh only the food hygiene register, run `.venv/bin/python pipeline/fetch.py --refresh-food` and then `.venv/bin/python pipeline/facts.py`. The download checks all the files before replacing the cached copies. Rebuild the pages or the single file if you use them.

## Keep it up to date

```sh
.venv/bin/python pipeline/updates.py                  # lists the sources that have newer figures
.venv/bin/python pipeline/updates.py --apply          # takes in the ones that change during the year
.venv/bin/python pipeline/updates.py --compare main   # how the city's figures differ from another commit
```

`--apply` handles sold prices, crimes, stop and searches, food ratings, betting shops and the inflation figure. It moves the dates in `pipeline/periods.json`, downloads, rebuilds and lists what changed. The dates on the pages come from the same file, through `site/js/dates.js`. If a step fails, or a month has under half its usual records, it puts everything back. It doesn't commit or publish anything. Anything marked `LOOK AT THIS` moved by a fifth or more and needs a reason.

Crimes stop six months before the newest police file, so cases have had time to get a result. Sold prices move a quarter at a time.

The other sources come out about once a year, at a new address and sometimes in a new layout, so they are done by hand:

1. Change the address in `fetch.py`, or `BILLS` in `facts.py` for council tax.
2. Delete its file from `raw/`, then run `fetch.py`, `build.py`, `facts.py` and `about.py`.
3. Change its dates on the site. Search `site/js/` and this README for the old one.

Then run the tests. If a fixed total fails, recount it from the source before changing it.

## Tests

```sh
.venv/bin/playwright install chromium
.venv/bin/pytest   # BROWSER=firefox or webkit tests another browser
```

## What to know about the figures

- Most cover 302 small areas (Lower Layer Super Output Areas), not single streets. Each area is named after a street mostly inside it.
- Homes sold, crimes and food businesses are also counted for each street, in `onstreet.js`. Homes sold include those bought by landlords or companies and repossessions, but the typical price doesn’t. They are matched by street name, with the postcode or area deciding between streets that share one. A street needs 10 sales in three years for a typical price, and 229 of 5,802 have that many. About a quarter of crimes match no street, mostly because police place them at somewhere like a supermarket or nightclub.
- Census figures are from March 2021, during the pandemic. Fuel poverty is a modelled estimate for 2024. Deprivation groups are from 2025.
- Ward prices, repeat sales, landlord and company purchases, flood risk, takeaways, betting shops, stop and searches and schools use the official ward boundary. Other ward figures are approximate: they add up the small areas that mostly fall inside each ward.
- Shared or student homes are the Census group for people who aren't one family. It isn't a count of licensed HMOs. Religion is only shown as a breakdown: it isn't mapped, ranked, compared or used in filters.
- Repeat sales match postcode, number and street. House numbers stay in `raw/` and never reach the site.
- Buy-to-let and company sales are Land Registry's "category B". It also includes repossessions, and misses landlords who paid cash.
- The rise in general prices beside repeat sales is the Consumer Prices Index (D7BT). `updates.py --apply` works it out.
- Police move each crime to a nearby map point, so small areas are approximate.
- "What is it like to live in?" on ward pages is written by `about.py`. Names the council splits between wards, such as Everton, are listed in `NAMES` there. Their wards stay side by side, because middle prices can't be added together. The Baltic Triangle, Georgian Quarter and Ropewalks match no ward, so `QUARTERS` lists the small areas that mostly fall inside them. Crimes per 1,000 residents use 2021 Census residents, so places with many visitors, such as the city centre, look high.
- Stop and search figures count searches, not people. The age, gender and ethnicity in the source are dropped while downloading. Searches with no location are left out. Each police map point is matched to the official ward outlines. About 7% are within 10 metres of a ward boundary, so ward totals are approximate.
- "Deliberate" fires are the lead fire officer's judgement. Unknown causes count as accidental. The source stores identical neighbouring rows once with a repeat count, which `fetch.py` expands: ignoring it misses 100 Liverpool fires. Another 89 Merseyside fires have no known area.
- Ofsted results are each school's latest, in Ofsted's words. Three kinds are mixed: report cards since November 2025, older graded inspections, and short visits without new grades. They can't be compared, so never turn them into a score, average or ranking. Some date from before a school became an academy or changed trust, and are marked.
- Broadband figures are homes that could order a speed, from Ofcom's counts for each Census output area. Ofcom publishes full fibre only for whole councils, so the site uses gigabit.
- Flood risk counts addresses, including businesses, by the risk to the land around them. The file has no total to make a share from, and no entry for 379 Liverpool postcodes. It has no date either, so `FLOOD_DATE` in `measures.js` is the day it was downloaded. Change it when you refresh the file.
- An old food hygiene rating isn't a late one: lower-risk places are inspected less often, and the records have no due date. Ages count back from the date of the source file.
- Patients per GP uses full-time-equivalent GPs without trainees. A surgery gets a figure only if NHS England marks its GP records "Fully provided" and they add up to at least one full-time post. The Liverpool and England totals include every practice that reported a GP. Official names that include a doctor's name are replaced in `facts.py`.
- The gambling register includes applications and can list shops that have closed. Each address is counted once. Coverage differs between councils, so the site doesn't compare them.
- Storm overflow hours are for each overflow and can overlap, so they aren't added up. "Counted spills" is the Environment Agency's measure, not a count of separate events.
- Station figures are estimated entries plus exits. The source splits one city centre total between four stations in fixed proportions (38%, 37%, 17% and 8% every year since 2011/12), so the site shows them together. Counting changes, including 2019/20, 2024/25 and 2025/26 for Merseyside, make close comparisons between years unsafe.
- The food search uses the Food Standards Agency’s Liverpool register on the date shown. It looks up businesses locally, including those awaiting inspection. The location is a matched street name and council ward where available. Businesses whose address the agency hides, often because it is someone’s home, are left out (377 on 29 December 2026). The links open the official record, where a later rating may be available.
- Sold prices are the middle price of standard sales in the latest three years. Fewer than 10 sales gives no price. They aren't adjusted for inflation.
- Neither map source labels every home. Unnamed buildings shaped like houses, terraces or flats are drawn as homes, so some will be wrong.

## Files

| Folder | What it holds |
| --- | --- |
| `site/js/` | The website's code. `measures.js` defines every figure, `map.js` draws the maps, `pages/` has one file per page |
| `site/data/` | Built data, ready to serve |
| `pipeline/` | Scripts that download and build the data |
| `tests/` | Checks on the data and the website |

## Licences

The code is under the [MIT licence](LICENSE). The data has its own licences and credits, listed in [DATA-LICENCES.md](DATA-LICENCES.md).

This is an independent project. It isn't run by Liverpool City Council.
