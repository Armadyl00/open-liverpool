/* A street and the small area around it. */
function area(code, params) {
  const a = core.areas.find((x) => x.c === code);
  if (!a) return missing();
  const i = core.areas.indexOf(a);
  note = note && isHere(note.url) ? note : null;
  const postcode = note?.code ? note : null; // without a code, only its ward is still known
  const w = note ? note.codeWard : params.has("areaOnly") ? wardKept(a, history.state?.ward) : wardOf(a);
  if (w !== wardOf(a)) history.replaceState({ ...history.state, ward: w.c }, "", location.href);
  const street = streetIn(a, params.get("street"));
  if (!street) return missing();
  const section = params.get("section");
  const schools = inspectedSchools().filter((s) => core.wards[s.w] === w);
  const lists = { schools, gps: facts.gps.filter((s) => s.i === i) }; // rows that list places instead of giving one figure
  const place = (k) => (MEASURES[k].ward ? w : a); // some figures are only counted by ward
  const own = (k) => DISTANCES.includes(k) && postcode?.near?.[k]; // measured from the postcode, not typical of the area
  const postcodeFlood = (k) => k === "flood" && postcode; // the postcode’s own risk, including missing data
  const figure = (k) => (own(k) ? postcode.near[k][0][1] : get(place(k), k));
  const requested = params.get("show");
  const known = (k) => {
    if (["old", "tax", "electricity", "gas", "crimeRate"].includes(k)) return true;
    if (k === "schools" && requested === k) return true; // keep the Local tab even if the ward has no schools listed
    return lists[k] ? lists[k].length : MEASURES[k].value && get(place(k), k) !== null;
  };
  const keysOf = (p) => PARTS[p][1].filter(known);
  const keys = Object.keys(PARTS).flatMap(keysOf);
  let key = keys.includes(requested) ? requested : "alone";
  let part = partOf(key);
  let shaded = false;
  const byWard = () => lists[key] || MEASURES[key].ward; // so there is nothing to show for the areas around it
  const areaOnly = params.has("areaOnly") || !!postcode;
  const heading = areaOnly ? areaName(a) : street;
  const wardLink = `<a href="${wardUrl(w)}">${esc(w.n)} ward</a>, ${borough.name}`;
  const locationText = postcode
    ? `Includes ${spaced(postcode.code)} · ${wardLink}`
    : `${a.n === street ? "Local area" : esc(areaName(a))} · ${wardLink}`;
  const unavailable = requested && key !== requested && Object.hasOwn(MEASURES, requested);

  const NAMES = {
    decile: "Deprivation in England",
    schools: "Schools",
    gps: "GP surgeries",
  };
  const name = (k) =>
    (NAMES[k] || MEASURES[k].name) +
    (k === "crime" ? `<small>${WHEN.outcomes}</small>` : "") +
    (k === "claims" ? "<small>claimants per 100 residents aged 16–64</small>" : "") +
    (DISTANCES.includes(k) ? `<small>${own(k) ? `From ${spaced(postcode.code)}` : "Typical for this area"}</small>` : "") +
    (k === "flood"
      ? `<small>${postcodeFlood(k) ? `At ${spaced(postcode.code)}` : "Per postcode with data in this area"}</small>`
      : "") +
    (LIFE.includes(k) ? `<small class="life">Wider neighbourhood: ${esc(a.x.life.m[1])}</small>` : "") +
    (k === "schools" || MEASURES[k].ward ? `<small>In all of ${esc(w.n)} ward</small>` : "");
  // The bar in the table, with a line for the borough.
  function meter(k) {
    if (k === "decile") return `<td colspan="2">${levelBoxes(get(a, k))}</td>`;
    if (postcodeFlood(k)) return `<td class="meter"></td><td class="city"></td>`;
    if (lists[k]) return `<td class="meter"></td><td class="city"></td>`;
    const v = figure(k);
    if (v === null) return `<td class="meter"></td><td class="city">${show(k, cityGet(k))}</td>`;
    const average = {
      take: [core.areas.length, "an area"],
      fires: [core.areas.length, "an area"],
      bets: [core.wards.length, "a ward"],
    }[k];
    // The city centre has a third of all searches, so an average would make every other ward look low.
    const city =
      k === "stops" ? typicalStops() : k === "hurt" ? typicalHurt(core.areas) : cityGet(k) / (average ? average[0] : 1);
    if (k === "resale") {
      // Prices can fall as well as rise, so this bar starts some way in.
      const at = (x) => ((Math.min(130, x) + 40) / 170) * 100;
      return `<td class="meter"><div><i style="left:${at(Math.min(0, v))}%;width:${at(Math.max(0, v)) - at(Math.min(0, v))}%"></i>
        <s style="left:${at(0)}%"></s><u style="left:${at(city)}%"></u></div></td><td class="city">${show(k, city)}</td>`;
    }
    const top =
      {
        price: Math.max(v, city) * 1.05,
        tax: Math.max(v, city) * 1.05,
        hurt: Math.max(40, v),
        ...Object.fromEntries(DISTANCES.map((d) => [d, Math.max(2000, v, city)])),
        take: Math.max(10, v),
        fires: Math.max(30, v),
        flood: Math.max(v, city) * 1.05,
        electricity: Math.max(v, city) * 1.05,
        gas: Math.max(v, city) * 1.05,
        claims: Math.max(12, v),
        bets: Math.max(10, v),
        stops: Math.max(v, city) * 1.05,
      }[k] || 100;
    const width = (Math.min(top, Math.max(0, v)) / top) * 100;
    return `<td class="meter"><div><i style="width:${width}%"></i><u style="left:${(city / top) * 100}%"></u></div></td>
      <td class="city">${k === "stops" ? `${number(city)} in a typical ward` : k === "hurt" ? `${city} in a typical area` : average ? `${city.toFixed(1)} ${average[1]}` : show(k, city)}</td>`;
  }
  const row = (k) => `<tr data-key="${k}"><th scope="row"><button>${name(k)}</button></th>
    <td class="here">${lists[k] ? lists[k].length || "None listed" : postcodeFlood(k) ? (postcode.risk ? `${floodLevel(postcode.risk)} risk` : "Not available") : show(k, figure(k))}</td>${meter(k)}</tr>`;

  header("area", postcode ? spaced(postcode.code) : areaOnly ? "" : street);
  main.innerHTML = `<div class="hero">
      <div class="map" role="region" aria-label="Map of ${esc(street)} and nearby streets"></div>
      <div class="title"><h1 tabindex="-1">${esc(heading)}</h1><p class="mute">${locationText}</p>
        ${wardOf(a) !== w ? `<p class="postcode-note">This area also crosses into <a href="${wardUrl(wardOf(a))}">${esc(wardOf(a).n)} ward</a>. Ward figures below use your postcode.</p>` : ""}
        ${params.has("streetOnly") ? '<p class="postcode-note">We matched the street only. Enter a full postcode to find your part of the street.</p>' : ""}
        ${unavailable ? `<p class="postcode-note">${MEASURES[requested].name} is unavailable for this area.</p>` : ""}
        <p class="save-action"><button type="button" class="save-place" aria-pressed="false">Save ${areaOnly ? "area" : "street"}</button><span class="saved-status" role="status"></span></p>
        <div class="summary area-summary"><strong class="scope">Area on the map</strong>
        <p>${summary(a)}</p><p class="src">Census 2021 · Sales ${WHEN.salesShort}</p></div>
        <div class="summary deprivation-summary" hidden><strong class="scope">Area on the map</strong>
        <p><b>${deprivationLevel(get(a, "decile"))} deprivation.</b> ${deprivationDescription(get(a, "decile"))}.</p>
        <p class="src">${source("decile")}</p></div></div>
      <button class="shade" aria-pressed="false">Colour nearby areas</button><div class="shadekey" hidden></div>
      <svg class="where" viewBox="0 0 100 100" role="img" aria-label="Where this is in ${borough.name}"></svg></div>
    <section class="w onstreet" hidden></section>
    <div class="w around"><h2>${esc(areaName(a))}</h2>
      <p class="cap">These figures cover the area outlined on the map.</p>
      <details class="more parts" hidden></details></div>
    ${partTabs()}
    <div id="part" role="tabpanel" tabindex="-1"><div class="w charted"></div>
      <div class="w split"><div><table class="sheet">
        <thead><tr><th><span class="hide">Figure</span></th><th>Here</th><td class="meter"></td>
          <th><span class="mark">${borough.name}</span></th></tr></thead>
        <tbody></tbody></table><div class="extra"></div></div>
      <section class="detail" aria-live="polite"></section></div></div>
    <div class="w"><p class="actions"><a class="btn with">Compare with another street</a>
        <button class="btn plain shot">Make a picture</button><button class="btn plain copy">Copy link</button></p>
      <details class="more nextdoor"></details><details class="more streets names" hidden></details></div>`;
  const saveButton = $(".save-place");
  if (areaOnly) savePlaceButton(saveButton, a, "area");
  else {
    // Never save an unresolved section as a particular published street.
    saveButton.disabled = true;
    const bindSave = () => {
      if (!saveButton.isConnected) return;
      const group = a.at.streets && streetGroup(a, street, section);
      if (group) {
        savePlaceButton(saveButton, a, "street", street, group.section, group.section && streetSectionDetail(a, group));
      } else {
        saveButton.textContent = "Save area";
        savePlaceButton(saveButton, a, "area");
      }
      saveButton.disabled = false;
    };
    loadStreets(a.at).then(bindSave, bindSave);
  }
  locator($(".where"), a);
  copyButton($(".copy"));
  showStreets($(".streets"), a);
  if (!areaOnly) onStreet($(".onstreet"), a, street, section);
  areaSize($(".around .cap"), a);

  const compareLink = $("#top nav a");
  for (const link of [compareLink, $(".with")])
    link.addEventListener("click", (e) => {
      if (!ordinaryClick(e)) return;
      const notes = [w === wardOf(a) ? postcode : { ...postcode, a, codeWard: w }, null];
      e.preventDefault();
      go(e.currentTarget.getAttribute("href"), comparisonEntry(notes));
    });
  const phone = innerWidth <= 760;
  const view = {
    kind: "area",
    selected: [{ i, colour: BLUE }],
    names: [street],
  };
  const pad = phone ? [24, 18] : [45, 36];
  const m = addMap($(".hero .map"), view, {
    box: () => a.box,
    low: phone ? 50 : 0,
    pad,
    padLeft: 350,
    max: 16.25,
  });
  addStreets(m);
  addHomes(m, a);
  pickable(
    m,
    () => core.areas.filter((x) => x !== a),
    (x) => go(placeUrl(x, key)),
    (x) => (byWard() ? esc(areaName(x)) : `${esc(areaName(x))} <b>${show(key, get(x, key))}</b>`),
  );

  // Shows one of the four parts: its charts, then a table of its other figures.
  function openPart() {
    markTab(part);
    $(".charted").innerHTML = CHARTS_OF[part]?.(a) || "";
    const detail = $(".detail");
    $(".split").append(detail); // out of the table, which is about to be replaced
    $(".sheet tbody").innerHTML = keysOf(part)
      .filter((k) => !CHARTED.includes(k))
      .map(row)
      .join("");
    $(".extra").innerHTML = part === "local" ? localFood(a, street) : part === "homes" ? homeChecks(a.at) : "";
    if (part === "local") $(".extra").append(busSection(a, postcode));
    if (part === "local" || part === "homes") $(".extra").insertAdjacentHTML("beforeend", localIndicators(a, part));
    if (part === "homes")
      $(".extra").append(epcSection(a.at, a), lhaSection(a, postcode), affordabilitySection(a.at, a.x.life.m));
    main.querySelectorAll(".sheet tr[data-key]").forEach((r) => r.addEventListener("click", () => open(r.dataset.key)));
  }
  function fill() {
    $(".area-summary").hidden = key === "decile";
    $(".deprivation-summary").hidden = key !== "decile";
    main.querySelectorAll(".sheet tr[data-key]").forEach((r) => {
      r.classList.toggle("on", r.dataset.key === key);
      $("button", r).setAttribute("aria-pressed", r.dataset.key === key);
    });
    $(".detail").hidden = CHARTED.includes(key);
    placeDetail();
    const then = HISTORY_BASE[key] ? a.x.census2011 : null;
    if (!CHARTED.includes(key))
      $(".detail").innerHTML = `${(DETAILS[key] || shareOfHomes)(a, { i, key, then, ward: w, postcode, ...lists })}
      <p class="src">${key === "schools" ? "Ofsted" : source(key)}${then === null ? "" : ", Census 2011"}</p>`;
    if (key === "flood") showFloodCoverage($(".detail .flood-coverage"), a.at, ([, area]) => area === a);
    if (key === "gps") bindGpAppointments($(".detail"), lists.gps, a.at);
    if (key === "decile") showDeprivationDomains($(".deprivation-domains"), a, i);
    bindTrends($(".detail"));
    if (!areaOnly) roadAreas($(".parts"), a, street, key, section);
    compareLink.href = $(".with").href = compareUrl(
      [{ a, street, areaOnly, section, numberIgnored: params.has("streetOnly") }, null],
      COMPARED.includes(key) ? key : "nocar",
    );
    $(".btn.shot").hidden = !PICTURED.includes(key);
    const noNearby = byWard() || MEASURES[key].noMap;
    $(".shade").hidden = $(".nextdoor").hidden = Boolean(noNearby);
    if (noNearby) shaded = false;
    else $(".nextdoor").innerHTML = nextDoor(a, street, key);
    const split = [...HOMES, ...OUT_OF_100, "old"].includes(key) ? nearbySplit(a, key) : undefined;
    view.colour = shaded ? colour(key, split) : null;
    $(".shade").setAttribute("aria-pressed", shaded);
    $(".shadekey").hidden = !shaded;
    $(".shadekey").innerHTML = MEASURES[key].noMap ? "" : legend(key, split);
    m.layer.redraw();
  }
  $(".btn.shot").addEventListener("click", () => openPicture(a, street, key));
  $(".shade").addEventListener("click", () => {
    shaded = !shaded;
    fill();
  });
  function open(k) {
    key = k;
    const p = new URLSearchParams(street === a.n ? {} : { street });
    if (section) p.set("section", section);
    if (areaOnly) p.set("areaOnly", "1");
    if (params.has("streetOnly")) p.set("streetOnly", "1");
    p.set("show", key);
    if (key === "resale") p.set("period", resaleSpan);
    history.replaceState(history.state, "", `${areaUrl(a)}?${p}`);
    if (note) note.url = window.location.href;
    fill();
  }
  bindTabs((p) => {
    part = p;
    openPart();
    open(keysOf(p)[0]);
  });
  openPart();
  fill();
  return `${heading}, ${borough.name} | Open Liverpool`;
}

