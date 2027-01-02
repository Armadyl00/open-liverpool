/* The four parts of every street and ward page: Homes, Local, Crime and People. */
// The first figure in each part is the one the map starts on. People and Crime open with charts, so theirs has no row.
const PARTS = {
  homes: ["Homes", ["price", "owned", "private", "social", "old", "tax", "electricity", "gas", "giga", "flood", "btl", "resale"]],
  local: [
    "Local",
    ["market", "bank", "post", "pharmacy", "library", "rail", "hurt", "take", "gps", "primary", "secondary", "schools", "bets"],
  ],
  crime: ["Crime", ["crimes", "crimeRate", "crime", "stops", "fires"]],
  people: [
    "People",
    ["alone", "young", "older", "lifeMale", "lifeFemale", "shared", "claims", "nocar", "fuel", "crowded", "decile"],
  ],
};
const CHARTED = ["alone", "young", "older", "shared", "crimes", "crimeRate"]; // drawn in the charts, so not repeated in the table
const partOf = (key) => Object.keys(PARTS).find((p) => PARTS[p][1].includes(key));

// Official address-level checks, separate from the neighbourhood statistics. No searched address is passed to them.
function homeChecks(place) {
  const sefton = place === PLACES.sefton;
  const links = [
    ["Check Council Tax band", "https://www.gov.uk/council-tax-bands"],
    ["Find an energy performance certificate (EPC)", "https://www.gov.uk/find-energy-certificate"],
    [
      "Search planning applications",
      sefton
        ? "https://www.sefton.gov.uk/planapps"
        : "https://liverpool.gov.uk/planning-and-building-control/search-and-track-planning-applications/search-for-planning-applications/",
    ],
    sefton
      ? [
          "Request the housing licence register",
          "https://www.sefton.gov.uk/housing/private-sector-housing/landlord-licensing-and-accreditation/public-register-of-housing-licences/",
        ]
      : [
          "Search the housing licence register",
          "https://liverpool.gov.uk/business/licences-and-permits/landlord-licensing/register-licensed-properties/",
        ],
  ];
  return `<section class="names" aria-labelledby="official-home-checks"><h2 id="official-home-checks">Official checks for a home</h2>
    <ul>${links.map(([name, url]) => `<li><a href="${url}" referrerpolicy="no-referrer">${name}</a></li>`).join("")}</ul></section>`;
}

const AGES = ["Under 15", "15 to 24", "25 to 44", "45 to 64", "65 and over"];
const LIVING = ["Living alone", "Couples and families", MEASURES.shared.name, "Other households with dependent children"];
const RELIGIONS = ["No religion", "Christian", "Muslim", "Other religions", "Didn’t answer"];
const ETHNIC = ["White", "Asian", "Black", "Mixed", "Other"];
// The Census's own names, in the order facts.py counts them.
const ETHNIC_GROUPS = [
  "English, Welsh, Scottish, Northern Irish or British",
  "Irish",
  "Gypsy or Irish Traveller",
  "Roma",
  "Other White",
  "Bangladeshi",
  "Chinese",
  "Indian",
  "Pakistani",
  "Other Asian",
  "African",
  "Caribbean",
  "Other Black",
  "White and Asian",
  "White and Black African",
  "White and Black Caribbean",
  "Other Mixed",
  "Arab",
  "Any other ethnic group",
];

const middle = (values) => {
  const v = [...values].sort((a, b) => a - b);
  return (v[Math.floor((v.length - 1) / 2)] + v[Math.ceil((v.length - 1) / 2)]) / 2;
};

const typicalHurt = (places) => Math.round(middle(places.map((p) => get(p, "hurt"))));
const typicalStops = () => Math.round(middle(core.wards.map((w) => get(w, "stops"))));

