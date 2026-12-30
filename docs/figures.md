# About the figures

What each figure counts, what it leaves out and what it can't tell you.

## Areas, streets and wards

- Most cover 302 small areas (Lower Layer Super Output Areas), not single streets. Each area is named after a street mostly inside it.
- Homes sold, crimes and food businesses are also counted for each street, in `onstreet.js`. Homes sold include those bought by landlords or companies and repossessions, but the typical price doesn’t. They are matched by street name, with the postcode or area deciding between streets that share one. A street needs 10 sales in three years for a typical price, and 229 of 5,802 have that many. About a quarter of crimes match no street, mostly because police place them at somewhere like a supermarket or nightclub.
- Ward prices, repeat sales, landlord and company purchases, flood risk, takeaways, betting shops, stop and searches and schools use the official ward boundary. Other ward figures are approximate: they add up the small areas that mostly fall inside each ward.
- "What is it like to live in?" on ward pages is written by `about.py`. Names the council splits between wards, such as Everton, are listed in `NAMES` there. Their wards stay side by side, because middle prices can't be added together. The Baltic Triangle, Georgian Quarter and Ropewalks match no ward, so `QUARTERS` lists the small areas that mostly fall inside them. Crimes per 1,000 residents use 2021 Census residents, so places with many visitors, such as the city centre, look high.

## People

- Census figures are from March 2021, during the pandemic. Fuel poverty is a modelled estimate for 2024. Deprivation groups are from 2025.
- Shared or student homes are the Census group for people who aren't one family. It isn't a count of licensed HMOs. Religion is only shown as a breakdown: it isn't mapped, ranked, compared or used in filters.

## Homes

- Sold prices are the middle price of standard sales in the latest three years. Fewer than 10 sales gives no price. They aren't adjusted for inflation.
- Repeat sales match postcode, number and street. House numbers stay in `raw/` and never reach the site.
- The rise in general prices beside repeat sales is the Consumer Prices Index (D7BT). `updates.py --apply` works it out.
- Buy-to-let and company sales are Land Registry's "category B". It also includes repossessions, and misses landlords who paid cash.

## Crime and fires

- Police move each crime to a nearby map point, so small areas are approximate.
- Stop and search figures count searches, not people. The age, gender and ethnicity in the source are dropped while downloading. Searches with no location are left out. Each police map point is matched to the official ward outlines. About 7% are within 10 metres of a ward boundary, so ward totals are approximate.
- "Deliberate" fires are the lead fire officer's judgement. Unknown causes count as accidental. The source stores identical neighbouring rows once with a repeat count, which `fetch.py` expands: ignoring it misses 100 Liverpool fires. Another 89 Merseyside fires have no known area.

## Local

- Ofsted results are each school's latest, in Ofsted's words. Three kinds are mixed: report cards since November 2025, older graded inspections, and short visits without new grades. They can't be compared, so never turn them into a score, average or ranking. Some date from before a school became an academy or changed trust, and are marked. Every school in Ofsted's file is listed. The 27 without published pupil numbers, or outside the free school meals figures, are in `otherSchools`: special schools, nurseries, alternative provision and four others.
- Patients per GP uses full-time-equivalent GPs without trainees. A surgery gets a figure only if NHS England marks its GP records "Fully provided" and they add up to at least one full-time post. The Liverpool and England totals include every practice that reported a GP. Official names that include a doctor's name are replaced in `facts.py`.
- The food search uses the Food Standards Agency’s Liverpool register on the date shown. It looks up businesses locally, including those awaiting inspection. The location is a matched street name and council ward where available. Businesses whose address the agency hides, often because it is someone’s home, are left out (377 on 29 December 2026). The links open the official record, where a later rating may be available.
- An old food hygiene rating isn't a late one: lower-risk places are inspected less often, and the records have no due date. Ages count back from the date of the source file.
- The gambling register includes applications and can list shops that have closed. Each address is counted once. Coverage differs between councils, so the site doesn't compare them.
- Broadband figures are homes that could order a speed, from Ofcom's counts for each Census output area. Ofcom publishes full fibre only for whole councils, so the site uses gigabit.
- Flood risk counts addresses, including businesses, by the risk to the land around them. The file has no total to make a share from, and no entry for 379 Liverpool postcodes. It has no date either, so `FLOOD_DATE` in `measures.js` is the day it was downloaded. Change it when you refresh the file.
- Storm overflow hours are for each overflow and can overlap, so they aren't added up. "Counted spills" is the Environment Agency's measure, not a count of separate events.
- Station figures are estimated entries plus exits. The source splits one city centre total between four stations in fixed proportions (38%, 37%, 17% and 8% every year since 2011/12), so the site shows them together. Counting changes, including 2019/20, 2024/25 and 2025/26 for Merseyside, make close comparisons between years unsafe.

## Maps

- Neither map source labels every home. Unnamed buildings shaped like houses, terraces or flats are drawn as homes, so some will be wrong.