// Any recorded sale gives a price. The number of sales behind it is always beside it, so readers can judge it.
function streetPrice(sales, price, standard, flats, addresses, shared = false) {
  if (!sales) return '<p class="value">No sales independently matched</p>';
  const matches = `${number(sales)} residential ${sales === 1 ? "sale" : "sales"} matched.`;
  const used = standard || sales; // with no standard sales, the price comes from the others
  const value =
    used === 1
      ? `${flats ? "Flat sold" : "Sold"} for ${money(price)}`
      : flats
        ? `${shared ? money(price) : pounds(price)} median flat price`
        : `${shared ? money(price) : pounds(price)} ${shared ? "shared-area" : "street"} median`;
  const others = "a repossession, or a buy-to-let or company purchase";
  const basis = !standard
    ? sales === 1
      ? `It was ${others}.`
      : `Each was ${others}.`
    : sales === 1
      ? ""
      : `The price uses ${standard === 1 ? "the only standard sale" : `${number(standard)} standard sales`}.`;
  const at = addresses ? ` All ${number(used)} sales are at ${addresses} ${addresses === 1 ? "address" : "addresses"}.` : "";
  return `<p class="value">${value}</p><p>${matches} ${basis}${at}</p>`;
}

// A shared cohort is already counted in its area and borough. Never attribute it to a physical street section.
function sharedStreetDetail(place, shared) {
  if (shared === null) return '<p class="cap">Shared-area sales detail unavailable.</p>';
  return shared
    .map(
      ([area, , row]) =>
        `<div class="shared-street-sales"><p><b>Shared-area sales · ${esc(areaName(place.core.areas[area]))}</b></p>${streetPrice(row[0], row[1], row[3], row[4], row[5], true)}<p class="cap">No individual section assigned. Not an additional section count.</p></div>`,
    )
    .join("");
}