// Bars for one place, each with a line and a number for the borough.
function mix(title, names, here, city, format = whole) {
  const top = Math.max(...here, ...(city || []), 1) * 1.05;
  const row = (name, i) => `<tr><th scope="row">${name}</th><td class="here">${city ? format(here[i]) : number(here[i])}</td>
    <td class="meter"><div><i style="width:${(here[i] / top) * 100}%"></i>${city ? `<u style="left:${(city[i] / top) * 100}%"></u>` : ""}</div></td>
    ${city ? `<td class="city">${format(city[i])}</td>` : ""}</tr>`;
  const head = city ? "" : ' class="hide"';
  return `<section><h2>${title}</h2><table class="mix"><thead${head}><tr><th><span class="hide">Group</span></th>
    <th>${city ? "Here" : "Crimes"}</th><td class="meter"></td>${city ? `<th><span class="mark">${borough.name}</span></th>` : ""}</tr></thead>
    <tbody>${names.map(row).join("")}</tbody></table></section>`;
}
const agesOf = (x, city) => mix("Ages", AGES, x.aged, city && city.aged);

const ethnicShare = (v) => (v > 0 && v < 0.01 ? "&lt;0.01%" : `${v.toLocaleString("en-GB", { maximumFractionDigits: 2 })}%`);
const religionShare = (v) => (v > 0 && v < 0.1 ? "&lt;0.1%" : tenth(v));
const religionShares = ({ census: c }) =>
  [
    c["No religion"],
    c.Christian,
    c.Muslim,
    c.Buddhist + c.Hindu + c.Jewish + c.Sikh + c["Other religion"],
    c["Not answered"],
  ].map((n) => (100 * n) / c.religionBase);
const ethnicShares = (counts) => {
  const total = sum(counts);
  return counts.map((n) => (100 * n) / total);
};

function ethnicTable(x) {
  const [here, city] = [sum(x.ethnicity), sum(facts.city.ethnicity)];
  const rows = ETHNIC_GROUPS.map((name, i) => {
    const [n, all] = [x.ethnicity[i], facts.city.ethnicity[i]];
    return [name, number(n), ethnicShare((100 * n) / here), ethnicShare((100 * all) / city)];
  });
  return `<details class="more ethnic"><summary>Ethnicity</summary>
    <div class="wide">${grid(["", "People", "Here", borough.name], rows)}</div></details>`;
}

// Three whole years, so the time of year makes no difference.
const crimeYears = ({ crimeYears }) => crimeYears.map((n, i) => [n, facts.city.crimeMonths[12 * i + 11][0].slice(-4)]);

const CHARTS_OF = {
  people: ({ x }) => `<div class="mixes">${agesOf(x, facts.city)}
      ${mix("Who shares a home", LIVING, x.living, facts.city.living)}
      ${mix("Ethnic group", ETHNIC, ethnicShares(x.ethnic), ethnicShares(facts.city.ethnic), ethnicShare)}
      ${mix("Religion", RELIGIONS, religionShares(x), religionShares(facts.city), religionShare)}</div>
    ${censusDetails(x)}${ethnicTable(x)}
    <p class="src">Census 2021. Ages, ethnic group and religion are out of 100 people, and homes are out of 100 homes.</p>`,
  crime(place) {
    const { x } = place;
    const counts = new Map(x.kinds);
    const rows = facts.city.crimeTypes.map(([name], i) => [name, counts.get(i) ?? 0]).sort((a, b) => b[1] - a[1]);
    const [places, name] = place.w === undefined ? [core.wards, "ward"] : [core.areas, "area"];
    const reports = `${number(x.antisocial)} report${x.antisocial === 1 ? "" : "s"}`;
    const rate = residentCrimeRate(x);
    const rateLine =
      name === "area"
        ? rate === null
          ? '<p class="cap">Crimes per 1,000 residents: unavailable.</p>'
          : `<p><strong>${number(rate)} crimes per 1,000 residents</strong> · ${number(x.residents)} residents in mid-${facts.city.residentsYear}. <a href="${sectionUrl("sources")}">Sources</a></p>`
        : "";
    return `<section><h2>Crimes recorded in this ${name}</h2><p class="cap">${WHEN.crimes}</p><p class="figure"><b>${number(x.crimes)}</b>
        <span>${number(Math.round(middle(places.map((p) => p.x.crimes))))} in a typical ${borough.name} ${name}</span></p>
        ${rateLine}<p class="cap">There were also ${reports} of anti-social behaviour, which police count separately.</p>
        <h3>Years ending in ${WHEN.crimes.split(" ").at(-2)}</h3>${columns(crimeYears(x), number, "Crimes in each year")}</section>
      ${mix(
        "What they were",
        rows.map(([kind]) => kind),
        rows.map(([, n]) => n),
      )}
      <p class="src">Merseyside Police move incidents to nearby map points for privacy. A street name can’t tell us how many crimes happened on that street.</p>`;
  },
};

