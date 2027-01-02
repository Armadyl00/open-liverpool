/* Two streets side by side. */
// Exact postcodes stay in this tab's memory, never in links or history.state.
// An opaque token identifies a bounded set of private Back/Forward choices.
// Reloading or pasting an area-only link cannot recover those postcodes.
let comparisonNotes = [];
const comparisonHistory = new Map();
const MAX_COMPARISON_HISTORY = 32;
function comparisonEntry(notes) {
  if (!notes.some(Boolean)) return null;
  const token = Array.from(crypto.getRandomValues(new Uint8Array(16)), (v) => v.toString(16).padStart(2, "0")).join("");
  comparisonHistory.set(token, notes.slice(0, 2));
  if (comparisonHistory.size > MAX_COMPARISON_HISTORY) comparisonHistory.delete(comparisonHistory.keys().next().value);
  return { comparison: token };
}
function restoreComparison() {
  comparisonNotes = comparisonHistory.get(history.state?.comparison)?.slice() || [];
}
function discardComparisonSlot(k) {
  comparisonNotes[k] = null;
  const token = history.state?.comparison;
  if (comparisonHistory.has(token)) comparisonHistory.set(token, comparisonNotes.slice());
}
const ordinaryClick = (e) => !e.defaultPrevented && !e.button && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey;
const PROPERTY_TYPES = { all: "All", T: "Terraced", S: "Semi-detached", D: "Detached", F: "Flats" };
const areaPriceSample = (a, type) => (type === "all" ? a.sold.slice(0, 2) : a.sold[4]?.[type] || [null, null]);
const salesLabel = (count) =>
  count === null ? "Sales count unavailable" : `${number(count)} standard ${count === 1 ? "sale" : "sales"}`;