// What is known about the street itself, along its whole length, rather than the areas it runs through.
function onStreet(el, a, street, section) {
  const mine = turn;
  const fill = async () => {
    if (mine !== turn) return;
    const candidates = streetCandidates(a, street, section);
    if (!candidates.length && !section) return;
    const found = candidates.length === 1 ? candidates[0] : null;
    const rows = OL.store[`${a.at.path}onstreet`];
    const shared = candidates.length ? await sharedStreetSales(a.at, rows, candidates) : [];
    if (mine !== turn || !el.isConnected) return;
    const extra = sharedStreetDetail(a.at, shared);
    if (!found) {
      el.innerHTML = `<h2>On ${esc(street)}</h2><p>Street sales unavailable. No unique match for this street section.</p>${extra}<p class="src">HM Land Registry, ${WHEN.salesShort}</p>`;
      el.hidden = false;
      return;
    }
    const [sales, price, food, standard, flats, addresses] = rows[found.row];
    const homes = `<div>${shared?.length && sales ? "<p>Independently matched street sales</p>" : ""}${streetPrice(sales, price, standard, flats, addresses)}${extra}<p class="src">HM Land Registry, ${WHEN.salesShort}</p></div>`;
    const places = food
      ? `<div><p class="value">${number(food)} food ${food === 1 ? "business" : "businesses"}</p>
      <p><a href="${esc(foodUrl(street))}">${food === 1 ? "See its hygiene rating" : "See their hygiene ratings"}</a></p>
      <p class="src">Food Standards Agency, ${day(facts.city.foodDate)}</p></div>`
      : "";
    el.innerHTML = `<h2>On ${esc(street)}</h2><div class="cards">${homes}${places}</div>
      <p class="cap">Matched by street name across ${borough.name}. Recent sales can take months to appear.</p>`;
    el.hidden = false;
  };
  Promise.all([loadStreets(a.at), OL.load(`${a.at.path}onstreet`)])
    .then(fill)
    .catch(() => {});
}
// Says how much ground the area covers, as its name alone can suggest a single street.
function areaSize(el, a) {
  const mine = turn;
  loadStreets(a.at).then(
    () => {
      const n = a.at.streets.filter((s) => s.areas.includes(a)).length;
      if (mine !== turn || n < 2) return;
      $(".scope").textContent = `Map area · ${number(n)} streets`;
      el.textContent = `These figures cover the outline on the map, which takes in all or part of ${n} streets.`;
    },
    () => {},
  );
}