// Compact label/value rows for the Local transport and air-quality figures.
function localStats(rows) {
  return `<dl class="local-stats">${rows.map(([label, value, note]) => `<div><dt>${esc(label)}${note ? `<small>${esc(note)}</small>` : ""}</dt><dd>${esc(value ?? "Unavailable")}</dd></div>`).join("")}</dl>`;
}
function busCoverage(count, total) {
  const value = (100 * count) / total;
  if (Number.isInteger(value)) return `${value}%`;
  if (value < 0.1) return "<0.1%";
  if (value > 99.9) return ">99.9%";
  return tenth(value);
}

// Scheduled pickups on three actual dates, not a live journey planner.
// Capture borough before asynchronous loading; a visitor can navigate meanwhile.
function busSection(place, postcode = null) {
  const section = document.createElement("section");
  section.className = "bus-access";
  const heading = "<h2>Bus services nearby</h2>";
  const official =
    '<a href="https://www.merseytravel.gov.uk/timetables/" referrerpolicy="no-referrer">Check current timetables</a>';
  const sources = `<a href="${sectionUrl("sources")}">Sources and definitions</a>`;
  const unavailable = () => {
    if (section.isConnected) section.innerHTML = heading + `<p>Bus timetable figures unavailable. ${official}. ${sources}.</p>`;
  };
  const displayBusDistance = (metres) => (metres < 1000 ? `${number(metres)} m` : `${(metres / 1000).toFixed(2)} km`);
  const district = borough.path;
  const code = postcode?.code?.replace(/ /g, "");
  section.innerHTML = heading + '<p class="cap">Loading bus timetables…</p>';
  Promise.all([OL.load("bus-summary"), code ? OL.load(district + "bus-postcodes") : Promise.resolve(null)])
    .then(([summary, shard]) => {
      if (!section.isConnected) return;
      const days = summary.dates;
      const area = summary.places[place.c];
      const rows = code ? shard?.postcodes[code] : null;
      if (code ? !rows || shard.feedVersion !== summary.feed.feed_version || shard.dates.join() !== days.join() : !area) {
        unavailable();
        return;
      }
      const dateLabel = (iso) =>
        new Date(iso + "T00:00:00Z").toLocaleDateString("en-GB", {
          weekday: "long",
          day: "numeric",
          month: "long",
          year: "numeric",
          timeZone: "UTC",
        });
      section.innerHTML =
        heading +
        '<p><label for="bus-day">Scheduled services on</label> <select id="bus-day">' +
        days.map((date, i) => `<option value="${i}">${esc(dateLabel(date))}</option>`).join("") +
        '</select></p><div class="bus-day" aria-live="polite"></div>' +
        `<p class="cap">Timetable snapshot, not live arrivals. Straight-line distances. ${official}. ${sources}.</p>`;
      const render = () => {
        const i = Number($("#bus-day", section).value);
        const panel = $(".bus-day", section);
        if (code) {
          const [stopId, metres, frequent, best] = rows[i];
          const stop = shard.stops[stopId];
          const [, name, indicator, locality, bearing, counts] = stop;
          const descriptor = [name, indicator || bearing, locality].filter(Boolean).map(esc).join(" · ");
          const daytime = counts[i][1];
          panel.innerHTML = `<h3>Nearest stop served that day</h3><p><strong>${displayBusDistance(metres)}</strong> from ${esc(spaced(code))} to ${descriptor}</p>
            <p><strong>${number(daytime)}</strong> scheduled daytime departures (7am to 7pm)</p>
            <p>${best < 0 ? "No served stop within 400 m." : `Up to ${number(best)} daytime departures at a single stop within 400 m.`}</p>
            <p>Nearest stop with 48 or more daytime departures: ${displayBusDistance(frequent)}.</p>
            ${stop[7] ? `<p class="cap">${esc(stop[7])}.</p>` : ""}`;
        } else {
          const [metres, served, frequent] = area.days[i];
          panel.innerHTML = `${localStats([
            ["Typical distance to a bus stop", displayBusDistance(metres)],
            ["Postcodes within 400 m of a bus stop", busCoverage(served, area.postcodes)],
            ["Within 400 m of frequent services", busCoverage(frequent, area.postcodes)],
          ])}<p class="cap">Based on ${number(area.postcodes)} postcodes in this ${place.w === undefined ? "ward" : "area"}.</p>`;
        }
      };
      $("#bus-day", section).addEventListener("change", render);
      render();
    })
    .catch(unavailable);
  return section;
}