const samplePrice = ([price, count]) => (price === null ? (count === 0 ? "No sales" : "Unavailable") : money(price));
const compareRank = (a) => {
  const total = a.at.facts.ranked;
  const rank = a.at.facts.rank?.[a.at.core.areas.indexOf(a)];
  return Number.isInteger(rank) && rank >= 1 && Number.isInteger(total) && rank <= total ? { rank, total } : null;
};
// Only proportions whose denominator is 100; counts, rates per 1,000, years and ranks use their own scales.
const COMPARE_PERCENTAGES = ["btl", "old", "giga", "crime", ...OUT_OF_100, ...HOMES];
function percentageBar(key, value, fill, scale = true) {
  const label = show(key, value);
  if (!Number.isFinite(value) || value < 0 || value > 100) return `<b>${label}</b>`;
  return `<div class="bar percent-bar"><span class="percent-track" aria-hidden="true"><i style="width:${value}%;background:${fill}"></i></span><b>${label}</b>
    ${scale ? '<span class="percent-scale" aria-hidden="true"><span>0%</span><span>100%</span></span>' : ""}</div>`;
}
const validDecile = (d) => Number.isInteger(d) && d >= 1 && d <= 10;
const rankLabel = (a, decile, prefix = "Rank") => {
  const result = compareRank(a);
  const rank = result ? `${prefix} ${number(result.rank)} of ${number(result.total)}` : "Rank unavailable";
  return `${rank} · ${validDecile(decile) ? `Decile ${decile}` : "Decile unavailable"}`;
};
function compareUrl(pair, key, propertyType = "all") {
  const q = new URLSearchParams();
  pair.forEach((s, k) => s && !s.areaOnly && q.set("ab"[k], s.street));
  pair.forEach((s, k) => {
    if (s?.areaOnly && s.areaExplicit !== false) q.set("area" + k, "1");
    if (s?.section && !s.areaOnly) q.set("section" + k, s.section);
    if (s?.numberIgnored) q.set("streetOnly" + k, "1");
  });
  if (key !== "nocar") q.set("show", key);
  if (key === "price" && propertyType !== "all" && Object.hasOwn(PROPERTY_TYPES, propertyType)) q.set("type", propertyType);
  const codes = pair.map((s) => (s ? s.a.c : "-"));
  // A web server only has the one compare page, so there the two areas go in the query.
  if (ROOT) return sectionUrl("compare", `areas=${codes.join(",")}${q.size ? `&${q}` : ""}`);
  return `${HOME}compare/${codes.join("/")}${q.size ? `?${q}` : ""}`;
}
function compare(codes, params) {
  const colours = [BLUE, ORANGE];
  const pair = [0, 1].map((k) => {
    const a = areaIn(codes[k]);
    const areaExplicit = params.has("area" + k);
    const areaOnly = areaExplicit || !params.has("ab"[k]);
    // After a refresh only the postcode's ward is left.
    const kept = areaExplicit && a && wardKept(a, history.state?.wards?.[k]);
    if (kept && kept !== a.ward && comparisonNotes[k]?.a !== a) comparisonNotes[k] = { a, codeWard: kept };
    const known = areaExplicit && comparisonNotes[k]?.a === a ? comparisonNotes[k] : null;
    return (
      a && {
        a,
        areaOnly,
        areaExplicit,
        known,
        code: known?.code,
        near: known?.near?.market && known.near, // the nearest of each kind of place to this postcode
        ward: known ? known.codeWard : a.ward,
        section: params.get("section" + k),
        numberIgnored: params.has("streetOnly" + k),
        street: streetIn(a, params.get("ab"[k])),
      }
    );
  });
  if (pair.some((s) => s && !s.street)) return missing();
  const compared = comparedFor(pair);
  let key = compared.includes(params.get("show")) ? params.get("show") : "nocar";
  let propertyType = key === "price" && Object.hasOwn(PROPERTY_TYPES, params.get("type")) ? params.get("type") : "all";
  if (pair.some((s) => s && s.ward !== s.a.ward))
    history.replaceState({ ...history.state, wards: pair.map((s) => s?.ward.c) }, "", location.href);
  const duplicate =
    pair[0] &&
    pair[1] &&
    pair[0].a === pair[1].a &&
    pair[0].street === pair[1].street &&
    (pair[0].areaOnly || pair[0].section === pair[1].section) &&
    pair[0].areaOnly === pair[1].areaOnly &&
    pair[0].code === pair[1].code;
  if (duplicate) {
    pair[1] = null;
    discardComparisonSlot(1);
    history.replaceState(history.state, "", compareUrl(pair, key, propertyType));
  }
  const both = pair[0] && pair[1];
  const labels = pair.map((s) => s && streetLabel(s, pair));
  // "Park Street, Park Street area" and "Park Street area" still need boroughs to tell them apart.
  const baseNames = pair.map((s, k) => (s && !s.code && s.street === s.a.n ? areaName(s.a) : labels[k]));
  const clash = both && baseNames[0] === baseNames[1] && pair[0].a.at !== pair[1].a.at;
  const names = clash ? pair.map(({ a }, k) => `${baseNames[k]}, ${a.at.name}`) : labels;
  const places = clash ? names : pair.map((s) => s?.street);
  // The address with one of the two streets changed.
  const swap = (k, s) =>
    compareUrl(
      pair.map((x, j) => (j === k ? s : x)),
      key,
      propertyType,
    );
  // On phones the maps go below the figures, so each needs its name again.
  const phone = innerWidth <= 760;
  const mapOf = (s, k) =>
    s
      ? `${phone ? `<h3 style="color:${colours[k]}">${esc(names[k])}</h3>` : ""}<div class="map" data-side="${k}" role="region" aria-label="Map of ${esc(places[k])}"></div><p class="parts" data-side="${k}" hidden></p>`
      : "";
  const side = (s, k) =>
    `<section style="--c:${colours[k]}"><div class="slot"></div>${
      s
        ? `<h2><a href="${s.areaOnly ? areaUrl(s.a) + "?areaOnly=1" : esc(streetUrl(s.a, s.street, s.section))}">${esc(names[k])}</a></h2><p class="mute">${esc(areaName(s.a))} · ${esc(s.ward.n)} ward, ${s.a.at.name}</p>
         ${s.numberIgnored ? "<p>Only the street matched. Try a full postcode for a more precise area.</p>" : ""}
         ${phone ? "" : mapOf(s, k)}`
        : pair[1 - k]
          ? `<div class="empty"><p>Search for ${k ? "a second" : "the first"} street or postcode.</p></div>`
          : ""
    }</section>`;
  header("compare");
  main.innerHTML = `<div class="w compare"><h1 tabindex="-1" class="${both ? "hide" : ""}">Compare two streets in Liverpool or Sefton</h1>
    ${!pair[0] && !pair[1] ? `<p><a href="${sectionUrl("census")}">Compare council areas and wards</a></p>` : ""}<div class="pair">${pair.map(side).join("")}</div><div class="result"></div>${phone ? `<div class="maps">${pair.map(mapOf).join("")}</div>` : ""}</div>`;
  const partsAt = (k) => $(`.parts[data-side="${k}"]`);
  const sides = main.querySelectorAll(".pair section");
  pair.forEach((s, k) => {
    addSearch($(".slot", sides[k]), {
      wards: false,
      label: k ? "Second street or postcode" : "First street or postcode",
      value: s?.code ? spaced(s.code) : s && !s.areaOnly ? s.street : "",
      pick: (r) => {
        if (!sides[k].isConnected) return;
        const notes = pair.map((side) => side?.known ?? null);
        notes[k] = r.code ? r : null;
        go(
          swap(k, {
            a: r.a,
            street: r.street || r.a.n,
            section: r.section,
            areaOnly: !!r.code,
            numberIgnored: r.numberIgnored,
          }),
          comparisonEntry(notes),
        );
      },
    });
    if (!s) return;
    // A different section of one street should preserve the other slot's postcode.
    partsAt(k)?.addEventListener("click", (e) => {
      const link = e.target.closest("a[href]");
      if (!link || !ordinaryClick(e)) return;
      const notes = pair.map((side) => side?.known ?? null);
      notes[duplicate ? 1 : k] = null;
      e.preventDefault();
      go(link.getAttribute("href"), comparisonEntry(notes));
    });
    // Going back to a postcode's area keeps its ward and distances.
    if (s.known) $("h2 a", sides[k]).addEventListener("click", (e) => (note = { ...s.known, url: e.currentTarget.href }));
    const view = {
      kind: "area",
      at: s.a.at,
      selected: [{ i: s.a.at.core.areas.indexOf(s.a), colour: colours[k] }],
      names: [s.street],
    };
    const m = addMap($(`.map[data-side="${k}"]`), view, {
      box: () => s.a.box,
      pad: [24, 24],
      max: 16,
    });
    addStreets(m);
    addHomes(m, s.a);
  });
  if (!pair[0] && !pair[1]) {
    const row = (areas) =>
      `<li><a href="${esc(
        compareUrl(
          areas.map((a) => ({ a, street: a.n, areaOnly: true, areaExplicit: false })),
          key,
        ),
      )}">${areas.map((a) => esc(areaName(a))).join(" and ")}</a><b>${areas.map((a) => show(key, get(a, key))).join(" and ")}</b></li>`;
    $(".result").innerHTML =
      `<section class="lists start"><div><h2>Neighbouring areas in ${borough.name} that differ most: ${topicName(key).toLowerCase()}</h2>
      <ol>${divides(key).map(row).join("")}</ol></div></section>`;
  }
  if (duplicate) {
    $(".result").innerHTML =
      '<p role="status">You selected the same place twice. Choose another street, postcode or section.</p>';
    const first = pair[0];
    if (!first.areaOnly)
      showParts(partsAt(0), first.a, first.street, first.section, (a, section) => swap(1, { a, street: first.street, section }));
  }
  if (!both) {
    // An incomplete comparison still keeps a valid price selection for the next search.
    if (params.has("type")) history.replaceState(history.state, "", compareUrl(pair, key, propertyType));
    return "Compare | Open Liverpool";
  }

  const option = (k) => `<option value="${k}"${k === key ? " selected" : ""}>${MEASURES[k].name}</option>`;
  const typeOptions = Object.entries(PROPERTY_TYPES)
    .map(([type, label]) => `<option value="${type}"${type === propertyType ? " selected" : ""}>${label}</option>`)
    .join("");
  const sourcePlaces = [...new Set(pair.map((s) => s.a.at))];
  const sourceLinks = sourcePlaces
    .map((place) => {
      const label = sourcePlaces.length === 1 ? "Sources and dates" : `${place.name} sources and dates`;
      return `<a href="${esc(sectionUrl("sources", "", place))}">${esc(label)}</a>`;
    })
    .join(" · ");
  $(".result").innerHTML = `${
    pair[0].a === pair[1].a
      ? `<p class="lead">Surrounding-area figures are the same. Street sales, postcode distances and postcode flood risk can differ.</p>`
      : ""
  }<div class="show"><label for="show" class="hide">Figure to compare</label> <select id="show">${compared.map(option).join("")}</select>
    <div class="property-type"${key === "price" ? "" : " hidden"}><label for="property-type">Property type</label><select id="property-type">${typeOptions}</select></div></div>
    <div class="pair charts" aria-live="polite"></div>
    <section><h2>How they differ</h2><p class="cap">Biggest differences first, relative to the variation across small areas in ${pair[0].a.at === pair[1].a.at ? pair[0].a.at.name : "Liverpool and Sefton"}. This is not statistical significance.</p><div class="comparison-differences">${differences(pair, colours, names, propertyType)}</div>
      <p class="cap comparison-periods">Figures use different dates. ${sourceLinks}.${compared.includes("flood") ? "" : " Flood risk can’t be compared between Liverpool and Sefton, as their flood maps were made in different ways."}</p>
      <p class="actions"><button class="btn plain copy">Copy link</button></p></section>`;
  copyButton($(".copy"));
  shorten($(".diff"));
  const refreshDifferences = () => {
    const box = $(".comparison-differences");
    const expanded = !$("button", box);
    box.innerHTML = differences(pair, colours, names, propertyType);
    if (!expanded) shorten($(".diff", box));
  };
  const unit = (s) =>
    key === "price"
      ? `Surrounding area median${propertyType === "all" ? "" : ` · ${PROPERTY_TYPES[propertyType]}`}, ${WHEN.sales}`
      : DISTANCES.includes(key)
        ? `${MEASURES[key].name}, ${nearScope(s)}`
        : MEASURES[key].unit;
  const chart = (s, k) => {
    const v = figureOf(s, key);
    if (key === "price") {
      const sample = areaPriceSample(s.a, propertyType);
      const [price, count] = sample;
      const label = propertyType === "all" && price !== null ? show(key, price) : samplePrice(sample);
      const figure =
        price === null
          ? `<b>${label}</b>`
          : bar((price / Math.max(...pair.map((x) => areaPriceSample(x.a, propertyType)[0] || 0), 0.1)) * 80, colours[k], label);
      return `<div class="chart price-card"><p>${unit(s)}</p>${figure}
        <p class="cap">${salesLabel(count)}</p>${s.areaOnly ? "" : '<div class="street-price"><p>Loading street sales…</p></div>'}</div>`;
    }
    if (key === "flood") {
      const figure = Number.isFinite(v)
        ? bar((v / Math.max(...pair.map((x) => figureOf(x, key) || 0), 0.1)) * 80, colours[k], show(key, v))
        : "<b>Not available</b>";
      return `<div class="chart"><div class="area-flood"><p>Surrounding area: ${MEASURES.flood.unit}</p>${figure}
        <p class="cap flood-coverage"></p></div>${comparisonPostcodeFlood(s)}</div>`;
    }
    if (key === "crimes" || key === "crimeRate") {
      const { crimes, residents } = s.a.x;
      const year = s.a.at.facts.city.residentsYear;
      const rate = residentCrimeRate(s.a.x);
      const label = rate === null ? "Crimes per 1,000 residents: unavailable" : `${number(rate)} crimes per 1,000 residents`;
      const context = rate === null ? "" : ` · ${number(residents)} residents in mid-${year}`;
      const countLabel = Number.isFinite(crimes) ? `${number(crimes)} crimes recorded` : "Recorded crimes: unavailable";
      const other = key === "crimes" ? label + context : countLabel + context;
      const figure =
        v === null
          ? `<b>${show(key, v)}</b>`
          : bar((v / Math.max(...pair.map((x) => figureOf(x, key) || 0), 0.1)) * 80, colours[k], show(key, v));
      return `<div class="chart"><p>${unit(s)}</p>${figure}<p>${other}</p><p class="cap">${WHEN.crimes} · <a href="${sectionUrl("sources", "", s.a.at)}">Sources</a></p></div>`;
    }
    if (key === "decile") {
      const valid = validDecile(v);
      return `<div class="chart"><p><b>${valid ? `${deprivationLevel(v)} deprivation` : "Deprivation unavailable"}</b> · 2025</p>
        ${valid ? `<p>${deprivationDescription(v)}.</p>${levelBoxes(v)}${ends("Very high", "Very low")}` : ""}
        <p class="cap">${rankLabel(s.a, v, "National rank")}</p></div>`;
    }
    if (COMPARE_PERCENTAGES.includes(key) && !PICTURED.includes(key))
      return `<div class="chart"><p>${unit(s)}</p>${percentageBar(key, v, colours[k])}</div>`;
    return LIFE.includes(key)
      ? `<div class="chart">${lifePanel(s.a, key)}</div>`
      : !PICTURED.includes(key)
        ? `<div class="chart"><p>${unit(s)}</p>${bar((v / Math.max(...pair.map((x) => figureOf(x, key) || 0), 0.1)) * 80, colours[k], show(key, v))}</div>`
        : terrace(v, 25, `<b>${inHundred(v, true)}</b> homes ${MEASURES[key].house} in ${MEASURES[key].year}`);
  };
  function fill() {
    $(".charts").innerHTML = pair
      .map((s, k) => `<div><h3 style="color:${colours[k]}">${esc(names[k])}</h3>${chart(s, k)}</div>`)
      .join("");
    if (key === "price")
      pair.forEach((s, k) => {
        if (!s.areaOnly) comparisonStreetPrice($(".street-price", $(".charts").children[k]), s, propertyType);
      });
    if (key === "flood")
      pair.forEach((s, k) => showFloodCoverage($(".flood-coverage", $(".charts").children[k]), s.a.at, ([, a]) => a === s.a));
    history.replaceState(history.state, "", compareUrl(pair, key, propertyType));
    pair.forEach(
      (s, k) =>
        !s.areaOnly &&
        showParts(partsAt(k), s.a, s.street, s.section, (x, section) => swap(k, { a: x, street: s.street, section })),
    );
  }
  $("#show").addEventListener("change", (e) => {
    key = e.target.value;
    $(".property-type").hidden = key !== "price";
    if (key !== "price" && propertyType !== "all") {
      propertyType = "all";
      $("#property-type").value = "all";
      refreshDifferences();
    }
    fill();
  });
  $("#property-type").addEventListener("change", (e) => {
    propertyType = e.target.value;
    refreshDifferences();
    fill();
  });
  fill();
  return `${places[0]} and ${places[1]} | Open Liverpool`;
}