// Look up flood risk and measure distances from the searched postcode on this device.
async function findNearest(found) {
  const place = found.a.at;
  found.near = {};
  try {
    await loadStreets(place);
  } catch {
    return; // the page then shows what is typical of the area, and says so
  }
  const at = place.codes.findIndex(([c]) => c === found.code);
  if (at < 0) return;
  const [points, flood] = await Promise.allSettled([OL.load(`${place.path}points`), OL.load(`${place.path}floodrisk`)]);
  const risk = flood.status === "fulfilled" ? OL.store[`${place.path}floodrisk`][at] : undefined; // 0 for no address at risk, null if the source has no entry
  found.risk = risk === 0 ? [0, 0, 0] : risk;
  if (points.status === "rejected") return;
  const [e, n] = [0, 3].map((k) => parseInt(OL.store[`${place.path}points`].substr(at * 6 + k, 3), 36));
  Object.entries({ market: place.facts.markets, ...place.facts.services }).forEach(([kind, all]) => {
    found.near[kind] = all.map((s, j) => [j, Math.hypot(s.e - e, s.s - n)]).sort((a, b) => a[1] - b[1]);
  });
}
function marketsFrom({ code, near: { market: near } }) {
  const discount = near.find(([j]) => facts.markets[j].cheap);
  return `<h2>${distance(near[0][1])} from ${spaced(code)} to ${marketName(near[0][0])}</h2>
    ${marketTable([...near.slice(0, 5), ...near.slice(5).filter((s) => s === discount)], spaced(code))}`;
}