// Keep the weekly Housing Benefit and rent-sample comparison optional and distinct from monthly UC.
function lhaRentEvidence(ids, ratePeriod) {
  const details = document.createElement("details");
  details.className = "more lha-rent-evidence";
  details.innerHTML = '<summary>How rent limits compare with local rents</summary><div class="lha-rent-tables"></div>';
  const panel = $(".lha-rent-tables", details);
  let loading = false;
  details.addEventListener("toggle", () => {
    if (!details.open || loading) return;
    loading = true;
    panel.innerHTML = '<p class="cap">Loading local rent evidence…</p>';
    OL.load("lha-rents").then(
      (data) => {
        if (!details.isConnected) return;
        if (data.ratePeriod !== ratePeriod) {
          panel.innerHTML = "<p>Weekly rent comparison unavailable for this rate period.</p>";
          return;
        }
        const pounds = (value) => (value / 100).toLocaleString("en-GB", { style: "currency", currency: "GBP" });
        const labels = ["Shared accommodation", "1 bedroom", "2 bedrooms", "3 bedrooms", "4 bedrooms"];
        const markets = ids.map((id) => {
          const market = data.markets[id];
          if (!market) return "<p>Weekly rent comparison unavailable for this rental market area.</p>";
          const rows = labels.map((label, i) => {
            const band = market.bands[i];
            if (
              !band?.sampleCount ||
              band.p30WeeklyRentPence == null ||
              band.weeklyHousingBenefitPence == null ||
              band.atOrBelow == null
            )
              return [label, "Unavailable", "Unavailable"];
            const gap = band.p30WeeklyRentPence - band.weeklyHousingBenefitPence;
            const difference = gap ? `${pounds(Math.abs(gap))} ${gap > 0 ? "above" : "below"} limit` : "Same as limit";
            return [
              label,
              `<b>${pounds(band.p30WeeklyRentPence)}</b> rent<br>${pounds(band.weeklyHousingBenefitPence)} LHA<small>${difference}</small>`,
              `<b>${tenth((100 * band.atOrBelow) / band.sampleCount)}</b><small>${number(band.atOrBelow)} of ${number(band.sampleCount)} rents</small>`,
            ];
          });
          return `<h3>${esc(market.name)}</h3>${grid(["Accommodation", "Weekly rent / HB LHA", "Rents within limit"], rows)}`;
        });
        panel.innerHTML = `<p>30th-percentile net rent in the sample collected ${data.rentPeriod}, compared with weekly Housing Benefit LHA for ${data.ratePeriod}. This is separate from the monthly Universal Credit table above.</p>
          ${markets.join("")}<p class="cap">These are recorded rents, not currently available listings. The four-bedroom sample covers four-bedroom homes; the LHA limit is also used where more bedrooms are needed.</p>`;
      },
      () => {
        if (details.isConnected) panel.innerHTML = "<p>Weekly rent comparison unavailable.</p>";
        loading = false;
      },
    );
  });
  return details;
}

