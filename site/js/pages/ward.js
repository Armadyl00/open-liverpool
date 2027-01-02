/* A council ward and the small areas inside it. */
function ward(code, params) {
  const w = core.wards.find((x) => x.c === code);
  if (!w) return missing();
  const keys = [...TOPICS, ...CENSUS].filter(
    (k) => ["old", "crimeRate"].includes(k) || AREA_ONLY.includes(k) || (MEASURES[k].value && get(w, k) !== null),
  );
  let key = keys.includes(params.get("show")) ? params.get("show") : keys[0];
  const inside = areasOf(w);
  const schools = inspectedSchools().filter((s) => core.wards[s.w] === w);
  const showSchools = schools.length || params.get("show") === "schools";
  // Schools are listed in the Local part, but have no figure to map for a ward.
  let part = partOf(params.get("show")) || partOf(key);
  if (partOf(key) !== part) key = PARTS[part][1].find((k) => keys.includes(k));
  const shared = about.names
    .filter((name) => name.wards?.includes(core.wards.indexOf(w)))
    .map((name) => `. Part of <a href="${nameUrl(name)}">${esc(name.n)}</a>`)
    .join("");
  const option = (k) => `<option value="${k}"${k === key ? " selected" : ""}>${MEASURES[k].name}</option>`;
  header("ward", w.n);
  main.innerHTML = `<div class="home ward"><div class="side"><h1 tabindex="-1">${esc(w.n)}</h1>
      <p class="mute">Council ward in ${borough.name}, about ${number(Math.round(w.v[0] / 100) * 100)} people in 2021${shared}</p><p class="lead">${summary(w)}</p>
      <p class="save-action"><button type="button" class="save-place" aria-pressed="false">Save ward</button><span class="saved-status" role="status"></span></p>
      <div class="show"><label for="show">Colour the map by</label> <select id="show">${keys.map(option).join("")}</select>
        <div class="legend"></div></div></div>
      <div class="map" role="region" aria-label="Map of ${esc(w.n)}. The list below gives the same figures."></div></div>
    <div class="w">${likeToLive(w.about, `The outline is the council ward. The areas listed below can cross its boundary.`)}</div>
    ${partTabs()}
    <div id="part" role="tabpanel" tabindex="-1" class="w"><div class="charted"></div><div class="figures"></div><div class="extra"></div></div>
    <div class="w"><section><h2 class="sub"></h2><p class="sentence"></p><details class="estimate-details" hidden><summary>Estimate details</summary><p class="cap"></p><p class="src"><a href="${sectionUrl("sources")}">Sources and definitions</a></p></details><div class="inside"></div></section>
      <p><a href="${sectionUrl("census", "left=" + w.c + "&right=" + borough.name)}">Compare ${esc(w.n)} with another ward or council area</a></p><div class="council"></div>
      <section><p class="cap">Health and more: the council’s <a href="${borough.profiles}">ward profiles</a>.</p></section></div>`;

  savePlaceButton($(".save-place"), w, "ward");
  function openPart() {
    markTab(part);
    $(".charted").innerHTML = CHARTS_OF[part]?.(w) || "";
    if (part === "people") {
      const years = (sex) => {
        const value = facts.city.life[sex];
        return value ? `${value[0].toFixed(1)} years (95% confidence interval: ${lifeInterval(value)})` : "No reliable figure";
      };
      $(".charted").insertAdjacentHTML(
        "beforeend",
        `<section class="ward-life"><h2>Life expectancy in ${borough.name}</h2>
        <p>At birth, 2019 to 2023. These figures cover the whole borough. The ONS neighbourhood boundaries differ from ward boundaries.</p>
        <p>Male: ${years("male")}<br>Female: ${years("female")}</p></section>`,
      );
    }
    const rows = keys.filter((k) => partOf(k) === part && !CHARTED.includes(k));
    $(".figures").innerHTML = wardFigures(w, rows) + (part === "homes" ? wardPricesByType(w) : "");
    const schoolDetails = part === "local" && schools.length ? `<section>${schoolMeals(schools)}</section>` : "";
    $(".extra").innerHTML =
      part === "local"
        ? `${showSchools ? schoolDetails + ofsted(schools) : ""}
          <p class="actions"><a href="${foodUrl(w)}">Food hygiene ratings in ${esc(w.n)}</a></p>`
        : part === "homes"
          ? homeChecks(w.at)
          : "";
    if (part === "local") $(".extra").prepend(busSection(w));
    if (part === "homes") $(".extra").append(lhaSection(w), affordabilitySection(w.at));
  }
  // On phones the key goes under the map, as on the city map.
  if (innerWidth <= 760) {
    $(".legend").classList.add("maplegend");
    $(".ward").append($(".legend"));
  }

  const view = { kind: "area", ring: w };
  const m = addMap($(".ward .map"), view, {
    box: () => w.box,
    pad: [30, 30],
    max: 16,
  });
  addStreets(m);
  pickable(
    m,
    () => core.areas,
    (a) => go(placeUrl(a, key)),
  );

  function sentence() {
    if (AREA_ONLY.includes(key)) return rangeSentence(w, key);
    if (key === "old") {
      const c = w.x.ageCoverage;
      const missing = c.suppressed || c.unknownSuppressed ? " Some age counts are suppressed." : "";
      return w.x.old === null
        ? "The pre-1900 share is suppressed."
        : `An estimated ${show(key, w.x.old)} of homes with a recorded age were built before 1900. ${borough.name}: ${show(key, cityGet(key))}.${missing}`;
    }
    const v = show(key, get(w, key));
    const city = show(key, cityGet(key));
    const SENTENCES = {
      young: `${v} of people are aged 15 to 24, compared with ${city} across ${borough.name}.`,
      older: `${v} of people are aged 65 or over, compared with ${city} across ${borough.name}.`,
      crimes: `${v} crimes mapped to this ward. Police assigned ${city} crimes to ${borough.name} over the same period (${WHEN.crimes}). Anonymised map points can cross borough boundaries.`,
      crimeRate: `${v} crimes per 1,000 residents: ${number(w.x.crimes)} crimes mapped to this ward (${WHEN.crimes}), ${crimePopulation(w.x)} residents in mid-${facts.city.residentsYear}. Across ${borough.name}, police assigned ${number(facts.city.crimes)} crimes, or ${city} per 1,000 residents. Anonymised map points can cross borough boundaries.`,
      price: `A typical home sold for ${v}, compared with ${city} across ${borough.name}, from ${WHEN.sales}.`,
      resale: `${homesResold(resold(w.x)[1])} sold in ${RESALES[resaleSpan].from} and again in ${RESALES[resaleSpan].to} typically sold for ${riseWords(resold(w.x)[0])}. Across ${borough.name} it was ${riseWords(cityGet(key))}. Inflation over that time was ${RESALES[resaleSpan].inflation}%.`,
      btl: `${v} of homes sold were bought by landlords or companies, or were repossessed, compared with ${city} across ${borough.name}.`,
      giga: `${v} of homes could get gigabit broadband, compared with ${city} across ${borough.name}.`,
      flood: `${number(w.x.flood)} addresses are at medium or high risk of flooding. That is ${v} per postcode with data, compared with ${city} across ${borough.name}. ${MEASURES.flood.explain}`,
      claims: `${show("claims", w.x.claims)} · ${number(w.x.claimants)} people were claiming in ${WHEN.claims}. ${borough.name}: ${show("claims", facts.city.claims)}. Not the unemployment rate.`,
      crime: `Police closed ${v} of crimes recorded from ${WHEN.outcomes} without identifying a suspect, compared with ${city} across ${borough.name}.`,
      stops: `${v} of the ${city} stop and searches in ${borough.name} in a year.${w.x.stops === null ? "" : ` ${w.x.stops}% ended with no further action, compared with ${facts.city.stops}% across ${borough.name}.`}`,
      take: `${v} of ${borough.name}’s ${city} takeaways.`,
      hurt: `Police recorded ${v} people hurt on the roads in or on the edge of this ward from ${roadYears()}. ${number(w.x.hurtBadly)} were killed or seriously hurt.`,
      market: `The nearest supermarket is typically ${v} away in a straight line, compared with ${city} across ${borough.name}.`,
      ...Object.fromEntries(
        SERVICES.map((k) => [
          k,
          `The nearest ${SERVICE_WORDS[k][1]} is typically ${v} away in a straight line, compared with ${city} across ${borough.name}.`,
        ]),
      ),
      bets: `${v} of the ${city} betting shop addresses on ${borough.name}’s register.`,
    };
    if (SENTENCES[key]) return SENTENCES[key];
    return `${inHundred(get(w, key), true)} homes ${MEASURES[key].house}, compared with ${Math.round(cityGet(key))} in 100 across ${borough.name}.`;
  }
  function list() {
    const partly = (a) => (isPartly(w, a) ? " <small>partly in this ward</small>" : "");
    if (WARD_TABLES[key]) {
      const links = inside
        .map((a) => `<li><a href="${key === "resale" ? placeUrl(a, key) : areaUrl(a)}">${esc(areaName(a))}</a>${partly(a)}</li>`)
        .sort();
      return `${WARD_TABLES[key](w)}<p class="src">${source(key)}</p>
        <div class="names"><h2>Small areas in ${esc(w.n)}</h2><ul>${links.join("")}</ul></div>`;
    }
    const top = COUNTED.includes(key) ? Math.max(...inside.map((a) => get(a, key)), 0.1) : 100;
    const order = (a) => (get(a, key) === null ? -Infinity : (key === "decile" ? -1 : 1) * get(a, key));
    const figure = (v) =>
      v === null || key === "decile" ? `<span>${show(key, v)}</span>` : bar((v / top) * 80, OL.COLOURS.bands[2], show(key, v));
    const row = (a) => `<li><span><a href="${placeUrl(a, key)}">${esc(a.n)}</a>${partly(a)}</span>${figure(get(a, key))}</li>`;
    const rank = `<ol class="rank">${[...inside]
      .sort((a, b) => order(b) - order(a))
      .map(row)
      .join("")}</ol>`;
    return key === "price" ? `${newBuilds(w.x)}${rank}` : rank;
  }
  function fill() {
    view.fine = !MEASURES[key].ward;
    view.colour = colour(key);
    m.layer.redraw();
    $(".legend").innerHTML = legend(key);
    const description = $(".sentence");
    description.textContent = sentence();
    const estimate = $(".estimate-details");
    const note = wardEstimateDetails(w, key);
    estimate.hidden = !note;
    estimate.open = false;
    $(".cap", estimate).textContent = note || "";
    if (key === "claims") {
      const link = document.createElement("a");
      link.href = sectionUrl("sources");
      link.textContent = "Sources and definitions";
      description.append(" ", link, ".");
    }
    if (key === "flood") {
      const coverage = document.createElement("span");
      description.append(" ", coverage);
      showFloodCoverage(coverage, w.at, ([, , ward]) => ward === w);
    }
    $(".sub").textContent = `${MEASURES[key].name} in ${w.n}`;
    $(".inside").innerHTML = list();
  }
  $("#show").addEventListener("change", (e) => {
    key = e.target.value;
    part = partOf(key);
    openPart();
    fill();
    remember();
  });
  const remember = () => history.replaceState(history.state, "", placeUrl(w, key));
  bindTabs((p) => {
    part = p;
    openPart();
    const next = PARTS[p][1].find((k) => keys.includes(k));
    if (!next) return;
    $("#show").value = key = next;
    fill();
    remember();
  });
  openPart();
  fill();
  council($(".council"), w);
  return `${w.about.ask} | Open Liverpool`;
}