const serviceDetail =
  (kind) =>
  ({ x }, { postcode }) => {
    const near = postcode?.near?.[kind];
    const [first] = near || [];
    return `<h2>${
      near
        ? `${distance(first[1])} from ${spaced(postcode.code)} to ${serviceName(kind, first[0])}`
        : `Typically ${distance(x[kind])} to the nearest ${SERVICE_WORDS[kind][1]}`
    }</h2>
    ${near ? "" : hereAndCity(kind, x[kind])}
    ${near ? serviceTable(kind, near.slice(0, 3), spaced(postcode.code)) : serviceTable(kind, x.near[kind], "Typical distance")}
    <p class="cap">These are straight lines from the middle of each postcode, so the walk will be longer. ${MEASURES[kind].explain}</p>`;
  };

// On narrow screens the detail opens under its row. On wide ones it sits beside the table.
function placeDetail() {
  const detail = $(".detail");
  const old = $(".sheet .open");
  if (innerWidth <= 1000 && $(".sheet tr.on")) {
    const under = document.createElement("tr");
    under.className = "open";
    under.innerHTML = '<td colspan="4"></td>';
    under.firstChild.append(detail);
    $(".sheet tr.on").after(under);
  } else $(".split").append(detail);
  if (old) old.remove();
}

function nextDoor(a, street, key) {
  const order = (x) => (key === "decile" ? -1 : 1) * get(x, key);
  const list = [a, ...neighbours(a)].filter((x) => get(x, key) !== null).sort((x, y) => order(y) - order(x));
  const top = COUNTED.includes(key) ? Math.max(...list.map((x) => get(x, key))) || 1 : 100;
  const row = (x) => {
    const v = get(x, key);
    const name = x === a ? `<b>${esc(street)} area</b>` : `<a href="${placeUrl(x, key)}">${esc(areaName(x))}</a>`;
    const width = (Math.max(0, v) / top) * 80;
    return `<li${x === a ? ' class="me"' : ""}>${name}${
      key === "decile" ? `<span>${show(key, v)}</span>` : bar(width, x === a ? BLUE : GREY, show(key, v))
    }</li>`;
  };
  return `<summary>${MEASURES[key].name}: next-door areas</summary><ol class="rank">${list.map(row).join("")}</ol>`;
}

// ---------- the detail beside each row ----------
function hereAndCity(key, here) {
  const city = cityGet(key);
  const width = (v) => (v / Math.max(here, city)) * 70;
  return labelledBar("Here", width(here), BLUE, show(key, here)) + labelledBar(borough.name, width(city), GREY, show(key, city));
}
// Shoplifting is rarely solved and drug crimes usually are, so this is the figure the area's own mix of crimes would give.
const usualCrime = ({ outcomeTypes, outcomeCrimes }) =>
  Math.round(sum(outcomeTypes.map(([kind, all]) => all * facts.city.outcomeTypes[kind][2])) / outcomeCrimes);
