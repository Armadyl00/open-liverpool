/* A council ward and the small areas inside it. */
function ward(code, params) {
  const w = core.wards.find((x) => x.c === code);
  if (!w) return missing();
  const keys = [...TOPICS, ...CENSUS].filter((k) => MEASURES[k].value && get(w, k) !== null);
  let key = keys.includes(params.get("show")) ? params.get("show") : keys[0];
  const inside = core.areas.filter((a) => wardOf(a) === w);
  const schools = facts.schools.filter((s) => core.wards[s.w] === w);
  const option = (k) => `<option value="${k}"${k === key ? " selected" : ""}>${MEASURES[k].name}</option>`;
  header("ward", w.n);
  main.innerHTML = `<div class="home ward"><div class="side"><h1 tabindex="-1">${esc(w.n)}</h1>
      <p class="mute">Council ward, about ${number(Math.round(w.v[0] / 100) * 100)} people</p><p class="lead"></p>
      <div class="show"><label for="show" class="hide">Map</label> <select id="show">${keys.map(option).join("")}</select>
        <div class="legend"></div></div></div>
      <div class="map" role="region" aria-label="Map of ${esc(w.n)}. The list below gives the same figures."></div></div>
    <div class="w"><section><h2 class="sub"></h2><div class="inside"></div>
        <p class="actions"><a href="${foodUrl(w)}">Food hygiene ratings in ${esc(w.n)}</a></p></section>
      <section class="figures"><h2>Key figures</h2>${wardFigures(w, keys, inside)}</section>
      ${schools.length ? `<section><h2>Schools</h2>${schoolTable(schools)}</section>` : ""}
      <section><p class="cap">Health and more: the council’s <a href="https://liverpool.gov.uk/council/key-statistics-and-data/ward-information/ward-profiles/">ward profiles</a>.</p></section></div>`;

  shorten($(".figures table"));
  // On phones the key goes under the map, as on the city map.
  if (innerWidth <= 760) {
    $(".legend").classList.add("maplegend");
    $(".ward").append($(".legend"));
  }

  const view = { kind: "area", ring: w };
  const m = addMap($(".ward .map"), view, { box: () => w.box, pad: [30, 30], max: 16 });
  addStreets(m);
  pickable(
    m,
    () => core.areas,
    (a) => go(placeUrl(a, key)),
  );

  function sentence() {
    const v = show(key, get(w, key));
    const city = key === "decile" ? "" : show(key, cityGet(key));
    const SENTENCES = {
      tax: `A full bill averages ${money(w.x.bill)} a year, ${v} of the typical sold price. Across Liverpool it is ${city}.`,
      price: `A typical home sold for ${v}, compared with ${city} across Liverpool, from October 2023 to September 2026.`,
      resale: `Homes sold in 2005–07 and again in 2024–26 typically sold for ${riseWords(w.x.resale)}. Across Liverpool it was ${riseWords(facts.city.resale)}. Inflation over that time was ${PRICES_ROSE}%.`,
      btl: `${v} of homes sold were bought by landlords or companies, or were repossessed, compared with ${city} across Liverpool.`,
      crime: `Police closed ${v} of crimes without identifying a suspect, compared with ${city} across Liverpool.`,
      stops: `Police took no action after ${v} of stop and searches, compared with ${city} across Liverpool.`,
      fires: `${v} of the ${city} outdoor fires recorded as deliberate in Liverpool from April 2023 to March 2026.`,
      take: `${v} of Liverpool’s ${city} takeaways.`,
      bets: `${v} of the ${city} betting shop addresses on Liverpool’s register.`,
      decile: `${inside.filter((a) => get(a, key) === 1).length} of its ${inside.length} small areas are in the most deprived tenth of England.`,
    };
    if (SENTENCES[key]) return SENTENCES[key];
    return `${inHundred(get(w, key), true)} homes ${MEASURES[key].house}, compared with ${Math.round(cityGet(key))} in 100 across Liverpool.`;
  }
  function list() {
    if (WARD_TABLES[key]) {
      const links = inside.map((a) => `<li><a href="${areaUrl(a)}">${esc(areaName(a))}</a></li>`).sort();
      return `${WARD_TABLES[key](w)}<p class="src">${source(key)}</p>
        <div class="names"><h2>Small areas in ${esc(w.n)}</h2><ul>${links.join("")}</ul></div>`;
    }
    const top = COUNTED.includes(key) ? Math.max(...inside.map((a) => get(a, key)), 0.1) : 100;
    const order = (a) => (key === "decile" ? -1 : 1) * get(a, key);
    const figure = (v) =>
      key === "decile" ? `<span>${depth(v)}</span>` : bar((v / top) * 80, OL.COLOURS.bands[2], show(key, v));
    const row = (a) => `<li><a href="${placeUrl(a, key)}">${esc(a.n)}</a>${figure(get(a, key))}</li>`;
    return `<ol class="rank">${[...inside]
      .sort((a, b) => order(b) - order(a))
      .map(row)
      .join("")}</ol>`;
  }
  function fill() {
    view.fine = !MEASURES[key].ward;
    view.colour = colour(key);
    m.layer.redraw();
    $(".legend").innerHTML = legend(key);
    $(".lead").textContent = sentence();
    const titles = {
      resale: "Homes sold in 2005–07 and again in 2024–26",
      bets: "On the register",
      stops: `${number(w.x.stopCount)} stop and searches`,
    };
    $(".sub").textContent = titles[key] || `Small areas in ${w.n}`;
    $(".inside").innerHTML = list();
  }
  $("#show").addEventListener("change", (e) => {
    key = e.target.value;
    fill();
    history.replaceState(history.state, "", `${wardUrl(w)}?show=${key}`);
  });
  fill();
  return `${w.n} ward, Liverpool | Open Liverpool`;
}

// Every figure for the ward beside the one for Liverpool. The first rows cover homes, crime and shops.
function wardFigures(w, keys, inside) {
  const FIRST = ["price", "btl", "stops", "crime", "bets"];
  const each = (key) => `${(cityGet(key) / core.wards.length).toFixed(1)} a ward`;
  const row = (key) => {
    if (key === "decile") {
      const worst = inside.filter((a) => get(a, key) === 1).length;
      return [
        "Areas in the most deprived 10% in England",
        `<b>${worst} of ${inside.length}</b>`,
        `${mostDeprived()} of ${core.areas.length}`,
      ];
    }
    const counted = ["take", "fires", "bets"].includes(key);
    return [MEASURES[key].name, `<b>${show(key, get(w, key))}</b>`, counted ? each(key) : show(key, cityGet(key))];
  };
  const order = [...FIRST.filter((k) => keys.includes(k)), ...keys.filter((k) => !FIRST.includes(k))];
  return grid(["", esc(w.n), "Liverpool"], order.map(row));
}
