/* An everyday name, such as Everton, that the council splits between wards. Each ward keeps its own figures. */
function place(code) {
  const name = about.names.find((x) => x.c === code);
  if (!name) return missing();
  const wards = name.wards.map((i) => core.wards[i]);
  const KEYS = ["price", "owned", "private", "social", "nocar", "crime", "take", "tax"];
  const people = Math.round(wards.reduce((all, w) => all + w.v[0], 0) / 100) * 100;
  const rows = KEYS.map((key) => [
    MEASURES[key].name,
    ...wards.map((w) => `<b>${show(key, get(w, key))}</b>`),
    key === "take" ? `${(cityGet(key) / core.wards.length).toFixed(1)} a ward` : show(key, cityGet(key)),
  ]);
  const crimes = ["Crimes in a year for every 1,000 residents", ...wards.map((w) => `<b>${number(w.about.rate)}</b>`)];
  rows.splice(5, 0, [...crimes, number(about.city)]);
  header("place", name.n);
  main.innerHTML = `<div class="home ward"><div class="side"><h1 tabindex="-1">${esc(name.n)}</h1>
      <p class="mute">${wards.length} council wards, about ${number(people)} people</p>
      <ul class="everywhere">${wards.map((w) => `<li><a href="${wardUrl(w)}">${esc(w.n)}</a></li>`).join("")}</ul></div>
      <div class="map" role="region" aria-label="Map of the wards in ${esc(name.n)}. The table below compares them."></div></div>
    <div class="w">${likeToLive(name, `We use the wards that carry the name. People may put the edges of ${esc(name.n)} somewhere else.`)}
      <section class="figures"><h2>The wards side by side</h2>
        <div class="wide">${grid(["", ...wards.map((w) => `<a href="${wardUrl(w)}">${esc(w.n)}</a>`), "Liverpool"], rows)}</div></section></div>`;

  const view = { kind: "area", fine: false, colour: (w) => (wards.includes(w) ? BLUE : "#e3e7e4") };
  const m = addMap($(".ward .map"), view, { box: () => OL.bounds(wards.flatMap((w) => w.rings)), pad: [30, 30], max: 16 });
  addStreets(m);
  pickable(
    m,
    () => wards,
    (w) => go(wardUrl(w)),
  );
  return `${name.ask} | Open Liverpool`;
}