function shareOfHomes(a, { key, then }) {
  const v = get(a, key);
  const heading = `<h2>${HISTORY_BASE[key] ? tenth(v) : show(key, v)} of homes ${MEASURES[key].house}</h2>`;
  const base = HISTORY_BASE[key];
  if (!base) return heading + terrace(v, 25);
  const current = terrace(v, 25, `2021 · ${number(a.x.census[base])} households`);
  if (!then)
    return heading + current + '<p class="cap">The 2011 area was split, so there’s no comparable figure for this boundary.</p>';
  const previous = (100 * then[key]) / then[base];
  return heading + current + terrace(previous, 25, `2011 <b>${tenth(previous)}</b> · ${number(then[base])} households`);
}
function energyDetail(key, x) {
  if (!x[key])
    return `<h2>No published ${key} use figure</h2><p>The source has no allocated consumption figure for this area. This does not establish zero use or no connections.</p>${energyBills()}`;
  const [used, meters] = x[key];
  return `<h2>Typical annual ${key} use: ${kwh(used)}</h2>
    <p class="cap">The middle of ${number(meters)} consuming domestic ${key} meters. Meters with zero or missing consumption are excluded.</p>${hereAndCity(key, used)}
    ${labelledBar("England", (facts.city[`${key}England`] / Math.max(used, cityGet(key))) * 70, GREY, kwh(facts.city[`${key}England`]))}${energyBills()}`;
}
const DETAILS = {
  tax(a) {
    const known = (x) => x.bandCounts.reduce((sum, n) => (n === null ? sum : sum + n), 0);
    const cell = (x, i) => {
      const n = x.bandCounts[i];
      if (n === null) return "Suppressed";
      if (!n) return "0";
      const pct = (100 * n) / known(x);
      return `${number(n)} (${pct < 0.1 ? "&lt;0.1%" : tenth(pct)})`;
    };
    const rows = facts.city.bills.map((bill, i) => ["ABCDEFGH"[i], money(Math.round(bill)), cell(a.x, i), cell(facts.city, i)]);
    const coverage = (x) => `${number(known(x))} in published bands, ${number(x.bandTotal)} total`;
    const share = a.x.tax
      ? `<p class="cap">That is ${tenth(a.x.tax)} of what a typical home here sells for. Across ${borough.name} it is ${tenth(facts.city.tax)}.</p>`
      : "";
    const parishes = borough.parishes ? `<p class="cap">${borough.parishes}</p>` : "";
    const estimate =
      a.x.bill === null
        ? "<h2>No published band weights</h2>"
        : `<h2>${money(Math.round(a.x.bill))} estimated average before discounts</h2>${hereAndCity("tax", a.x.bill)}`;
    return `${estimate}${share}${parishes}${grid(
      ["Band", "2026/27 bill", "Homes here", borough.name],
      rows,
    )}<p class="cap">Here: ${coverage(a.x)}. ${borough.name}: ${coverage(facts.city)}. Shares and estimates use published band counts. Suppressed counts are excluded. Counts are rounded independently to tens.</p>`;
  },
  price(a) {
    const [now, sales, then, thenSales, types] = a.sold;
    const line = (label, v, n) =>
      labelledBar(label, (v / Math.max(now, then || 0)) * 66, BLUE, pounds(v), `${n} standard ${n === 1 ? "sale" : "sales"}`);
    const kinds = Object.entries({
      T: "Terraced",
      S: "Semi-detached",
      D: "Detached",
      F: "Flat",
    }).filter(([k]) => types[k][0] !== null);
    const table = grid(
      [WHEN.salesYears, "Here", "Sales here", borough.name],
      kinds.map(([k, name]) => [name, pounds(types[k][0]), number(types[k][1]), pounds(core.citySold[4][k][0])]),
    );
    return `<h2>${pounds(now)} typical sold price</h2>${then ? line(WHEN.salesYearsBefore, then, thenSales) : ""}${line(WHEN.salesYears, now, sales)}
      ${kinds.length ? table : ""}${newBuilds(a.x)}${priceHistory(a)}
      <p class="cap"><a href="${topicUrl("price", a.at)}">See the official UK House Price Index for ${borough.name}</a> (borough-wide).</p>`;
  },
  resale: (_, { ward }) => `<h2>What homes in ${esc(ward.n)} sold for when resold</h2>${WARD_TABLES.resale(ward)}`,
  stops: (_, { ward }) => `<h2>${number(ward.x.stopCount)} stop and searches in ${esc(ward.n)}</h2>${WARD_TABLES.stops(ward)}`,
  btl: ({ x }) => `<h2>${x.btlSales} of ${x.sales} homes sold were bought by landlords or companies, or were repossessed</h2>
    ${terrace(x.btl, 25)}${hereAndCity("btl", x.btl)}`,
  old({ age }) {
    return `<h2>When homes of known age were built</h2>${houseAges(age, 25)}`;
  },
  giga: ({ x }) => `<h2>${show("giga", x.giga)} of homes ${MEASURES.giga.house}</h2>${terrace(x.giga, 25)}
    <p class="cap">${MEASURES.giga.explain}</p>${slowHomes(x)}`,
  flood({ x }, { postcode }) {
    const note = `<p class="cap">${MEASURES.flood.explain} ${FLOOD_LINK}.</p>`;
    if (postcode?.risk) {
      const some = postcode.risk.some(Boolean);
      return `<h2>${floodLevel(postcode.risk)} risk of flooding at ${spaced(postcode.code)}</h2>${
        some
          ? `<p class="cap">This is the highest risk any address there has. Others can be lower.</p>${floodTable({ risk: postcode.risk })}`
          : "<p>No address there has a yearly chance of 1 in 1,000 or more.</p>"
      }${note}`;
    }
    const missing = !postcode
      ? ""
      : postcode.risk === null
        ? `<p class="cap">The Environment Agency’s file has no entry for ${spaced(postcode.code)}.</p>`
        : `<p class="cap">Flood risk for ${spaced(postcode.code)} could not be loaded.</p>`;
    const average = `${show("flood", x.floodEach)} addresses at medium or high risk of flooding per postcode with data`;
    return `${
      postcode
        ? `<h2>Flood risk not available</h2>${missing}<h3>Surrounding area: ${average}</h3>`
        : `<h2>${average}</h2>
      <p class="cap">Search for a full postcode to see if it is at high, medium or low risk.</p>`
    }
      <p class="cap flood-coverage"></p>${note}<h3>In the whole area</h3>${floodTable(x)}`;
  },
  electricity: ({ x }) => energyDetail("electricity", x),
  gas: ({ x }) => energyDetail("gas", x),
  lifeMale: (a) => `<h2>Male life expectancy</h2>${lifePanel(a, "lifeMale")}`,
  lifeFemale: (a) => `<h2>Female life expectancy</h2>${lifePanel(a, "lifeFemale")}`,
  claims: (_, { ward }) =>
    `<h2>${number(ward.x.claimants)} people claiming in ${esc(ward.n)}</h2>${WARD_TABLES.claims(ward)}<p class="cap">${MEASURES.claims.explain}</p>`,
  crime: ({ x }) =>
    `<h2>${x.crime}% closed with no suspect identified</h2>
    <p class="cap">Of ${number(x.outcomeCrimes)} crimes recorded from ${WHEN.outcomes}. We allow six months for outcomes.</p>
    <p class="cap">The same mix of crimes across ${borough.name} would give ${usualCrime(x)}%.</p>${grid(
      ["", "Crimes", "No suspect identified"],
      [...x.outcomeTypes].sort((p, q) => q[1] - p[1]).map(([kind, all, none]) => [facts.city.outcomeTypes[kind][0], all, none]),
    )}`,
  fires: ({ x }) =>
    `<h2>${x.fires || "No"} outdoor fire${x.fires === 1 ? "" : "s"} recorded as deliberate in three years</h2>${x.fires ? burnedTable(x.burned) : ""}`,
  hurt: ({ x }) =>
    `<h2>${x.hurt ? number(x.hurt) : "No"} ${x.hurt === 1 ? "person" : "people"} hurt on the roads in three years</h2>
    <p class="cap">${x.hurt ? `${x.hurtBadly || "None"} of them ${x.hurtBadly === 1 ? "was" : "were"} killed or seriously hurt. ` : ""}This covers roads in this area and around its edge.</p>
    ${x.hurt ? roadTable(x) : ""}`,
  market: ({ x }, { postcode }) => `${
    postcode?.near?.market
      ? marketsFrom(postcode)
      : `<h2>Typically ${distance(x.market)} to the nearest supermarket</h2>
      ${hereAndCity("market", x.market)}
      ${marketTable(x.markets, "Typical distance")}
      <p class="cap">The nearest Aldi or Lidl is typically ${distance(x.discount)} away. Across ${borough.name} it is ${distance(facts.city.discount)}.</p>`
  }
    <p class="cap">${MEASURES.market.explain} Independent shops and smaller branches aren’t included.</p>`,
  ...Object.fromEntries(SERVICES.map((kind) => [kind, serviceDetail(kind)])),
  take({ x }) {
    if (!x.take) return "<h2>No takeaways</h2>";
    const rating = (r) => (r === "-" ? "Not rated yet" : `${r} out of 5`);
    return `<h2>${x.take} takeaway${x.take > 1 ? "s" : ""}</h2>${grid(
      ["", "Hygiene rating", "Rated"],
      x.shops.map((s) => [business(s), rating(s[1]), day(s[2])]),
    )}`;
  },
  bets: (_, { ward }) =>
    `<h2>${ward.x.bets || "No"} betting shop${ward.x.bets === 1 ? "" : "s"} on the register in ${esc(ward.n)}</h2>${WARD_TABLES.bets(ward)}`,
  schools: (_, { schools, ward }) => `${schoolMeals(schools, ward.n)}${ofsted(schools)}`,
  gps: (a, { gps }) => `<h2>GP surgeries</h2>${gpTable(gps)}${gpAppointments(gps)}`,
  decile: (a, { i }) => `<h2>${deprivationLevel(get(a, "decile"))} deprivation</h2>
    <p>${deprivationDescription(get(a, "decile"))}. This covers the neighbourhood outlined on the map. Nearby streets can fall into different neighbourhoods, even within the same ward.</p>
    <p class="cap">National rank ${number(facts.rank[i])} of ${number(facts.ranked)}. Rank 1 is most deprived.</p>
    <p><b>${borough.name}’s areas at each level</b></p>
    ${deprivationChart(get(a, "decile"))}
    <section class="deprivation-domains" aria-live="polite"><h3>What makes up the deprivation ranking?</h3><div class="domain-table">Loading the seven domains…</div></section>`,
};

