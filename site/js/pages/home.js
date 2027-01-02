/* A whole borough, one topic at a time. */
function home(params) {
  const asked = params.get("show") === "bank" ? "banks" : params.get("show"); // the distance is only on street and ward pages
  let key = CITY_TOPICS.includes(asked) ? asked : "price";
  const only = readFilters(params.get("only"));
  const button = (k) => `<button data-key="${k}">${topicName(k)}</button>`;
  header("home", "");
  main.innerHTML = `<div class="home"><div class="side">${boroughs()}
      <div class="topics">
        <div class="tabs">${GROUPS.map(([g]) => `<button data-group="${g}">${g}</button>`).join("")}</div>
        ${GROUPS.map(([g, keys]) => `<section data-in="${g}"><h2>${g}</h2><div>${keys.map(button).join("")}</div></section>`).join("")}</div></div>
    <div class="stage"><div class="finding" aria-live="polite"><h1 tabindex="-1" class="headline"></h1><p class="explain"></p></div>
      <div class="pick periods" role="group" aria-label="Years to compare" hidden>${Object.entries(RESALES)
        .map(([span, { label }]) => `<button data-span="${span}">${label}</button>`)
        .join("")}</div>
      ${finderHtml()}<div class="mapkey"></div>
      <div class="map" role="region" aria-label="Map of ${borough.name}. The lists below give the highest and lowest areas."></div></div></div>
    <div class="w facts"></div>`;

  const plainMap = () => "#e3e7e4";
  const view = { kind: "city", fine: true, colour: plainMap, namesOnTop: true };
  const mapElement = $(".home .map");
  const m = addMap(mapElement, view, { box: () => core.box, pad: [14, 14] });
  const legendBox = $(".mapkey");
  // WebKit can report a tap's click as a mouse event. Remember the input that started it.
  let touchInput = false;
  mapElement.addEventListener("pointerdown", (e) => (touchInput = e.pointerType === "touch"), true);
  mapElement.addEventListener("touchstart", () => (touchInput = true), { passive: true });
  const tapped = ({ originalEvent }) => touchInput || originalEvent.pointerType === "touch";
  m.map.on("zoomend", () => {
    if (m.map.getZoom() >= OL.STREETS_FROM) addStreets(m);
  });
  const dots = {
    banks: bankDots(),
    schools: schoolDots(),
    sewage: overflowDots(),
    gps: gpDots(),
    stations: stationDots(),
    ofsted: ofstedDots(),
  };
  // On a phone a tap shows the figure first, with a button for the page.
  let ring, preview;
  const closeCard = () => {
    preview?.remove();
    ring?.remove();
    preview = ring = null;
  };
  function card(html, url, page) {
    closeCard();
    preview = document.createElement("div");
    preview.className = "mapcard";
    preview.innerHTML = `<button class="shut" aria-label="Close">×</button>${html}${url ? `<a class="btn" href="${esc(url)}">Open ${page}</a>` : ""}`;
    mapElement.after(preview); // outside the map, so a quick second tap doesn't zoom it
    $(".shut", preview).addEventListener("click", closeCard);
    preview.scrollIntoView({ block: "nearest", inline: "nearest" });
  }
  function placeCard(place) {
    const { ward, city } = MEASURES[key];
    const whole = city ? `${TOTALS.includes(key) ? "All of " : ""}${borough.name}: ${show(key, city())}` : "";
    const html = `<h2>${esc(ward ? place.n : areaName(place))}</h2>
      <p><b>${show(key, get(place, key))}</b> ${whole}</p>
      ${CRIME_MEASURES.includes(key) ? `<p>${number(place.x.crimes)} recorded crimes · ${show("crimeRate", get(place, "crimeRate"))} per 1,000 residents · ${crimePopulation(place.x)} residents in mid-${facts.city.residentsYear}.</p><p class="cap">${WHEN.crimes}</p>` : ""}`;
    card(html, placeUrl(place, key), ward ? "ward" : "area");
    const shape = place.rings.map((r) => r.map(([x, y]) => OL.toLatLng(x, y)));
    ring = L.polygon(shape, { color: "#22282c", weight: 3, fill: false, interactive: false }).addTo(m.map);
  }
  function bindDots(layer) {
    layer.eachLayer((dot) =>
      dot.on("click", (e) => {
        if (tapped(e)) {
          L.DomEvent.stopPropagation(e);
          dot.closeTooltip();
          card(`<p>${dot.getTooltip().getContent()}</p>`, ...(dot.page || []));
        } else if (dot.page) {
          L.DomEvent.stopPropagation(e);
          go(dot.page[0]);
        }
      }),
    );
    return layer;
  }
  Object.values(dots).forEach(bindDots);
  m.map.on("click", closeCard);
  pickable(
    m,
    () => (dots[key] ? [] : MEASURES[key].ward ? core.wards : core.areas),
    (place, e) => (tapped(e) ? placeCard(place) : go(placeUrl(place, key))),
    (place) =>
      `${esc(MEASURES[key].ward ? place.n : areaName(place))} <b>${show(key, get(place, key))}${key === "crimeRate" ? " per 1,000 residents" : ""}</b>`,
  );

  const marks = {
    market: placeMarks(facts.markets),
    hurt: roadMarks(),
    ...Object.fromEntries(CITY_SERVICES.map((k) => [k, placeMarks(facts.services[k])])),
  }; // drawn over a coloured map, rather than in place of it

  const filterable = () => !dots[key] && !MEASURES[key].ward;
  function fill() {
    closeCard();
    main.querySelectorAll("[data-key]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.key === key));
    const [group] = GROUPS.find(([, keys]) => keys.includes(key));
    main.querySelectorAll("[data-group]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.group === group));
    main.querySelectorAll("[data-in]").forEach((s) => s.classList.toggle("on", s.dataset.in === group));
    view.fine = !MEASURES[key].ward;
    const filtered = only.size && filterable();
    const shade = colour(key);
    view.colour = dots[key] ? plainMap : filtered ? (a) => (fits(only, a) ? shade(a) : LEFT_OUT) : shade;
    view.outlined = filtered ? (a) => fits(only, a) : null;
    $(".finder").hidden = !filterable();
    Object.values(dots).forEach((d) => d.remove());
    dots[key]?.addTo(m.map);
    Object.values(marks).forEach((d) => d.remove());
    marks[key]?.addTo(m.map);
    legendBox.innerHTML = scaleKey(key, MARKED[key]);
    m.layer.redraw();
    $(".periods").hidden = key !== "resale";
    main.querySelectorAll("[data-span]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.span === resaleSpan));
    $(".headline").textContent = HEADLINES[key]();
    $(".explain").textContent = EXPLAINS[key]?.() || MEASURES[key].explain || "";
    const lists = (LISTS[key] || highAndLow)(key);
    $(".facts").innerHTML = `${lists && !filtered ? `<div class="top"><div class="lists">${lists}</div></div>` : ""}
      <section class="chart">${CHARTS[key]()}<p class="src">${source(key)}</p></section>`;
    if ($(".top")) everyPlace($(".top"), key);
    if (key === "take") {
      $(".explain").insertAdjacentHTML("beforeend", ` <a href="${foodUrl()}">Search food hygiene ratings</a>`);
      ratingList($(".facts"));
    }
    if (key === "flood") $(".explain").insertAdjacentHTML("beforeend", ` ${FLOOD_LINK}`);
    if (key === "ofsted")
      ofstedFinder($(".chart"), (kind) => {
        dots.ofsted.remove();
        closeCard();
        dots.ofsted = bindDots(ofstedDots(kind)).addTo(m.map);
      });
    if (key === "gps") gpList($(".facts"));
    if (["price", "electricity", "gas"].includes(key)) $(".facts").append(epcSection(borough));
    if (key === "price") $(".facts").append(affordabilitySection(borough));
    if (filtered) matchList($(".facts"), key, only); // in place of the lists for the whole borough
    bindTrends($(".facts"));
    main.querySelectorAll(".facts .chart .grid").forEach(shorten);
  }
  const pick = (k) => {
    key = k;
    fill();
    remember();
    document.title = `${topicName(key)} in ${borough.name} | Open Liverpool`;
  };
  function chosen() {
    const filters = filterable() && writeFilters(only);
    return filters ? `&only=${filters}` : "";
  }
  function remember() {
    const query = chosen();
    history.replaceState(history.state, "", topicUrl(key) + query);
    linkBoroughs(query);
  }
  // Changing borough keeps the topic and the filters.
  function linkBoroughs(query) {
    main.querySelectorAll(".boroughs a").forEach((a, i) => (a.href = topicUrl(key, EVERYWHERE[i]) + query));
  }
  finder($(".finder"), only, () => {
    fill();
    remember();
  });
  main.querySelectorAll("[data-key]").forEach((b) => b.addEventListener("click", () => pick(b.dataset.key)));
  main.querySelectorAll("[data-span]").forEach((b) =>
    b.addEventListener("click", () => {
      resaleSpan = b.dataset.span;
      fill();
      remember();
    }),
  );
  // On phones the groups are tabs, and each opens on its first topic.
  main.querySelectorAll("[data-group]").forEach((b) =>
    b.addEventListener("click", () => {
      const [, keys] = GROUPS.find(([g]) => g === b.dataset.group);
      if (!keys.includes(key)) pick(keys[0]);
    }),
  );
  fill();
  if (params.has("find") && filterable()) $(".finder details").open = true;
  linkBoroughs(chosen());
  return `${topicName(key)} in ${borough.name} | Open Liverpool`;
}

function dot(key, place, v, radius, words) {
  const [low, high] = MEASURES[key].split;
  return L.circleMarker(OL.toLatLng(place.x, place.y), {
    radius,
    weight: 1.5,
    color: v === null || v < low ? "#6d7c74" : "#fff",
    fillOpacity: 1,
    fillColor: v === null ? NO_FIGURE : OL.COLOURS.bands[v < low ? 0 : v <= high ? 1 : 2],
  }).bindTooltip(words, { direction: "top", className: "tip", opacity: 1 });
}
// A marker with a destination can show its link in the tap card.
function linksTo(marker, url, page) {
  marker.page = [url, page];
  return marker;
}
const schoolSize = (s) => (["Secondary", "All-through"].includes(s.k) ? 9 : 6) * (narrow() ? 0.7 : 1);
const schoolDots = () =>
  L.layerGroup(
    facts.schools.map((s) =>
      linksTo(dot("schools", s, s.fsm, schoolSize(s), `${esc(s.n)} <b>${tenth(s.fsm)}</b>`), schoolUrl(s), "school"),
    ),
  );
const CITY_SERVICES = ["post", "pharmacy", "library", "rail"]; // banks have a page of their own
const MARKED = {
  market: "Dots are supermarkets",
  post: "Dots are Post Offices",
  pharmacy: "Dots are pharmacies",
  rail: "Dots are train stations",
  library: "Dots are council libraries",
  hurt: "Dots are where someone was killed or seriously hurt",
};
const roadMarks = () =>
  L.layerGroup(
    facts.roads.map(([x, y]) =>
      L.circleMarker(OL.toLatLng(x, y), {
        radius: narrow() ? 1.8 : 2.6,
        weight: 0,
        fillOpacity: 0.85,
        fillColor: "#23303a",
        interactive: false,
      }),
    ),
  );
const placeMarks = (places) =>
  L.layerGroup(
    places
      .filter((s) => s.in)
      .map((s) =>
        L.circleMarker(OL.toLatLng(s.x, s.y), {
          radius: narrow() ? 3 : 4.5,
          weight: 1.5,
          color: "#fff",
          fillOpacity: 1,
          fillColor: "#23303a",
          interactive: false,
        }),
      ),
  );
const bankDots = () =>
  L.layerGroup(
    facts.banks.map((b) =>
      linksTo(
        L.circleMarker(OL.toLatLng(b.x, b.y), {
          radius: narrow() ? 5 : 7,
          weight: 1.5,
          color: "#fff",
          fillOpacity: 1,
          fillColor: BLUE,
        }).bindTooltip(`${esc(b.n)} <b>${esc(areaName(core.areas[b.i]))}</b>`, {
          direction: "top",
          className: "tip",
          opacity: 1,
        }),
        placeUrl(core.areas[b.i]),
        "area",
      ),
    ),
  );
// All one colour, as the kinds of result can't be compared.
const ofstedDots = (kind = "All") =>
  L.layerGroup(
    inspectedSchools()
      .filter(SCHOOL_KINDS[kind])
      .map((s) =>
        linksTo(
          L.circleMarker(OL.toLatLng(s.x, s.y), {
            radius: schoolSize(s),
            weight: 1.5,
            color: "#fff",
            fillOpacity: 1,
            fillColor: BLUE,
          }).bindTooltip(esc(s.n), { direction: "top", className: "tip", opacity: 1 }),
          schoolUrl(s),
          "school",
        ),
      ),
  );
// Spill hours can overlap at a shared outlet. Colour the dot by its longest-running overflow.
const overflowDots = () =>
  L.layerGroup(
    facts.overflows.map((place) => {
      const lines = place.pipes.map(([name, spills, hours]) => `${esc(name)} <b>${spills} spills, ${hoursOf(hours)}</b>`);
      return dot("sewage", place, Math.max(...place.pipes.map(([, , hours]) => hours)), 9, lines.join("<br>"));
    }),
  );
// Surgeries can share a building, so its dot covers all those with a figure.
function gpDots() {
  const at = (s) => `${s.x},${s.y}`;
  const buildings = [...new Set(facts.gps.map(at))].map((place) => facts.gps.filter((s) => at(s) === place));
  const dots = buildings.map((inside) => {
    const counted = inside.filter((s) => s.each !== null);
    const each = counted.length ? sum(counted.map((s) => s.patients)) / sum(counted.map((s) => s.patients / s.each)) : null;
    const lines = inside.map((s) => `${esc(s.n)} <b>${show("gps", s.each)}</b>`);
    return linksTo(dot("gps", inside[0], each, 8, lines.join("<br>")), placeUrl(core.areas[inside[0].i], "gps"), "area");
  });
  return L.layerGroup(dots);
}
const CENTRE_STATIONS = "Central, Lime Street, Moorfields and James Street";
const stationDots = () =>
  L.layerGroup(
    facts.stations.map(({ n, used, x, y }) =>
      dot(
        "stations",
        { x, y },
        used ?? facts.city.centre,
        9,
        used === null ? `${CENTRE_STATIONS} <b>${millions(facts.city.centre)} together</b>` : `${esc(n)} <b>${number(used)}</b>`,
      ),
    ),
  );
const hoursOf = (v) => (v < 1 ? "under 1 hour" : `${number(Math.round(v))} hour${Math.round(v) === 1 ? "" : "s"}`);

// The complete crime table keeps counts, population and rates together. Sorting
// by rate uses the unrounded ratio and never treats an unavailable rate as zero.
function crimeRankings(into, key, places) {
  into.innerHTML = `<section class="crime-rankings">
    <label>Sort areas by <select>
      <option value="count-desc">Recorded crimes: highest first</option>
      <option value="count-asc">Recorded crimes: lowest first</option>
      <option value="rate-desc">Crimes per 1,000 residents: highest first</option>
      <option value="rate-asc">Crimes per 1,000 residents: lowest first</option>
    </select></label>
    <p class="cap">${WHEN.crimes}, excluding anti-social behaviour. Residents in mid-${facts.city.residentsYear}.</p>
    <div class="wide"></div></section>`;
  const select = $("select", into);
  select.value = key === "crimeRate" ? "rate-desc" : "count-desc";
  function fill() {
    const [kind, direction] = select.value.split("-");
    const metric = kind === "rate" ? "crimeRate" : "crimes";
    const order = (a, b) => {
      const x = get(a, metric),
        y = get(b, metric);
      if (x === null || y === null) {
        if (x !== y) return x === null ? 1 : -1;
      } else if (x !== y) return direction === "asc" ? x - y : y - x;
      return a.n.localeCompare(b.n) || a.c.localeCompare(b.c);
    };
    $(".wide", into).innerHTML = grid(
      ["Area", "Crimes recorded", "Residents", "Crimes per 1,000 residents"],
      [...places]
        .sort(order)
        .map((a) => [
          placeLink(a, key),
          show("crimes", get(a, "crimes")),
          crimePopulation(a.x),
          show("crimeRate", get(a, "crimeRate")),
        ]),
    );
  }
  select.addEventListener("change", fill);
  fill();
}

// A button under the top lists that opens every area, ward or school.
function everyPlace(into, key) {
  const places = MEASURES[key].ward ? core.wards : core.areas;
  if (!MEASURES[key].value && key !== "schools") return;
  const what =
    key === "schools" ? `${facts.schools.length} schools` : `${places.length} ${MEASURES[key].ward ? "wards" : "areas"}`;
  const order = (x) => (key === "decile" ? -facts.rank[core.areas.indexOf(x)] : (get(x, key) ?? -Infinity));
  const table = () =>
    key === "schools"
      ? schoolTable(facts.schools)
      : grid(
          [MEASURES[key].ward ? "Ward" : "Area", MEASURES[key].unit],
          [...places].sort((a, b) => order(b) - order(a)).map((x) => [placeLink(x, key), show(key, get(x, key))]),
        );
  const b = document.createElement("button");
  b.className = "btn plain";
  b.textContent = `Show all ${what}`;
  b.setAttribute("aria-expanded", false);
  const all = document.createElement("div");
  b.addEventListener("click", () => {
    const open = !all.innerHTML;
    if (open && CRIME_MEASURES.includes(key)) crimeRankings(all, key, places);
    else all.innerHTML = open ? table() : "";
    b.setAttribute("aria-expanded", open);
    b.textContent = open ? "Show fewer" : `Show all ${what}`;
  });
  into.append(b, all);
}
// Long tables show their first rows, with a button for the rest.
function shorten(table) {
  const FEW = 5;
  const rows = [...table.tBodies[0].rows];
  if (rows.length < FEW + 3) return;
  rows.slice(FEW).forEach((r) => (r.hidden = true));
  const b = document.createElement("button");
  b.className = "btn plain";
  b.textContent = `Show all ${rows.length}`;
  b.addEventListener("click", () => {
    rows.forEach((r) => (r.hidden = false));
    b.remove();
  });
  table.after(b);
}

// The kinds of school to choose from. An all-through school is both primary and secondary.
const SCHOOL_KINDS = {
  All: () => true,
  Primary: (s) => ["Primary", "All-through"].includes(s.k),
  Secondary: (s) => ["Secondary", "All-through"].includes(s.k),
  "Special and other": (s) => !["Primary", "Secondary", "All-through"].includes(s.k),
};
function ofstedFinder(box, changed) {
  const buttons = box.querySelectorAll(".pick button");
  function choose(kind) {
    buttons.forEach((b) => b.setAttribute("aria-pressed", b.textContent === kind));
    $(".found", box).innerHTML = ofstedList(inspectedSchools().filter(SCHOOL_KINDS[kind]));
    shortenList($(".ofsted", box));
    changed(kind);
  }
  buttons.forEach((b) => b.addEventListener("click", () => choose(b.textContent)));
  choose("All");
}
function shortenList(list) {
  const FEW = 12;
  if (list.children.length <= FEW) return;
  const rest = [...list.children].slice(FEW);
  rest.forEach((x) => (x.hidden = true));
  const b = document.createElement("button");
  b.className = "btn plain";
  b.textContent = `Show all ${list.children.length}`;
  b.addEventListener("click", () => {
    rest.forEach((x) => (x.hidden = false));
    b.remove();
    $("a", rest[0]).focus();
  });
  list.after(b);
}

// ---------- the finding above the map ----------
const percent = (part, all) => Math.round((100 * part) / all);
const sum = (list) => list.reduce((x, y) => x + y);
const HEADLINES = {
  price: () => `The typical ${borough.name} home sold for ${pounds(cityGet("price"))} in the three years to ${WHEN.salesTo}`,
  resale: () =>
    `Homes sold around ${RESALES[resaleSpan].first} typically sold for ${riseWords(cityGet("resale"))} around ${RESALES[resaleSpan].last}. Inflation was ${RESALES[resaleSpan].inflation}%`,
  btl: () => `${cityGet("btl")}% of residential sales were buy-to-lets, company purchases or repossessions`,
  old: () => `${show("old", cityGet("old"))} of ${borough.name} homes of known age ${MEASURES.old.house}`,
  giga: () => `${show("giga", cityGet("giga"))} of ${borough.name} homes ${MEASURES.giga.house}`,
  electricity: () => `A typical ${borough.name} home uses ${show("electricity", cityGet("electricity"))} of electricity a year`,
  gas: () => `A typical ${borough.name} home with gas uses ${show("gas", cityGet("gas"))} of it a year`,
  claims: () => `${cityGet("claims").toFixed(1)} claimants per 100 residents aged 16–64 in ${borough.name}`,
  flood: () => `${number(facts.city.flood)} ${borough.name} addresses are at medium or high risk of flooding`,
  older: () => `${cityGet("older")}% of people in ${borough.name} are aged 65 or over`,
  young: () => `${cityGet("young")}% of people in ${borough.name} are aged 15 to 24`,
  alone: () => `${cityGet("alone")}% of homes in ${borough.name} have one person living alone`,
  shared: () => `${cityGet("shared")}% of homes in ${borough.name} are shared or student homes`,
  crimes: () => `Police recorded ${number(facts.city.crimes)} crimes in ${borough.name} in a year`,
  crimeRate: () =>
    cityGet("crimeRate") === null
      ? `Crimes per 1,000 residents in ${borough.name}: unavailable`
      : `${show("crimeRate", cityGet("crimeRate"))} recorded crimes per 1,000 residents in ${borough.name}`,
  crime: () => `Police closed ${facts.city.crime}% of crimes without identifying a suspect`,
  stops: () => `Police carried out at least ${number(facts.city.stopCount)} stop and searches in ${borough.name} in a year`,
  fires: () =>
    `${number(facts.city.fires)} outdoor fires in ${borough.name} were started on purpose in three years, the fire service says`,
  take: () => `${borough.name} has ${facts.city.take} takeaways`,
  market: () =>
    `${100 - facts.city.marketFar}% of ${borough.name} postcodes are within 1 km of a supermarket, in a straight line`,
  ...Object.fromEntries(
    CITY_SERVICES.map((k) => [
      k,
      () =>
        `${100 - facts.city[`${k}Far`]}% of ${borough.name} postcodes are within 1 km of a ${SERVICE_WORDS[k][1]}, in a straight line`,
    ]),
  ),
  hurt: () => `Police recorded ${number(facts.city.hurt)} people hurt on ${borough.name}’s roads from ${roadYears()}`,
  banks() {
    const [[from, before], [to, now]] = [facts.city.banks[0], bankYear()];
    return `${borough.name} had about ${now} banks in ${to}, down from about ${before} in ${from}`;
  },
  bets: () =>
    `The register lists ${facts.city.bets} betting shop addresses in ${borough.name}. Three companies appear at ${facts.city.betMain} of them`,
  ofsted() {
    const [rated, all] = [cityGet("ofsted"), inspectedSchools().length];
    return `${rated === all ? `All ${all}` : `${rated} of ${all}`} state schools in ${borough.name} have an Ofsted result`;
  },
  schools: () =>
    `${tenth(facts.city.fsm)} of pupils were eligible for free school meals in January 2026 · ${number(facts.city.eligible)} of ${number(facts.city.schoolPupils)} pupils at ${facts.schools.length} ${borough.name} schools`,
  gps: () =>
    `${borough.name} has ${number(facts.city.gps)} patients for each full-time GP. England has ${number(facts.city.gpsEngland)}`,
  sewage: () =>
    `Storm overflows ${borough === PLACES.liverpool ? "into the Mersey" : `in ${borough.name}`} had ${number(sum(overflows().map(([, n]) => n)))} spills in 2025, by the regulator’s count`,
  stations: () =>
    `People went in or out of ${borough.name}’s ${facts.stations.length} train stations ${millions(facts.city.stations).replace("m", " million")} times in a year`,
  fuel: () => `${show("fuel", cityGet("fuel"))} of ${borough.name} homes ${MEASURES.fuel.house}`,
  decile: () =>
    `${mostDeprived()} of ${borough.name}’s ${core.areas.length} areas have very high deprivation, among the 20% most deprived in England`,
};

// A second line, for topics where one more figure or a plain meaning helps.
const EXPLAINS = {
  crimes() {
    const [first, , last] = facts.city.crimeYears;
    const change = Math.round((100 * (last - first)) / first);
    const than = `than two years earlier`;
    const rate =
      cityGet("crimeRate") === null
        ? "Crimes per 1,000 residents: unavailable."
        : `${show("crimeRate", cityGet("crimeRate"))} crimes per 1,000 residents (${crimePopulation(facts.city)} residents in mid-${facts.city.residentsYear}).`;
    return `${WHEN.crimes}, excluding anti-social behaviour. ${rate} ${change ? `That is ${Math.abs(change)}% ${change > 0 ? "more" : "fewer"} crimes ${than}.` : "The count is about the same as two years earlier."} ${MEASURES.crimes.explain}`;
  },
  crimeRate: () =>
    `${number(facts.city.crimes)} recorded crimes (${WHEN.crimes}, excluding anti-social behaviour); ${crimePopulation(facts.city)} residents in mid-${facts.city.residentsYear}. Visitors and workers are included in crime counts but not the population. This is not a person's chance of being a victim.`,
  claims: () =>
    `In ${WHEN.claims}, ${number(facts.city.claimants)} people were claiming. Across England the rate was ${tenth(facts.city.claimsEngland)}. ${MEASURES.claims.explain}`,
  flood: () =>
    `The map shows how many there are per postcode with data. Search for a postcode to see if it is at high, medium or low risk. ${MEASURES.flood.explain}`,
  stations: () =>
    `${facts.city.centre ? `${percent(facts.city.centre, facts.city.stations)}% of that was in the city centre. ` : ""}Going in and coming out count separately.`,
  sewage() {
    if (borough === PLACES.liverpool) return "";
    const part = overflows().filter(([name]) => name.includes("(monitored")).length;
    return `${MEASURES.sewage.explain} These empty into the Mersey, the sea, the River Alt and other local waterways. ${part} weren’t monitored all year, so they may have spilled more.`;
  },
  resale() {
    const { from, to } = RESALES[resaleSpan];
    const [, homes, less] = facts.city.twice[resaleSpan].flat;
    return `This follows the same homes, sold in ${from} and again in ${to}. Of ${number(homes)} flats, ${percent(less, homes)}% sold for less than before.`;
  },
  stops: () =>
    `About ${Math.round(facts.city.stops / 10)} in 10 ended with no further action. Busy places have more searches partly because so many people pass through. Searches with no recorded location aren’t counted.`,
  crime: () => "This depends mostly on the kinds of crime in an area, as some are much harder to solve than others.",
  fires: () =>
    `That is ${facts.city.fireShare}% of all outdoor fires, compared with ${facts.city.fireShareEngland}% across England.`,
  market: () =>
    `Half are within about ${distance(cityGet("market"))}. This counts the bigger shops run by chains. Walks are longer than a straight line, and independent shops aren’t included.`,
  ...Object.fromEntries(
    CITY_SERVICES.map((k) => [k, () => `Half are within about ${distance(cityGet(k))}. ${MEASURES[k].explain}`]),
  ),
  hurt() {
    const { killed, hurtBadly, hurtChildren, hurtBadlyWho } = facts.city;
    const walking = hurtBadlyWho[1];
    const most = walking === Math.max(...hurtBadlyWho);
    return `${killed} were killed and ${number(hurtBadly - killed)} seriously hurt.${most ? ` ${number(walking)} of those were walking, more than any other group.` : ""} At least ${number(hurtChildren)} of everyone hurt were children under 16.`;
  },
  banks() {
    const [[from, before], [to, now]] = [facts.city.banksEngland[0], facts.city.banksEngland.at(-1)];
    return `Across England the number went from ${number(before)} in ${from} to ${number(now)} in ${to}. ${borough.name} also had about ${bankYear()[2]} building societies.`;
  },
  take() {
    const counts = core.areas.map((a) => get(a, "take")).sort((a, b) => b - a);
    let [half, areas] = [0, 0];
    while (half < cityGet("take") / 2) half += counts[areas++];
    return `Half of them are in ${areas} of ${borough.region}’s ${core.areas.length} areas.`;
  },
};

// ---------- the chart under the map ----------
const narrow = () => innerWidth < 760;
const shareBars = (title, names, shares) =>
  `<h2>${title}</h2>${grid(
    ["", "Out of 100"],
    names.map((name, i) => [name, bar((shares[i] / Math.max(...shares)) * (narrow() ? 70 : 80), BLUE, whole(shares[i]))]),
  )}`;
function energyUse(key) {
  const [here, england] = [facts.city[key], facts.city[`${key}England`]];
  const line = (name, v, fill) => labelledBar(name, (v / Math.max(here, england)) * 65, fill, kwh(v));
  return `${line(borough.name, here, BLUE)}${line("England", england, GREY)}${energyBills()}`;
}

const serviceList = (kind, title) => {
  const here = facts.services[kind].filter((s) => s.in).sort((a, b) => a.n.localeCompare(b.n));
  return `<h2>${title} in ${borough.name}</h2>
    <p class="cap">There are ${here.length}. Check that one is open before you go.</p>
    ${grid(
      ["", "Postcode"],
      here.map((s) => [esc(s.n), spaced(s.at)]),
    )}`;
};
const CHARTS = {
  price: () => priceHistory() + hpiBenchmark() + newBuilds(facts.city),
  resale: () => resaleTables(facts.city),
  btl() {
    const bars = facts.city.btlYears.map(([year, v]) => [v, narrow() ? `’${year % 100}` : year]);
    return `<h2>Share of sales each year</h2>${columns(bars, whole, "Share of sales each year")}
      <p class="cap">${WHEN.salesYearNote}These sales take longer to be registered than others, so expect the latest share to rise. Includes repossessions.</p>`;
  },
  old: () => houseAges(core.cityAge),
  giga() {
    const { giga, gigaEngland } = facts.city;
    return `${labelledBar(borough.name, giga * 0.7, BLUE, show("giga", giga))}${labelledBar("England", gigaEngland * 0.7, GREY, show("giga", gigaEngland))}
      ${slowHomes(facts.city)}`;
  },
  electricity: () => energyUse("electricity"),
  gas: () => energyUse("gas"),
  claims: () =>
    trend(
      facts.city.claimYears.map(([year, share, count]) => [String(year), share, count]),
      {
        title: `People claiming in ${borough.name} each ${WHEN.claims.split(" ")[0]}`,
        write: tenth,
        tick: whole,
        step: 1,
        counts: "Claimants per 100 residents aged 16–64",
        detailHeader: "Claimants",
        detailReading: (n) => `${number(n)} claimants`,
        note: "From May 2024, a higher Universal Credit earnings threshold increased the Claimant Count. The latest month is provisional; changes do not measure unemployment alone.",
      },
    ),
  flood: () => floodTable(facts.city),
  ofsted: () =>
    `<p class="pick">${Object.keys(SCHOOL_KINDS)
      .map((k) => `<button>${k}</button>`)
      .join("")}</p><h2 class="hide">Schools and their results</h2><div class="found"></div>`,
  older: () => shareBars(`Ages in ${borough.name}`, AGES, facts.city.aged),
  young: () => shareBars(`Ages in ${borough.name}`, AGES, facts.city.aged),
  alone: () => shareBars("Who shares a home", LIVING, facts.city.living),
  shared: () => shareBars("Who shares a home", LIVING, facts.city.living),
  crimes: () =>
    `${trend(facts.city.crimeMonths, {
      title: `Crimes in ${borough.name} each month`,
      write: number,
      tick: number,
      step: 250,
      counts: "Crimes",
      period: "month",
    })}<h2>What they were, ${WHEN.crimes}</h2>${grid(
      ["", "Crimes"],
      facts.city.crimeTypes.map(([name, n]) => [
        name,
        bar((n / facts.city.crimeTypes[0][1]) * (narrow() ? 45 : 80), BLUE, number(n)),
      ]),
    )}<p class="cap">There were also ${number(facts.city.antisocial)} reports of anti-social behaviour, which police count separately.</p>`,
  crimeRate: () => CHARTS.crimes(),
  crime() {
    const { outcomeCounts, outcomeCrimes } = facts.city;
    const totals = new Map();
    const rows = Object.entries(outcomeCounts).map(([name, counts]) => {
      for (const [status, n] of Object.entries(counts)) totals.set(status, (totals.get(status) || 0) + n);
      const all = sum(Object.values(counts));
      const none = counts["Investigation complete; no suspect identified"] || 0;
      const court = (counts["Court result unavailable"] || 0) + (counts["Awaiting court outcome"] || 0);
      return { name, all, none, court };
    });
    const cell = (n, all) => `${number(n)} (${n && n / all < 0.001 ? "&lt;0.1%" : tenth((100 * n) / all)})`;
    return `<p class="cap"><a href="https://data.police.uk/changelog/">Police data</a> has no court results from June 2019 onwards. These figures cannot show conviction rates.</p>
      ${grid(
        ["Crime type", "Crimes", "No suspect identified", "Court result pending or unavailable"],
        rows
          .sort((a, b) => b.none / b.all - a.none / a.all)
          .map(({ name, all, none, court }) => [name, number(all), cell(none, all), cell(court, all)]),
      )}
      <h3>Latest status of all ${number(outcomeCrimes)} crimes</h3>
      ${grid(
        ["Status", "Crimes and share"],
        [...totals].sort((a, b) => b[1] - a[1]).map(([status, n]) => [esc(status), cell(n, outcomeCrimes)]),
      )}`;
  },
  stops() {
    const objects = facts.city.stopObjects.map(([name, all, none]) => [name, number(all), bar(none * 0.65, BLUE, whole(none))]);
    return `<div class="tables">${stopTable(facts.city)}${grid(["Police were looking for", "Searches", "No further action"], objects)}</div>`;
  },
  fires() {
    const bars = facts.city.fireMonths.map((n, i) => [n, "JFMAMJJASOND"[i]]);
    if (!narrow()) bars.forEach((b, i) => (b[1] = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")[i]));
    return `<div class="tables"><div>${burnedTable(facts.city.burned)}</div>
      <div>${columns(bars, String, "Deliberate outdoor fires by month")}<p class="axis">By month, three years added together</p></div></div>`;
  },
  take() {
    const cell = (counts, i, fill) => bar(percent(counts[i], sum(counts)) * 0.8, fill, whole(percent(counts[i], sum(counts))));
    const other = EVERYWHERE.find((place) => place !== borough).name;
    const table = (title, names, counts) =>
      grid(
        [title, borough.name, other],
        names.map((name, i) => [name, cell(counts[borough.name], i, BLUE), cell(counts[other], i, GREY)]),
      );
    return `<div class="tables">${table("Hygiene rating", [5, 4, 3, 2, 1, 0, "Not rated yet"], facts.city.ratings)}
      ${table("Last rated", ["Under 1 year ago", "1 to 3 years", "3 to 5 years", "Over 5 years"], facts.city.ages)}</div>`;
  },
  market() {
    const chains = new Map();
    facts.markets.filter((s) => s.in).forEach((s) => chains.set(s.n, (chains.get(s.n) || 0) + 1));
    const rows = [...chains].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
    return `<h2>Bigger supermarkets in ${borough.name}</h2>${grid(
      ["", "Shops"],
      rows.map(([name, n]) => [esc(name), bar((n / rows[0][1]) * 70, BLUE, n)]),
    )}`;
  },
  post: () => serviceList("post", "Post Offices"),
  pharmacy: () => serviceList("pharmacy", "Pharmacies"),
  rail: () => {
    const here = facts.services.rail.filter((s) => s.in);
    return `<h2>Train stations in ${borough.name}</h2><p>There are ${here.length}. <a href="${HOME}?show=stations">See station usage</a></p>
      <ul>${here.map((s) => `<li>${esc(s.n)}</li>`).join("")}</ul>`;
  },
  library: () => serviceList("library", "Council libraries"),
  hurt() {
    const hours = ["12–3am", "3–6am", "6–9am", "9am–12", "12–3pm", "3–6pm", "6–9pm", "9pm–12"];
    const bars = facts.city.hurtHours.map((n, i) => [n, narrow() ? ["12am", "3", "6", "9", "12pm", "3", "6", "9"][i] : hours[i]]);
    const years = facts.city.hurtYears.map(([year, n]) => [String(year), number(n)]);
    return `<div class="tables"><div>${roadTable(facts.city)}${grid(["Year", "People hurt"], years)}</div>
      <div>${columns(bars, number, "People hurt by time of day")}<p class="axis">${narrow() ? "By time of day, in three-hour blocks from the time shown" : "By time of day, three years added together"}</p></div></div>
      <p class="cap">Someone hurt on a road between two areas counts in both, so the areas add up to more than the ${borough.name} total. Busy roads have more injuries partly because more people use them.</p>`;
  },
  banks() {
    const line = trend(
      facts.city.banks.map(([year, n]) => [String(year), n]),
      {
        title: `Banks in ${borough.name} each March`,
        write: (n) => `About ${n}`,
        tick: String,
        step: 5,
        counts: "Banks",
        note: "Rounded to the nearest 5. Building societies aren’t included, and some may be offices rather than branches.",
      },
    );
    const rows = facts.banks.map((b) => [esc(b.n), placeLink(core.areas[b.i])]);
    return `${line}<h2>Branches on the map</h2>
      <p class="cap">These include building societies. Volunteers keep the map up to date, so it can miss a branch or show one that has closed. Check with the bank before you go.</p>
      ${grid(["", "Area"], rows)}`;
  },
  bets() {
    const companies = facts.city.betCompanies;
    return grid(
      ["", "Addresses"],
      companies.map(([name, n]) => [name, bar((n / companies[0][1]) * 80, BLUE, n)]),
    );
  },
  sewage() {
    const most = Math.max(...overflows().map(([, , hours]) => hours));
    return grid(
      ["", "Counted spills", "Hours"],
      overflows()
        .sort((a, b) => b[2] - a[2])
        .map(([name, spills, hours]) => [
          esc(name),
          spills,
          bar((hours / most) * 60, BLUE, hours < 1 ? "Under 1" : number(Math.round(hours))),
        ]),
    );
  },
  schools() {
    const bars = Array.from({ length: 8 }, (_, i) => [0, i === 7 ? "70%+" : `${i * 10}–<${i * 10 + 10}%`]);
    facts.schools.forEach((s) => bars[Math.min(7, Math.floor(s.fsm / 10))][0]++);
    const independent = `<details class="more"><summary>Independent schools in ${borough.name}</summary>
      ${grid(
        ["School", "Ward", "Pupils"],
        [...facts.independent]
          .sort((a, b) => a.n.localeCompare(b.n))
          .map((s) => [esc(s.n), esc(core.wards[s.w].n), s.pupils === null ? "Not published" : number(s.pupils)]),
      )}
      <p class="src">Department for Education · Get Information about Schools</p></details>`;
    if (narrow())
      return (
        grid(
          ["Pupils eligible", "Schools"],
          bars.map(([n, label]) => [label, bar((65 * n) / Math.max(...bars.map(([v]) => v)), BLUE, n)]),
        ) + independent
      );
    return `${columns(bars, String, "Schools by share of pupils eligible for free school meals in January 2026")}
      <p class="axis">Schools, by share of pupils eligible for free school meals in January 2026</p>${independent}`;
  },
  stations() {
    const years = facts.city.stationYears;
    const line = trend(years, {
      title: "Station entries and exits by year",
      tick: (n) => (n ? `${n / 1e6}m` : "0"),
      step: 5e6,
      write: number,
      note: "Estimates for each April to March. Counting methods changed in some years.",
    });
    const others = facts.stations.filter((s) => s.used !== null).sort((a, b) => b.used - a.used);
    return `${line}${grid(
      ["", "Entries and exits"],
      [
        ...(facts.city.centre ? [[`City centre <small>${CENTRE_STATIONS}</small>`, `<b>${number(facts.city.centre)}</b>`]] : []),
        ...others.map((s) => [esc(s.n), bar((s.used / others[0].used) * (narrow() ? 34 : 70), BLUE, number(s.used))]),
      ],
    )}`;
  },
  gps() {
    const { gps, gpsEngland } = facts.city;
    const line = (name, v, fill) => labelledBar(name, (v / Math.max(gps, gpsEngland)) * 70, fill, number(v));
    return line(borough.name, gps, BLUE) + line("England", gpsEngland, GREY);
  },
  fuel: () => terrace(cityGet("fuel"), 50),
  decile: () => deprivationChart(),
};

// ---------- the highest and lowest places ----------
const list = (title, rows) =>
  `<section><h2>${title}</h2><ol>${rows.map(([a, b]) => `<li><span>${a}</span><b>${b}</b></li>`).join("")}</ol></section>`;
const placeLink = (place, key) =>
  place.w === undefined
    ? `<a href="${placeUrl(place, key)}">${esc(place.n)}</a>`
    : `<a href="${placeUrl(place, key)}">${esc(areaName(place))}</a> <small>${esc(wardOf(place).n)}</small>`;
const top5 = (items, value) => [...items].sort((a, b) => value(b) - value(a)).slice(0, 5);
const placesIn = (key) => (MEASURES[key].ward ? core.wards : core.areas).filter((x) => steady(x, key));
const ranked = (key, direction) =>
  top5(placesIn(key), (x) => direction * get(x, key)).map((x) => [placeLink(x, key), show(key, get(x, key))]);
function divideList(key, write, title = "Biggest gaps between next-door areas", value) {
  const row = ([a, b]) =>
    `<li><span>${placeLink(a, key)}</span><b>${write(a)}</b><span>${placeLink(b, key)}</span><b>${write(b)}</b></li>`;
  return `<section class="divides"><h2>${title}</h2><ol>${divides(key, value).map(row).join("")}</ol></section>`;
}
const writeFor = (key) => (place) => show(key, get(place, key));
const highAndLow = (key) => list("Highest", ranked(key, 1)) + list("Lowest", ranked(key, -1)) + divideList(key, writeFor(key));

// Two streets can share a name, so those come with a ward.
const busiest = (streets) => streets.map(([name, n, ward]) => [esc(name) + (ward ? ` <small>${esc(ward)} ward</small>` : ""), n]);
// The five councils with the most food businesses still to rate, and this one if it isn't among them.
const unratedCouncils = () => facts.city.unrated.filter(([council], i) => i < 5 || council === borough.name);

const furthest = (key) =>
  list("Furthest", ranked(key, 1)) +
  list("Closest", ranked(key, -1)) +
  list(
    "Furthest, where over half of homes had no car in 2021",
    top5(
      core.areas.filter((a) => get(a, "nocar") > 50),
      (a) => get(a, key),
    ).map((a) => [placeLink(a, key), show(key, get(a, key))]),
  );
const LISTS = {
  claims: (key) => list("Highest", ranked(key, 1)) + list("Lowest", ranked(key, -1)),
  resale(key) {
    const lost = ({ x }) => resold(x)[2] / resold(x)[1];
    const wards = placesIn(key);
    return (
      list("Biggest rise", ranked(key, 1)) +
      list(Math.min(...wards.map((w) => get(w, key))) < 0 ? "Biggest fall" : "Smallest rise", ranked(key, -1)) +
      list(
        "Most sold for less",
        top5(wards, lost).map((w) => [placeLink(w, key), `${resold(w.x)[2]} of ${resold(w.x)[1]}`]),
      )
    );
  },
  old: (key) =>
    list("Built before 1900", ranked(key, 1)) +
    list(
      "Built since 2000",
      top5(
        core.areas.filter((a) => a.age.shares[4] !== null),
        (a) => a.age.shares[4],
      ).map((a) => [placeLink(a, key), show("old", a.age.shares[4])]),
    ) +
    divideList(key, writeFor(key)),
  giga: (key) =>
    list("Lowest", ranked(key, -1)) +
    list(
      "Most homes that couldn’t get 30 megabits a second",
      top5(core.areas, (a) => a.x.online[1]).map((a) => [placeLink(a, key), number(a.x.online[1])]),
    ) +
    divideList(key, writeFor(key)),
  flood: (key) =>
    list("Most per postcode with data, by area", ranked(key, 1)) +
    list(
      "Most per postcode with data, by ward",
      top5(core.wards, (w) => get(w, key)).map((w) => [placeLink(w, key), show(key, get(w, key))]),
    ),
  hurt: (key) =>
    list("Most in one area", ranked(key, 1)) +
    list(
      "Most in one ward",
      top5(core.wards, (w) => get(w, key)).map((w) => [placeLink(w, key), show(key, get(w, key))]),
    ) +
    list(
      "Most people hurt within 200 metres of a state school, at any time",
      facts.city.hurtSchools.map(([name, urn, n]) => {
        const school = inspectedSchools().find((s) => s.urn === urn);
        return [school ? `<a href="${schoolUrl(school)}">${esc(name)}</a>` : esc(name), number(n)];
      }),
    ),
  ...Object.fromEntries(["market", ...CITY_SERVICES].map((k) => [k, furthest])),
  take: (key) =>
    list("Most in one area", ranked(key, 1)) +
    list("Most on one street", busiest(facts.city.takeStreets)) +
    list(
      "Food businesses not rated yet",
      unratedCouncils().map(([council, v]) => [council.replace(" City", ""), whole(v)]),
    ),
  schools() {
    const link = (s) => `<a href="${schoolUrl(s)}">${esc(s.n)}</a> <small>${s.k}, ${esc(core.wards[s.w].n)}</small>`;
    const empty = (s) => s.capacity[0] - s.capacity[1];
    const meals = (direction) => top5(facts.schools, (s) => direction * s.fsm).map((s) => [link(s), tenth(s.fsm)]);
    return (
      list("Highest share eligible for free school meals", meals(1)) +
      list("Lowest share", meals(-1)) +
      list(
        "Most unfilled places in May 2025 (not current vacancies)",
        top5(
          facts.schools.filter((s) => s.capacity && empty(s) > 0),
          empty,
        ).map((s) => [link(s), `${number(empty(s))} of ${number(s.capacity[0])}`]),
      )
    );
  },
  stops: (key) => list("Most in one ward", ranked(key, 1)) + list("Fewest", ranked(key, -1)),
  bets: (key) => list("Most in one ward", ranked(key, 1)) + list("Most on one street", busiest(facts.city.betStreets)),
  fires: (key) => list("Most in one area", ranked(key, 1)) + list("Most on one date, over three years", facts.city.fireDates),
  banks: () => "",
  gps: () => "",
  ofsted: () => "",
  sewage: () => "",
  stations: () => "",
  decile(key) {
    const rank = (a) => facts.rank[core.areas.indexOf(a)];
    const rows = (direction) =>
      top5(core.areas, (a) => direction * rank(a)).map((a) => [
        placeLink(a, key),
        `${number(rank(a))} of ${number(facts.ranked)}`,
      ]);
    return (
      list("Most deprived, rank in England", rows(-1)) +
      list("Least deprived, rank in England", rows(1)) +
      divideList(key, (a) => number(rank(a)), "Biggest gaps between next-door areas, rank in England", rank)
    );
  },
};

// Every surgery from A to Z.
function gpList(into) {
  const FEW = 15;
  const box = document.createElement("section");
  function render(all) {
    const list = all ? facts.gps : facts.gps.slice(0, FEW);
    box.innerHTML = `<h2>All GP surgeries</h2>${gpTable(list)}${all ? "" : `<button class="btn plain">Show all ${facts.gps.length}</button>`}${gpAppointments(list)}`;
    $(".btn", box)?.addEventListener("click", () => render(true));
    bindGpAppointments(box, list, borough);
  }
  render(false);
  into.append(box);
}

// Food businesses rated 0, 1 or 2, and those last rated over five years ago.
function ratingList(into) {
  const LISTS = {
    "Lowest rating": facts.city.low,
    "Oldest rating": facts.city.old,
  };
  const KINDS = ["All", "Takeaway", "Restaurant or café", "Pub or bar", "Shop", "Mobile caterer", "Other"];
  const FEW = 15;
  let [order, kind, all] = ["Lowest rating", "All", false];
  const box = document.createElement("section");
  box.className = "ratings";
  const buttons = (names) => names.map((k) => `<button>${k}</button>`).join("");
  box.innerHTML = `<h2>Food hygiene ratings</h2>
    <p class="cap">Figures from ${day(facts.city.foodDate)}. Select a business for its latest record.</p><p class="pick order">${buttons(Object.keys(LISTS))}</p>
    <p class="pick kind">${buttons(KINDS)}</p><div></div>`;
  into.append(box);
  const areaLink = (i) => (i === null ? "" : `<a href="${placeUrl(core.areas[i], "take")}">${esc(core.areas[i].n)}</a>`);
  function fill() {
    const found = LISTS[order].filter((s) => kind === "All" || s[4] === kind);
    const rows = (all ? found : found.slice(0, FEW)).map((s) => {
      const type = esc(s[4]);
      const area = areaLink(s[5]);
      const details = `<small class="rating-row-details">${type}${area ? ` · ${area}` : ""}</small>`;
      return [business(s) + details, `<b>${s[1]}</b>`, type, area, day(s[2])];
    });
    box.querySelectorAll(".pick button").forEach((b) => b.setAttribute("aria-pressed", [order, kind].includes(b.textContent)));
    box.classList.toggle("oldest", order === "Oldest rating");
    const more = !all && found.length > FEW;
    $("div", box).innerHTML =
      grid(["", "Rating", "Type", "Area", "Rated"], rows) +
      (more ? `<button class="btn plain">Show all ${found.length}</button>` : "");
    if (more)
      $(".btn", box).addEventListener("click", () => {
        all = true;
        fill();
      });
  }
  box.querySelectorAll(".pick button").forEach((b) =>
    b.addEventListener("click", () => {
      if (b.textContent in LISTS) order = b.textContent;
      else kind = b.textContent;
      all = false;
      fill();
    }),
  );
  fill();
}
