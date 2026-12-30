/* The front page: find a street, pick a ward on the map, or choose a topic. */
const TRY = ["Aigburth Road", "Penny Lane", "Smithdown Road"];
// The one figure beside each topic, with what it counts. Counts over a period say how long it was.
const ANSWERS = {
  decile: () => `${mostDeprived()} <small>of ${core.areas.length}</small>`,
  crimes: () => `${number(facts.city.crimes)} <small>a year</small>`,
  stops: () => `${number(facts.city.stopCount)} <small>a year</small>`,
  fires: () => `${number(facts.city.fires)} <small>in 3 years</small>`,
  stations: () => facts.stations.length,
  ofsted: () => `${cityGet("ofsted")} <small>schools</small>`,
  flood: () => `${number(cityGet("flood"))} <small>addresses</small>`,
  sewage: () => `${sum(overflows().map(([, n]) => n))} <small>in 2025</small>`,
};
// What each percentage is a share of.
const OF = {
  older: "of people",
  young: "of people",
  alone: "of homes",
  shared: "of homes",
  fuel: "of homes",
  old: "of homes",
  giga: "of homes",
  btl: "of sales",
  crime: "of crimes",
  schools: "of pupils",
  resale: "typically",
  market: "typically",
};
const answer = (key) => (ANSWERS[key] ? ANSWERS[key]() : show(key, cityGet(key)) + (OF[key] ? ` <small>${OF[key]}</small>` : ""));
function front() {
  const topics = ([name, keys]) =>
    `<section><h3>${name}</h3><ul>${keys
      .map(
        (k) =>
          `<li><a href="${topicUrl(k)}"><span>${topicName(k)}</span> <b>${answer(k)}</b></a></li>` +
          (k === "take" ? `<li><a href="${foodUrl()}">Food hygiene ratings</a></li>` : ""),
      )
      .join("")}</ul></section>`;
  header("front");
  main.innerHTML = `<div class="front"><div class="ask"><h1 tabindex="-1">Look up a street in Liverpool</h1>
      <p class="lead">Find sold prices and food hygiene ratings on your street. Explore crime, housing, schools and the people who live in the surrounding area.</p>
      <div class="slot"></div>
      <p class="try">Try ${TRY.map((s) => `<button>${s}</button>`).join(" ")}</p></div>
    <div class="map" role="region" aria-label="Map of Liverpool’s wards. You can also find a ward with the search box."></div></div>
    <div class="w across"><h2>Or see the whole city by topic</h2><div class="index">${GROUPS.map(topics).join("")}</div>
      <h2>Or choose an area</h2><ul class="everywhere">${everywhere()}</ul></div>`;
  addSearch($(".front .slot"), { pick: openResult });
  main.querySelectorAll(".try button").forEach((b) =>
    b.addEventListener("click", async () => {
      const mine = turn;
      await loadSearch().catch(() => {});
      const found = index && find(b.textContent).list?.find((r) => r.street === b.textContent);
      if (mine === turn && found) openResult(found);
    }),
  );
  const m = addMap($(".front .map"), { kind: "city", colour: () => "#a9cad0" }, { box: () => core.box, pad: [20, 20] });
  pickable(
    m,
    () => core.wards,
    (w) => go(wardUrl(w)),
  );
  return "Open Liverpool";
}

// Every ward, and the everyday names that cover several, from A to Z.
function everywhere() {
  const places = [...about.names.map((name) => [name.n, nameUrl(name)]), ...core.wards.map((w) => [w.n, wardUrl(w)])];
  return places
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([name, url]) => `<li><a href="${url}">${esc(name)}</a></li>`)
    .join("");
}