function localIndicators(a, part) {
  const data = a.at.indicators;
  if (!data) return '<p class="cap">Additional local figures unavailable.</p>';
  if (part === "local") {
    const values = data.areas[a.c];
    if (!values) return "";
    const [no2, pm, tue, sat, sun] = values;
    return `<section class="indicators"><h2>Bus trips within 400 m</h2>
 <p>Tuesday 5 Jan <b>${tue}</b> · Saturday 9 Jan <b>${sat}</b> · Sunday 10 Jan <b>${sun}</b></p>
 <p class="cap">January 2027 timetable. Median daily trips across postcode centres, counting each trip once within 400 m in a straight line. Includes both directions at Merseyside stops. This is a distinct-trip area median, not departure frequency at a single stop. Actual services may vary.</p>
 <h2>Air quality</h2><p>Nitrogen dioxide <b>${no2} µg/m³</b> · Fine particles (PM₂.₅) <b>${pm} µg/m³</b></p>
 <p class="cap">Defra 2025 modelled annual background concentrations. Average of 1 km grid values at postcode centres. Roadside levels can differ.</p></section>`;
  }
  const [all, one, two, three, four] = data.rent;
  return `<section class="indicators"><h2>Private rents in ${esc(a.at.name)}</h2>
 <p>Average monthly rent <b>${money(all)}</b></p>
 <p>1 bedroom <b>${money(one)}</b> · 2 bedrooms <b>${money(two)}</b> · 3 bedrooms <b>${money(three)}</b> · 4 or more <b>${money(four)}</b></p>
 <p class="cap">ONS, November 2026. New and existing tenancies across the borough.</p></section>`;
}