function wardPricesByType(w) {
  const result = ([price, count]) =>
    count ? `${pounds(price)} (${number(count)} ${count === 1 ? "sale" : "sales"})` : "No sales";
  const kinds = { T: "Terraced", S: "Semi-detached", D: "Detached", F: "Flats" };
  const rows = Object.entries(kinds).map(([kind, label]) => [label, result(w.sold[4][kind]), result(core.citySold[4][kind])]);
  return `<section><h2>Median sold prices by property type</h2>${grid(["Property type", "This ward", borough.name], rows)}</section>`;
}

// The answer to "What is it like to live in?", written by pipeline/about.py.
const likeToLive = (told, edges) => `<section class="like"><h2>${esc(told.ask)}</h2>
  ${told.say.map((line) => `<p>${esc(line)}</p>`).join("")}
  <p>Figures can’t tell you how friendly or quiet a place is, and streets close together can be very different. Search for a street to see its own area.</p>
  <p class="cap">${edges} ${about.dates}</p></section>`;

// Every small area with homes in the ward. Those split between wards are marked wherever they are listed.
const areasOf = (w) => w.x.areas.map(([i]) => core.areas[i]);
const isPartly = (w, a) => w.x.areas.some(([i, partly]) => partly && core.areas[i] === a);

// The lowest and highest published figure among the ward’s small areas. They are never added up or averaged.
function rangeOf(w, key) {
  const values = areasOf(w)
    .map((a) => get(a, key))
    .filter((v) => !["electricity", "gas"].includes(key) || v !== null);
  if (!values.length) return show(key, null);
  const low = Math.min(...values);
  const high = Math.max(...values);
  const [first, last] = [low, high].map((v) => show(key, v));
  return first === last ? first : `${first} to ${key === "decile" ? last.toLowerCase() : last}`;
}
const areaCount = (w) => `${w.x.areas.length} small area${w.x.areas.length === 1 ? "" : "s"}`;
const wardFuelRate = (w) => (w.x.fuelEstimate ? Math.round((100 * w.x.fuelEstimate.poor) / w.x.fuelEstimate.households) : null);
const wardFuelSplit = (w) =>
  w.x.fuelEstimate ? Math.round((100 * w.x.fuelEstimate.splitHouseholds) / w.x.fuelEstimate.households) : null;