// The street sample covers its whole matched length, not only the selected area.
function comparisonStreetPrice(el, { a, street, section }, propertyType = "all") {
  const mine = turn;
  const scope = section ? "Street section" : "Whole street";
  const whole = propertyType === "all" ? scope : `${scope} (all types)`;
  const unavailable = () => {
    if (mine === turn && el.isConnected) el.innerHTML = "<p>Street sales unavailable</p>";
  };
  Promise.all([loadStreets(a.at), OL.load(`${a.at.path}onstreet`)])
    .then(async ([_, rows]) => {
      if (mine !== turn || !el.isConnected) return;
      const candidates = streetCandidates(a, street, section);
      const match = candidates.length === 1 ? candidates[0] : null;
      const shared = candidates.length ? await sharedStreetSales(a.at, rows, candidates) : [];
      if (mine !== turn || !el.isConnected) return;
      const extra = sharedStreetDetail(a.at, shared);
      const row = match && rows?.[match.row];
      if (!Array.isArray(row) || !Number.isInteger(row[0])) {
        el.innerHTML = `<p>Street sales unavailable. No unique match for this street section.</p>${extra}`;
        return;
      }
      const [sales, price, , standard, flats, addresses] = row;
      if (sales === 0) {
        el.innerHTML = `<p>${whole} · No sales independently matched</p>${extra}`;
        return;
      }
      if (!Number.isFinite(price) || !Number.isInteger(standard)) return unavailable();
      const used = standard || sales;
      const kind = used === 1 ? (flats ? "flat sale" : "sale") : flats ? "flat median" : "median";
      const basis = `${number(used)} ${standard ? "standard" : "additional"} ${used === 1 ? "sale" : "sales"}`;
      const total = sales !== used ? ` · ${number(sales)} residential sales matched` : "";
      const at = addresses ? ` · ${number(addresses)} ${addresses === 1 ? "address" : "addresses"}` : "";
      el.innerHTML = `<p>${whole} · ${kind}</p><p><b>${money(price)}</b></p><p class="cap">${basis}${total}${at}</p>${extra}`;
    })
    .catch(unavailable);
}