// Use the same official neighbourhood identity for the domain table, regardless of the street name.
async function showDeprivationDomains(section, area, i) {
  const box = $(".domain-table", section);
  try {
    const data = await OL.load(area.at.path + "deprivation-domains");
    if (!section.isConnected) return;
    const row = data.areas[area.c];
    if (
      !row ||
      data.year !== 2025 ||
      data.ranked !== facts.ranked ||
      row.overall[0] !== facts.rank[i] ||
      row.overall[1] !== get(area, "decile")
    ) {
      throw new Error("Deprivation edition mismatch");
    }
    const names = [
      "Income",
      "Employment",
      "Education, skills and training",
      "Health and disability",
      "Crime",
      "Barriers to housing and services",
      "Living environment",
    ];
    if (row.domains.length !== names.length) throw new Error("Incomplete deprivation domains");
    box.innerHTML = `<p class="cap">Seven separate national rankings for the same neighbourhood. Decile 1 is the most deprived 10%.</p>
      ${grid(
        ["Domain", "Rank", "Decile"],
        row.domains.map(([rank, decile, rate], n) => [
          names[n] +
            (rate === undefined
              ? ""
              : `<small>${(rate / 10).toFixed(1)}% ${n === 0 ? "of residents" : "of working-age people"} affected</small>`),
          number(rank),
          decile,
        ]),
      )}
      <p class="src"><a href="https://www.gov.uk/government/statistics/english-indices-of-deprivation-2025">English indices of deprivation 2025</a> · File 7</p>`;
  } catch {
    if (section.isConnected) box.textContent = "Domain rankings unavailable.";
  }
}