// Rate bands follow the official rental market boundary, not a borough average.
function lhaSection(place, postcode = null) {
  const section = document.createElement("section");
  section.className = "lha-rates";
  const heading = "<h2>Local Housing Allowance</h2>";
  const official = '<a href="https://lha-direct.voa.gov.uk/">Check an address and eligible bedrooms</a>';
  section.innerHTML = heading + '<p class="cap">Loading rates…</p>';
  OL.load("lha").then(
    (data) => {
      if (!section.isConnected) return;
      const ids = data.areas[place.c] || data.wards[place.c] || [];
      const exact = postcode && ids.length > 1 ? data.mixedPostcodes[postcode.code.replace(/ /g, "")] : null;
      const showIds = exact != null && ids.includes(exact) ? [exact] : ids;
      if (!showIds.length) {
        section.innerHTML = heading + "<p>Rates unavailable. " + official + ".</p>";
        return;
      }
      const categories = ["Shared accommodation", "1 bedroom", "2 bedrooms", "3 bedrooms", "4 bedrooms or more"];
      const rows = categories.map((label, i) => [
        label,
        ...showIds.map((id) =>
          (data.rates[id].monthlyPence[i] / 100).toLocaleString("en-GB", { style: "currency", currency: "GBP" }),
        ),
      ]);
      const scope =
        showIds.length > 1
          ? `This ${place.w === undefined ? "ward" : "area"} spans two rental market areas. Search a full postcode to see its rental market area. `
          : "";
      section.innerHTML =
        heading +
        `<p>${scope}Monthly Universal Credit rates for ${data.period}.</p>` +
        grid(["Accommodation", ...showIds.map((id) => esc(data.rates[id].name))], rows) +
        `<p class="cap">For eligible private renters; these are rent limits, not market rents or payment estimates. ${official}.</p>`;
      section.append(lhaRentEvidence(showIds, data.period));
    },
    () => {
      if (section.isConnected) section.innerHTML = heading + "<p>Rates unavailable. " + official + ".</p>";
    },
  );
  return section;
}

// Income is for the existing wider neighbourhood, while affordability ratios are borough-wide ONS estimates.
function affordabilitySection(place, msoa = null) {
  const section = document.createElement("section");
  section.className = "housing-affordability";
  const heading = msoa ? "<h2>Household income and housing affordability</h2>" : "<h2>Housing affordability</h2>";
  const sourcesLink = `<a href="${sectionUrl("sources", "", place)}">Source: Office for National Statistics</a>.`;
  section.innerHTML = heading + '<p class="cap">Loading figures…</p>';
  OL.load("affordability").then(
    (data) => {
      if (!section.isConnected) return;
      const ratio = data.boroughs[place.name];
      const purchasePeriod = data.source.purchase.period;
      const rentalPeriod = data.source.rental.period;
      const samePeriod = purchasePeriod === rentalPeriod;
      const wider = msoa && data.income[msoa[0]];
      const labels = [
        "Total household income before deductions",
        "Disposable household income",
        "Disposable income before housing costs (equivalised)",
        "Disposable income after housing costs (equivalised)",
      ];
      const income =
        wider && wider.name === msoa[1]
          ? `<h3>Wider neighbourhood: ${esc(msoaDisplayName(msoa))}</h3>
            <p class="cap">${esc(data.source.income.period)}</p>
            <p>Mean annual disposable household income after housing costs: <strong>${money(wider.measures[3][0])}</strong> (adjusted for household size).</p>
            <details class="more"><summary>All household income estimates and confidence intervals</summary><div class="wide">${grid(
              ["Annual household income", "Mean", "95% confidence interval"],
              wider.measures.map(([n, l, u], i) => [labels[i], money(n), `${money(l)}–${money(u)}`]),
            )}</div></details>`
          : msoa
            ? "<p>Wider neighbourhood income estimate unavailable.</p>"
            : "";
      section.innerHTML =
        heading +
        income +
        (ratio
          ? `<h3>Housing affordability across ${esc(place.name)}</h3><p class="cap">${samePeriod ? esc(purchasePeriod) + " · " : ""}Borough-wide estimates</p>
            ${grid(
              ["Measure", "Ratio"],
              [
                [
                  `Median sold price / median disposable household income before housing costs (equivalised)${samePeriod ? "" : ` (${esc(purchasePeriod)})`}`,
                  `${(ratio.purchaseHundredths / 100).toFixed(2)}×`,
                ],
                [
                  `Mean private rent / median gross income of private-renting households${samePeriod ? "" : ` (${esc(rentalPeriod)})`}`,
                  `${(ratio.rentTenthsPercent / 10).toFixed(1)}%`,
                ],
              ],
            )}<p class="src">${sourcesLink}</p>`
          : `<p>Borough affordability figures unavailable.</p><p class="src">${sourcesLink}</p>`);
    },
    () => {
      if (section.isConnected) section.innerHTML = heading + `<p>Figures unavailable. ${sourcesLink}</p>`;
    },
  );
  return section;
}

