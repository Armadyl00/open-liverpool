# About the figures

What each figure counts, what it leaves out and what it can't tell you.

## Areas, streets and wards

- Liverpool has 302 small areas (2021 Lower Layer Super Output Areas) and 64 electoral wards. Sefton has 191 and 22. A street name labels each small area. Its figures cover everything inside the outline, which may include only part of that street. Long roads can cross several areas.
- Only residential sales and food businesses are matched to individual street names. `onstreet.js` stores the number of matching sales, the median and its sample size when at least ten sales qualify, and the number of matched food businesses. We use the postcode's small area to distinguish repeated street names where possible. Ambiguous matches are omitted. A shared street name has no food total.
- A postcode uses its own ward code from Code-Point Open, even when most of its small area falls in another ward. Sales, repeat sales, flood risk, takeaways, gambling premises and schools use ward codes. Police records use the published map point.
- For the Census and broadband, we group 1,624 output areas in Liverpool and 942 in Sefton using the [ONS best-fit lookup to 2026 wards](https://www.arcgis.com/home/item.html?id=2f38a8a3773f4c4ca880807a9049c6b6). For Liverpool it is the same as the 2025 one. We add counts before calculating shares. Output areas can straddle boundaries. Census disclosure controls mean that adding wards can give a slightly different result from the published city total.
- Fuel poverty, house ages, council tax, outdoor fires and deprivation are only published for small areas. Ward pages show the lowest and highest figure among the ward's areas and list each one. Never add areas up, average them or split them between wards. Only 81% of postcodes sit in the ward their small area overlaps most, and grouping whole areas gave Waterfront North 49% of homes in council tax band A. The council's own records say 4%.
- A ward lists every small area with at least one Census output area in it by the ONS lookup (`areas` in `facts.js`). An area whose output areas go to more than one ward is marked "partly in this ward". The lookup is a best fit, so an unmarked area can still cross the line slightly. Don't call it "wholly inside". Where a page names one ward for an area, it is the ward with most of its Census households. The ward covering most of its land was wrong for 33 areas, and 10 of those had no homes in it.
- We looked for official figures for the 64 wards on 30 December 2026. The council's [ward profiles](https://liverpool.gov.uk/council/key-statistics-and-data/ward-information/ward-profiles/) have council tax bands (September 2024) and fuel poverty (2022 data), both older than ours. Its [2025 deprivation report](https://liverpool.gov.uk/council/key-statistics-and-data/indices-of-deprivation) says there is no official ward-level data. We found none for fires, house ages or average bills. Sefton's [ward profiles](https://www.sefton.gov.uk/your-council/plans-policies/business-intelligence-insight-performance/sefton-ward-profiles-local-insight/) add up whole small areas that best fit its new wards, which is the method above that we don't use.
- Wards are those of December 2026. Liverpool's haven't changed since 2025. Sefton's were first used in May 2026.
- Averages are for the borough a place is in, and the two are never added together. Compare can put a street from each side by side. Map colours change at the same figures in both, except flood risk, where nearly all of Sefton would be the top colour.
- `about.py` writes the ward summaries. Names such as Everton cover several wards, so the pages keep their prices separate. The Baltic Triangle, Georgian Quarter and Ropewalks have no matching ward. Their pages explain which nearby areas the figures cover.

## People

- Census figures are from March 2021, during the pandemic. Fuel poverty is a modelled estimate for 2024. Deprivation groups are from 2025.
- Shared or student homes are the Census group for people who aren't one family. It isn't a count of licensed HMOs. Ethnic group (Census table TS021) shows the five main groups out of 100, then the number of people in each of the 19 detailed groups. Religion and ethnic group are only shown as breakdowns: they aren't mapped, ranked, compared or used in filters.

## Homes

- The street count includes matched sales of houses and flats in Land Registry categories A and B over the three years shown. A home sold twice counts twice. Transactions marked “Other”, missing or unmatched postcodes and unrecognised street names are excluded. Registrations can arrive months after completion.
- The median uses only standard sales (category A). We show it to the nearest £1,000 when at least 10 qualify. Prices are in the money of the day.
- Repeat sales match postcode, number and street. House numbers stay in `raw/` and never reach the site.
- The rise in general prices beside repeat sales is the Consumer Prices Index (D7BT). `updates.py --apply` works it out.
- Buy-to-let and company sales are Land Registry's "category B". It also includes repossessions, and misses landlords who paid cash.

## Crime and fires

- [Police move incidents to nearby map points](https://data.police.uk/about/#location-anonymisation). A street label identifies a map point and can't tell us how many crimes took place on a road. The figures show recorded incidents, including those involving visitors, and say nothing about an individual's risk.
- Small areas use the police area code. A ward counts every Merseyside Police record whose published point is inside its boundary, even if the area code is in a neighbouring borough. Points outside a borough's wards still count for their small area and the borough. Sources and limits gives both numbers. Other forces' files hold a few records with Liverpool or Sefton area codes. We don't use them.
- Counts and kinds of crime use the latest 12 months. Anti-social behaviour is separate. Outcomes cover a different 12 months ending six months earlier to allow time for cases to progress. Areas with fewer than 50 crimes in that period have no outcome percentage. A court mention includes pending or unpublished results and does not establish a conviction.
- Crimes per 1,000 residents use the latest ONS mid-year population estimates for wards and 2021 small areas, from Nomis dataset NM_2014_1. ONS calls these official statistics in development. Every Liverpool ward and named place shows a rate. ONS had no estimates for Sefton's new wards in December 2026, so their pages give the number of crimes without one. Crimes against visitors and workers are counted but only residents are in the population, so rates in the city centre are high partly for that reason. The page says so wherever a rate is over 1.5 times the city's. "People in 2021" stays the Census count.
- Stop and search figures count searches, not people. The age, gender and ethnicity in the source are dropped while downloading. Searches with no location are left out. Each police map point is matched to the official ward outlines. About 7% are within 10 metres of a ward boundary, so ward totals are approximate.
- "Deliberate" fires are the lead fire officer's judgement. Unknown causes count as accidental. The source stores identical neighbouring rows once with a repeat count, which `fetch.py` expands: ignoring it misses 100 Liverpool fires. Another 89 Merseyside fires have no known area.

## Local

- Ofsted results are each school's latest, in Ofsted's words. Three kinds are mixed: report cards since November 2025, older graded inspections, and short visits without new grades. They can't be compared, so never turn them into a score, average or ranking. Some date from before a school became an academy or changed trust, and are marked. Every school in Ofsted's file is listed. The 27 without published pupil numbers, or outside the free school meals figures, are in `otherSchools`: special schools, nurseries, alternative provision and four others.
- Patients per GP uses full-time-equivalent GPs without trainees. A surgery gets a figure only if NHS England marks its GP records "Fully provided" and they add up to at least one full-time post. The Liverpool and England totals include every practice that reported a GP. Official names that include a doctor's name are replaced in `places.py`.
- The food search uses the Food Standards Agency’s register for each borough on the date shown. It looks up businesses locally, including those awaiting inspection. The location is a matched street name and council ward where available. Listings without a published postcode are excluded from the directory, examples and street counts. The links open the official record, where a later rating may be available.
- An old food hygiene rating isn't a late one: lower-risk places are inspected less often, and the records have no due date. Ages count back from the date of the source file.
- Supermarket distances are straight lines from the middle of each postcode to Geolytix's shops of 280 m² or more. Membership warehouses and shops across the Mersey or the Ribble are left out, and shops just outside the city are kept. An area, ward or city figure is the median of its postcodes, not of its homes. Independent shops and small branches aren't in it, so never call a place a "food desert" from this. A postcode search works out its own distances in the browser, from `points.js`.
- The gambling register includes applications and can list shops that have closed. Each address is counted once. Coverage differs between councils, so the site doesn't compare them.
- Broadband figures are homes that could order a speed, from Ofcom's counts for each Census output area. Ofcom publishes full fibre only for whole councils, so the site uses gigabit.
- Flood risk counts addresses, including businesses, by the risk to the land around them. The file has no total to make a share from, and no entry for 379 Liverpool and 200 Sefton postcodes. It has no date either, so `FLOOD_DATE` in `measures.js` is the day it was downloaded. Change it when you refresh the file.
- Council tax bills leave out parish and town council charges, which some parts of Sefton also pay.
- Liverpool's storm overflows are those that empty into the Mersey. Sefton's are all of those inside the boundary, whichever water they empty into. The regulator treats one monitored for less than 90% of the year as incomplete: four in Sefton are, and say so.
- Storm overflow hours are for each overflow and can overlap, so they aren't added up. "Counted spills" is the Environment Agency's measure, not a count of separate events.
- Station figures are estimated entries plus exits. The source splits one city centre total between four stations in fixed proportions (38%, 37%, 17% and 8% every year since 2011/12), so the site shows them together. Counting changes, including 2019/20, 2024/25 and 2025/26 for Merseyside, make close comparisons between years unsafe.

## Maps

- Neither map source labels every home. Unnamed buildings shaped like houses, terraces or flats are drawn as homes, so some will be wrong.