// The area average stays comparable; exact-postcode risk is a distinct source count, not another area average.
function comparisonPostcodeFlood(s) {
  if (!s.code) return "";
  const code = spaced(s.code);
  // A later postcode can load the same borough's flood asset after an earlier failure.
  // Read the recovered data without retrying or treating a missing entry as zero.
  let risk = s.known?.risk;
  if (risk === undefined) {
    const place = s.a.at;
    risk = OL.store[`${place.path}floodrisk`]?.[place.codes?.findIndex(([c]) => c === s.code)];
    if (risk === 0) risk = [0, 0, 0];
  }
  const note = `<p class="cap">${MEASURES.flood.explain} ${FLOOD_LINK}.</p>`;
  const detail = Array.isArray(risk)
    ? `<h4>${floodLevel(risk)} risk at ${code}</h4>${
        risk.some(Boolean)
          ? '<p class="cap">This is the highest risk any address there has. Others can be lower.</p>'
          : '<p class="cap">No address there has a yearly chance of 1 in 1,000 or more.</p>'
      }${floodTable({ risk })}`
    : `<h4>Flood risk not available</h4><p class="cap">${
        risk === null ? `The Environment Agency’s file has no entry for ${code}.` : `Flood risk for ${code} could not be loaded.`
      }</p>`;
  return `<section class="postcode-flood">${detail}${note}</section>`;
}