// The published annual EPC statistics describe assessed dwellings, not individual streets or wards.
const epcBand = (score) =>
  score >= 92 ? "A" : score >= 81 ? "B" : score >= 69 ? "C" : score >= 55 ? "D" : score >= 39 ? "E" : score >= 21 ? "F" : "G";
function epcSection(place, area = null) {
  const section = document.createElement("section");
  section.className = "home-epc";
  const heading = "<h2>Home energy efficiency (EPC)</h2>";
  const sourceLink = `<a href="${sectionUrl("sources", "", place)}">Source: Ministry of Housing, Communities and Local Government</a>.`;
  section.innerHTML = heading + '<p class="cap">Loading figures…</p>';
  OL.load("epc").then(
    (data) => {
      if (!section.isConnected) return;
      const row = (name, values) =>
        values
          ? [esc(name), `${number(values[0])} (band ${epcBand(values[0])})`, `${(values[1] / 100).toFixed(2)}%`]
          : [esc(name), "Not available", "Not available"];
      section.innerHTML =
        heading +
        `<p class="cap">Dwellings with valid EPCs only · ${esc(data.source.period)}</p>${grid(
          ["Geography", "Median EPC", "Rated C or better"],
          [
            ...(area ? [row(areaName(area), data.areas[area.c])] : []),
            row(place.name, data.boroughs[place.name]),
            row("England", data.boroughs.England),
          ],
        )}<p class="src">${sourceLink}</p>`;
    },
    () => {
      if (section.isConnected) section.innerHTML = heading + `<p>Figures unavailable. ${sourceLink}</p>`;
    },
  );
  return section;
}

// Two plain sentences: the age group that stands out most, and what homes sell for.
function summary(place) {
  const here = place.w === undefined ? "in this ward" : "in this area";
  const words = ["under 15", "aged 15 to 24", "aged 25 to 44", "aged 45 to 64", "65 or over"];
  const { aged } = facts.city;
  const ratio = (i) => place.x.aged[i] / aged[i];
  const most = words.map((_, i) => i).sort((a, b) => ratio(b) - ratio(a))[0];
  const people =
    ratio(most) >= 1.25
      ? `${place.x.aged[most]}% of people ${here} are ${words[most]}, compared with ${aged[most]}% across ${borough.name}.`
      : `People ${here} are a similar mix of ages to ${borough.name} as a whole.`;
  if (place.w === undefined) return people; // a ward's price is in "What is it like to live in?"
  const [v, sales] = place.sold;
  if (v === null) return `${people} No standard sales were recorded.`;
  return `${people} The area median was ${pounds(v)} across ${number(sales)} standard ${sales === 1 ? "sale" : "sales"}.`;
}

const partTabs = () =>
  `<div class="w tabs" role="tablist" aria-label="Figures">${Object.entries(PARTS)
    .map(([p, [name]]) => `<button role="tab" id="tab-${p}" data-part="${p}" aria-controls="part">${name}</button>`)
    .join("")}</div>`;