function wardEstimateDetails(w, key) {
  if (key === "old") {
    const c = w.x.ageCoverage;
    const unknown = c.unknownSuppressed && !c.unknown ? "suppressed" : number(Math.round(c.unknown));
    const missing = c.pre1900Suppressed && w.x.old !== null ? " Some pre-1900 counts are suppressed." : "";
    return `Estimated from published counts allocated by household share: about ${number(Math.round(c.known))} known age and ${unknown} unknown age.${c.suppressed || c.unknownSuppressed ? " Suppressed counts are excluded." : ""}${missing}`;
  }
  if (key === "fuel" && w.x.fuelEstimate) {
    const split = wardFuelSplit(w);
    const coverage = w.x.fuelEstimate.splitHouseholds
      ? `About ${split}% of the estimated household count comes from small areas assigned to more than one ward.`
      : "No contributing small area is split between wards in the ONS lookup.";
    return `This is an OpenLiverpool ward estimate, not official ward data. The published small-area counts are allocated using 2021 Census household shares, assuming similar fuel poverty rates and household growth within each split area. ${coverage}`;
  }
  return null;
}
function rangeSentence(w, key) {
  const range = rangeOf(w, key);
  if (key === "fuel" && w.x.fuelEstimate)
    return `About ${wardFuelRate(w)}% of households in fuel poverty (OpenLiverpool ward estimate, 2024). ${borough.name}: ${show(key, cityGet(key))}. Small-area range: ${range}.`;
  if (key === "decile") {
    const subject =
      w.x.areas.length === 1 ? "The neighbourhood with homes in this ward has" : "Neighbourhoods with homes in this ward have";
    return `${subject} ${range.toLowerCase()} deprivation compared with the rest of England.`;
  }
  const city = show(key, cityGet(key));
  const SAY = {
    tax: `Estimated average council tax bills before discounts: ${range} a year. Across ${borough.name} it is ${city}.`,
    fires: `Outdoor fires recorded as deliberate from April 2023 to March 2026: ${range}${w.x.areas.length === 1 ? "" : " in each area"}. ${borough.name} had ${city}.`,
    electricity: `Typical annual electricity use per consuming domestic meter, reporting year ${WHEN.electricityYear}: ${range}. Across ${borough.name} it was ${city}.`,
    gas: `Typical annual gas use per consuming domestic meter in the year to ${WHEN.gasPeriodEnd}: ${range}. Across ${borough.name} it was ${city}.`,
    fuel: `Homes in fuel poverty in 2024: ${range}. Across ${borough.name} it was ${city}.`,
  };
  const listed = w.x.areas.length === 1 ? "The one small area" : `The ${areaCount(w)}`;
  const published = ["electricity", "gas"].includes(key)
    ? areasOf(w).filter((a) => get(a, key) !== null).length
    : w.x.areas.length;
  const coverage =
    published < w.x.areas.length ? ` Published figures are available for ${published} of ${w.x.areas.length} areas.` : "";
  return `${SAY[key]}${coverage} ${listed} below ${w.x.areas.length === 1 ? "has" : "have"} homes in this ward.`;
}