// The chart values and ranking table use surrounding-area figures, except exact postcode distances.
const figureOf = (s, key) => (DISTANCES.includes(key) && s.near ? s.near[key][0][1] : get(s.a, key));
const nearNote = (pair) => {
  const own = pair.filter((s) => s.near);
  if (!own.length) return "Typical for each area";
  return own.length === 2 ? "From each postcode" : `From ${spaced(own[0].code)}, typical for the other area`;
};
const nearScope = (s) => (s.near ? `from ${spaced(s.code)}` : "typical for this area");

// Sefton's flood maps come from detailed local studies and Liverpool's from the national one, so they give different answers.
const comparedFor = (pair) => COMPARED.filter((k) => k !== "flood" || !pair[0] || !pair[1] || pair[0].a.at === pair[1].a.at);

// Two parts of one long street need telling apart.
const streetLabel = ({ a, street, code, areaOnly, section }, pair) => {
  if (
    !code &&
    !areaOnly &&
    section &&
    pair.every((s) => s && !s.areaOnly && s.a === a && s.street === street && s.section) &&
    pair[0].section !== pair[1].section &&
    a.at.streets
  ) {
    const group = streetGroup(a, street, section);
    if (group) return `${street} · ${streetSectionDetail(a, group)}`;
  }
  return code
    ? spaced(code)
    : areaOnly
      ? areaName(a)
      : pair[0]?.street === pair[1]?.street && pair[0].a !== pair[1].a
        ? `${street}, ${areaName(a)}`
        : `${street} area`;
};