// Left and right arrows move between the tabs, as people using a keyboard expect.
function bindTabs(open) {
  const tabs = [...main.querySelectorAll("[role=tab]")];
  tabs.forEach((b, i) => {
    b.addEventListener("click", () => open(b.dataset.part));
    b.addEventListener("keydown", (e) => {
      const next = {
        ArrowRight: i + 1,
        ArrowLeft: i - 1,
        Home: 0,
        End: tabs.length - 1,
      }[e.key];
      if (next === undefined) return;
      e.preventDefault();
      const to = tabs[(next + tabs.length) % tabs.length];
      open(to.dataset.part);
      to.focus();
    });
  });
}
function markTab(part) {
  main.querySelectorAll("[role=tab]").forEach((b) => {
    b.setAttribute("aria-selected", b.dataset.part === part);
    b.tabIndex = b.dataset.part === part ? 0 : -1;
  });
  $("#part").setAttribute("aria-labelledby", `tab-${part}`);
}

const HOUSEHOLD_ROWS = [
  ["olderAlone", "households", "One person aged 66 or over living alone"],
  ["lone", "households", "Lone-parent family, including adult children"],
  ["loneKids", "households", "Lone-parent family with dependent children"],
  ["children", "households", "Households with dependent children"],
  ["spare", "bedsBase", "At least one spare bedroom"],
];
const HISTORY_ROWS = [
  ["noCar", "carsBase", "No car or van"],
  ["twoCars", "carsBase", "Two or more cars or vans"],
  ["owned", "tenureBase", "Owned outright or with a mortgage"],
  ["social", "tenureBase", "Social rented"],
  ["landlord", "tenureBase", "Rented from a private landlord or letting agency"],
];
const GENERAL_HEALTH_ROWS = [
  ["healthVeryGood", "healthBase", "Very good"],
  ["healthGood", "healthBase", "Good"],
  ["healthFair", "healthBase", "Fair"],
  ["healthBad", "healthBase", "Bad"],
  ["healthVeryBad", "healthBase", "Very bad"],
];
const HEALTH_ROWS = [
  ["disabled", "people", "Disabled under the Equality Act"],
  ["carers", "overFive", "Providing unpaid care (aged 5 and over)"],
];
const healthPercentages = (names, figures) =>
  `<div class="wide census-table">${grid(
    ["Response", ...names],
    GENERAL_HEALTH_ROWS.map(([key, , title]) => [title, ...figures.map((x) => tenth(x[key]))]),
  )}</div>`;
const FAITH_ROWS = [
  "Christian",
  "Muslim",
  "Buddhist",
  "Hindu",
  "Jewish",
  "Sikh",
  "Other religion",
  "No religion",
  "Not answered",
].map((k) => [k, "religionBase", k]);
function censusCell(count, total, format = tenth) {
  if (!total) return "No base";
  return `<b>${format((100 * count) / total)}</b><small>${number(count)} of ${number(total)}</small>`;
}
const censusTable = (names, places, rows) =>
  `<div class="wide census-table">${grid(
    ["", ...names],
    rows.map(([key, base, title]) => [
      title,
      ...places.map((d) => censusCell(d[key], d[base], base === "religionBase" ? religionShare : tenth)),
    ]),
  )}</div>`;
function censusDetails(x) {
  const table = (rows) => censusTable(["Here", borough.name], [x.census, facts.city.census], rows);
  return `<details class="more"><summary>Families, spare bedrooms and cars</summary>${table([...HOUSEHOLD_ROWS, ...HISTORY_ROWS])}
 <p class="cap">Shares of households. A spare bedroom means one more than the Census bedroom standard requires. Categories overlap.</p></details>
 <details class="more"><summary>General health</summary>
 <p class="cap">How residents rated their health in Census 2021.</p>${table(GENERAL_HEALTH_ROWS)}</details>
 <details class="more"><summary>Disability and unpaid care</summary>${table(HEALTH_ROWS)}</details>
 <details class="more"><summary>Religion</summary>${table(FAITH_ROWS)}</details>`;
}