// Some of the ward’s figures beside those for ${borough.name}.
const rateName = () => `Crimes per 1,000 residents in mid-${facts.city.residentsYear}`;
function wardFigures(w, keys) {
  const each = (key) => `${(cityGet(key) / core.wards.length).toFixed(1)} a ward`;
  const row = (key) => {
    if (key === "fuel" && w.x.fuelEstimate)
      return [
        `${MEASURES[key].name}<small>Ward estimate, 2024</small>`,
        `<b>About ${wardFuelRate(w)}%</b> <small class="figure-note">Small-area range: ${rangeOf(w, key)}</small>`,
        show(key, cityGet(key)),
      ];
    if (AREA_ONLY.includes(key)) {
      const city = {
        decile: `${mostDeprived()} of ${core.areas.length} areas are very high`,
        fires: `${(facts.city.fires / core.areas.length).toFixed(1)} an area`,
      };
      const published = ["electricity", "gas"].includes(key)
        ? areasOf(w).filter((a) => get(a, key) !== null).length
        : w.x.areas.length;
      const coverage =
        published < w.x.areas.length
          ? `Published for ${published} of ${areaCount(w)}`
          : `${w.x.areas.length === 1 ? "In" : "Across"} ${areaCount(w)}`;
      return [
        `${MEASURES[key].name}<small>${coverage}</small>`,
        `<b>${rangeOf(w, key)}</b>`,
        city[key] || show(key, cityGet(key)),
      ];
    }
    if (key === "stops")
      return [MEASURES[key].name, `<b>${show(key, get(w, key))}</b>`, `${number(typicalStops())} in a typical ward`];
    if (key === "hurt")
      return [MEASURES[key].name, `<b>${show(key, get(w, key))}</b>`, `${number(typicalHurt(core.wards))} in a typical ward`];
    const counted = ["take", "bets"].includes(key);
    const note = {
      crime: WHEN.outcomes,
      old: "Ward estimate",
      flood: "Per postcode with data",
    }[key];
    const name = MEASURES[key].name + (note ? `<small>${note}</small>` : "");
    return [name, `<b>${show(key, get(w, key))}</b>`, counted ? each(key) : show(key, cityGet(key))];
  };
  const rows = keys.map(row);
  if (keys.includes("crime") && w.about.rate != null) {
    rows.unshift([
      rateName(),
      `<b>${number(w.about.rate)}</b> <small class="figure-note">${number(w.x.residents)} residents</small>`,
      `${number(about.city)} <small class="figure-note">${number(facts.city.residents)} residents</small>`,
    ]);
  }
  return rows.length ? grid(["", "Here", borough.name], rows) : "";
}