// A descriptive gap relative to the population standard deviation of valid small-area figures.
// A missing value or no usable variation cannot be ranked; the row can still show its figures.
function comparisonGapSize(compared, reference) {
  if (!compared.every(Number.isFinite)) return -1;
  const values = reference.filter(Number.isFinite);
  if (values.length < 2) return -1;
  const middle = sum(values) / values.length;
  const spread = Math.sqrt(sum(values.map((v) => (v - middle) ** 2)) / values.length);
  const gap = Number.isFinite(spread) && spread > 0 ? Math.abs(compared[0] - compared[1]) / spread : -1;
  return Number.isFinite(gap) ? gap : -1;
}

// The table of figures for both streets, biggest difference first, each with the gap in words.
function differences(pair, colours, names, propertyType = "all") {
  // Aggregate values belong to their source geography, not the street or postcode used to find it.
  const areaNames = pair.map(({ a }, k) => {
    const other = pair[1 - k].a;
    const label = areaName(a);
    return a.n === other.n && a.at !== other.at ? `${label}, ${a.at.name}` : label;
  });
  const points = (gap) => {
    if (!gap) return "";
    const amount = Math.round(Math.abs(gap) * 10) / 10;
    return amount
      ? `${number(amount)} percentage ${amount === 1 ? "point" : "points"} higher in`
      : "Less than 0.1 percentage points higher in";
  };
  const distanceGap = (gap) =>
    gap < 1000
      ? `${gap} m`
      : `${(gap / 1000).toLocaleString("en-GB", { minimumFractionDigits: 1, maximumFractionDigits: 2 })} km`;
  const years = (gap) => (gap ? `${Math.abs(gap).toFixed(1)} years higher in` : "");
  // The widest bar on each row, and how to describe a gap. A small gap gets no words.
  const ROWS = {
    tax: [null, (gap) => (Math.abs(gap) >= 25 ? `${money(Math.round(Math.abs(gap)))} higher in` : "")],
    btl: [100, points],
    crimes: [null, (gap) => (gap ? `${number(Math.abs(gap))} more in` : "")],
    crimeRate: [null, (gap) => (gap ? `${number(Math.abs(gap))} more per 1,000 residents in` : "")],
    crime: [100, points],
    ...Object.fromEntries(OUT_OF_100.map((k) => [k, [100, points]])),
    hurt: [null, (gap) => (gap ? `${number(Math.abs(gap))} more in` : "")],
    lifeMale: [100, years],
    lifeFemale: [100, years],
    ...Object.fromEntries(DISTANCES.map((k) => [k, [null, () => ""]])),
    take: [null, (gap) => (gap ? `${Math.abs(gap)} more in` : "")],
    ...Object.fromEntries(HOMES.map((k) => [k, [100, points]])),
    decile: [],
    price: [null, (gap) => (Math.abs(gap) >= 5000 ? `${pounds(Math.abs(gap))} higher in` : "")],
    old: [100, points],
    giga: [100, points],
    electricity: [null, (gap) => (Math.abs(gap) >= 50 ? `${kwh(Math.abs(gap))} more in` : "")],
    gas: [null, (gap) => (Math.abs(gap) >= 200 ? `${kwh(Math.abs(gap))} more in` : "")],
    flood: [null, (gap) => (Math.abs(gap) >= 0.1 ? `${show("flood", Math.abs(gap))} more in` : "")],
  };
  const row = ([key, [widest, words]]) => {
    const name = (k) => {
      const side = pair[k];
      const label =
        DISTANCES.includes(key) && side.near
          ? names[k]
          : (LIFE.includes(key) ? msoaDisplayName(side.a.x.life?.m) : null) || areaNames[k];
      return `<b style="color:${colours[k]}">${esc(label)}</b>`;
    };
    if (key === "price" && propertyType !== "all") {
      const samples = pair.map((s) => areaPriceSample(s.a, propertyType));
      const prices = samples.map(([price]) => price);
      const scope = `${MEASURES.price.name}<small>Surrounding areas · ${PROPERTY_TYPES[propertyType]}</small>`;
      const top = Math.max(...prices, 0.1);
      const figures = samples
        .map(
          ([price, count], k) =>
            `<div class="price-sample">${price === null ? `${name(k)} · ${samplePrice(samples[k])}` : bar((price / top) * 84, colours[k], samplePrice(samples[k]))}<small>${salesLabel(count)}</small></div>`,
        )
        .join("");
      const gap = prices[0] - prices[1];
      const answer = prices.includes(null)
        ? "No comparison"
        : gap
          ? `${money(Math.abs(gap))} higher in ${name(gap > 0 ? 0 : 1)}`
          : "Same";
      return `<tr><th scope="row">${scope}</th><td>${figures}</td><td>${answer}</td></tr>`;
    }
    let v = pair.map((s) => figureOf(s, key));
    if (key === "decile") {
      const ranks = pair.map((s) => compareRank(s.a));
      const levels = v
        .map((d, k) => `<div>${name(k)}${validDecile(d) ? ` · ${deprivationLevel(d)}` : ""}<br>${rankLabel(pair[k].a, d)}</div>`)
        .join("");
      const answer =
        !ranks[0] || !ranks[1] || ranks[0].total !== ranks[1].total
          ? "No comparison"
          : ranks[0].rank === ranks[1].rank
            ? "Same national rank"
            : `${name(ranks[0].rank < ranks[1].rank ? 0 : 1)} ranks as more deprived`;
      return `<tr><th scope="row">${MEASURES[key].name}</th><td>${levels}</td><td>${answer}</td></tr>`;
    }
    if (["old", "crimeRate"].includes(key) && v.includes(null))
      return `<tr><th scope="row">${MEASURES[key].unit}</th><td>${v.map((x, i) => `${name(i)} · ${show(key, x)}`).join(", ")}</td><td>No comparison</td></tr>`;
    if (v.includes(null)) return "";
    // Prices have always used the rounded displayed values for the gap.
    if (key === "price") v = v.map((x) => Math.round(x / 1000) * 1000);
    const scope =
      key === "price" || key === "flood"
        ? "<small>Surrounding areas</small>"
        : DISTANCES.includes(key)
          ? `<small>${nearNote(pair)}</small>`
          : "";
    const heading = `<th scope="row">${["old", "flood"].includes(key) ? MEASURES[key].unit : MEASURES[key].name}${scope}</th>`;
    const top = widest || Math.max(...v, 0.1);
    let gap = key === "old" || key === "tax" ? v[0] - v[1] : Math.round((v[0] - v[1]) * 10) / 10;
    let said = words(gap);
    let equal = "About the same";
    if (key === "crimeRate") {
      const shown = v.map(Math.round);
      gap = shown[0] - shown[1];
      said = words(gap);
      if (!gap) equal = v[0] === v[1] ? "Same" : "Same to displayed precision";
    } else if (DISTANCES.includes(key)) {
      const shown = v.map(displayedDistance);
      if (shown[0] === shown[1]) {
        said = "";
        equal = shown[0] ? (v[0] === v[1] ? "Same" : "Same to displayed precision") : "Both under 50 m";
      } else if (shown.includes(0)) {
        // "Under 50 m" is a bound, not a zero. Keep a measured, approximate gap.
        gap = v[0] - v[1];
        said = Math.abs(gap) < 50 ? "Less than 50 m further in" : `About ${distance(Math.abs(gap))} further in`;
      } else {
        gap = shown[0] - shown[1];
        said = `${distanceGap(Math.abs(gap))} further in`;
      }
    } else if (words === points) {
      const shown = v.map((x) => show(key, x));
      const values = shown.map((label) => Number(label.slice(0, -1)));
      if (shown[0] === shown[1]) {
        said = "";
        equal = v[0] === v[1] ? "Same" : "Same to displayed precision";
      } else if (values.every(Number.isFinite)) {
        gap = Math.round((values[0] - values[1]) * 10) / 10;
        said = points(gap);
      } else {
        // For bounded percentages (for example Over 99%), keep the approximate raw difference.
        gap = v[0] - v[1];
        said = points(gap);
        if (said && !said.startsWith("Less than")) said = `About ${said}`;
      }
    }
    return `<tr>${heading}<td>${v.map((x, k) => (COMPARE_PERCENTAGES.includes(key) ? percentageBar(key, x, colours[k], k === 1) : bar((x / top) * 84, colours[k], show(key, x)))).join("")}</td>
      <td>${said ? `${said} ${name(gap > 0 ? 0 : 1)}` : equal}</td></tr>`;
  };
  // Gaps in different units use the same area reference from either route and either side order.
  // Pool both boroughs for cross-borough pairs, counting each valid small area once.
  const areas = EVERYWHERE.filter((place) => pair.some((s) => s.a.at === place)).flatMap((place) => place.core.areas);
  const size = ([key]) => {
    const typed = key === "price" && propertyType !== "all";
    const compared = pair.map((s) => (typed ? areaPriceSample(s.a, propertyType)[0] : figureOf(s, key)));
    const reference = areas.map((a) => (typed ? areaPriceSample(a, propertyType)[0] : get(a, key)));
    return comparisonGapSize(compared, reference);
  };
  const rows = Object.entries(ROWS)
    .filter(([key]) => comparedFor(pair).includes(key))
    .map((entry) => ({ entry, size: size(entry) }))
    .sort((a, b) => b.size - a.size);
  return `<table class="diff"><tbody>${rows.map(({ entry }) => row(entry)).join("")}</tbody></table>`;
}

function compareCensus(params) {
  header("compare");
  const places = EVERYWHERE.flatMap((p) => [
    { name: p.name, code: p.name, x: p.facts.city },
    ...p.core.wards.map((w) => ({ name: w.n, code: w.c, x: w.x })),
  ]);
  const selected = ["left", "right"].map(
    (key, i) => places.find((p) => p.code === params.get(key)) || places.find((p) => p.code === EVERYWHERE[i].name),
  );
  const picker = (p, i) =>
    `<label>${i ? "Second" : "First"} council area or ward<select>${EVERYWHERE.map(
      (b) =>
        `<optgroup label="${b.name}">${places
          .filter((o) => o.x === b.facts.city || b.core.wards.some((w) => w.c === o.code))
          .map((o) => `<option value="${o.code}"${o === p ? " selected" : ""}>${esc(o.name)}</option>`)
          .join("")}</optgroup>`,
    ).join("")}</select></label>`;
  const table = (rows) =>
    censusTable(
      selected.map((p) => esc(p.name)),
      selected.map((p) => p.x.census),
      rows,
    );
  const history = EVERYWHERE.map(
    (p) =>
      `<section><h3>${p.name}</h3>${censusTable(["2001", "2011", "2021"], [...p.facts.history, p.facts.city.census], HISTORY_ROWS)}</section>`,
  ).join("");
  const languages = EVERYWHERE.map((p) => p.facts.city.languages);
  const totals = languages.map((d) => sum(Object.values(d)));
  const languageRows = Object.keys(languages[0])
    .sort((a, b) => languages[0][b] + languages[1][b] - languages[0][a] - languages[1][a])
    .map((k) => [esc(k), ...languages.map((d, i) => censusCell(d[k], totals[i]))]);
  main.innerHTML = `<div class="w census-view"><h1 tabindex="-1">Compare council areas and wards</h1>
 <p><a href="${sectionUrl("compare")}">Compare streets instead</a> · <a href="#history" class="history-link">Jump to 2001–2021</a></p>
 <h2>Census 2021</h2><div class="census-pickers">${selected.map(picker).join("")}</div>
 <h3>Households</h3>${table([...HOUSEHOLD_ROWS, ...HISTORY_ROWS])}
 <p class="cap">Categories overlap. A spare bedroom is one above the Census bedroom standard. Ward figures use the ONS best fit of Census output areas.</p>
 <h3>General health</h3><p class="cap">Self-reported in 2021, not a diagnosis. Older populations tend to report worse health.</p>${table(GENERAL_HEALTH_ROWS)}
 <details class="more"><summary>Age-standardised general health by council area</summary>
 ${healthPercentages(
   EVERYWHERE.map((p) => p.name),
   EVERYWHERE.map((p) => p.facts.city.healthStandardised),
 )}
 <p class="cap">Adjusted to allow for each population’s age profile. ONS publishes these percentages for whole council areas, not small areas or wards.</p></details>
 <h3>Disability and unpaid care</h3>${table(HEALTH_ROWS)}
 <details class="more"><summary>Religion</summary>${table(FAITH_ROWS)}</details>
 <h2 id="history" tabindex="-1">How council areas changed, 2001–2021</h2>
 <p>Each figure is a share of households across its council area. Ward boundaries changed, so the three censuses are compared for whole council areas only.</p>${history}
 <p class="cap">Ownership excludes shared ownership. Private renting here covers private landlords and letting agencies only.</p>
 <details class="more"><summary>Main languages by council area, 2021</summary><p>Residents aged three and over.</p><div class="wide census-table">${grid(["Main language", ...EVERYWHERE.map((p) => p.name)], languageRows)}</div></details>
 <p class="src">Office for National Statistics · <a href="${sectionUrl("sources")}">Sources and definitions</a></p></div>`;
  const selects = [...main.querySelectorAll(".census-pickers select")];
  selects.forEach(
    (el) =>
      (el.onchange = () => go(sectionUrl("census", new URLSearchParams({ left: selects[0].value, right: selects[1].value })))),
  );
  $(".history-link").onclick = (e) => {
    e.preventDefault();
    e.stopPropagation();
    $("#history").focus();
    $("#history").scrollIntoView();
  };
  return "Compare Liverpool and Sefton council areas and wards | Census 2001–2021 | Open Liverpool";
}
