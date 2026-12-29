/* An everyday name that matches no single ward, such as Everton or Ropewalks. Each part of it keeps its own figures. */
function place(code) {
  const name = about.names.find((x) => x.c === code);
  if (!name) return missing();
  const split = !!name.wards;
  const parts = split ? name.wards.map((i) => core.wards[i]) : name.areas.map((i) => core.areas[i]);
  const link = (p) => `<a href="${split ? wardUrl(p) : areaUrl(p)}">${esc(split ? p.n : areaName(p))}</a>`;
  const KEYS = ["price", "owned", "private", "social", "nocar", "crime", "take", "tax"];
  const people = Math.round(parts.reduce((all, p) => all + p.v[0], 0) / 100) * 100;
  const usual = (key) =>
    key === "take" ? `${(cityGet(key) / core[split ? "wards" : "areas"].length).toFixed(1)} each` : show(key, cityGet(key));
  const rows = KEYS.map((key) => [MEASURES[key].name, ...parts.map((p) => `<b>${show(key, get(p, key))}</b>`), usual(key)]);
  const crimes = name.rates.map((v) => `<b>${number(v)}</b>`);
  rows.splice(5, 0, ["Crimes in a year for every 1,000 residents", ...crimes, number(about.city)]);
  const edges = split ? "We use the wards that carry the name." : "Nobody publishes figures for this exact place.";
  header("place", name.n);
  main.innerHTML = `<div class="home ward"><div class="side"><h1 tabindex="-1">${esc(name.n)}</h1>
      <p class="mute">${partsOf(name)}, about ${number(people)} people</p>
      <ul class="everywhere">${parts.map((p) => `<li>${link(p)}</li>`).join("")}</ul></div>
      <div class="map" role="region" aria-label="Map of ${esc(name.n)}. The table below gives the figures."></div></div>
    <div class="w">${likeToLive(name, `${edges} People may put the edges of ${esc(name.n)} somewhere else.`)}
      <section class="figures"><h2>${parts.length > 1 ? "Side by side" : "Key figures"}</h2>
        <div class="wide">${grid(["", ...parts.map(link), "Liverpool"], rows)}</div></section></div>`;

  const view = { kind: "area", fine: !split, colour: (p) => (parts.includes(p) ? BLUE : "#e3e7e4") };
  const box = OL.bounds(parts.flatMap((p) => p.rings));
  const m = addMap($(".ward .map"), view, { box: () => box, pad: [30, 30], max: 16 });
  addStreets(m);
  pickable(
    m,
    () => parts,
    (p) => go(split ? wardUrl(p) : areaUrl(p)),
    (p) => esc(split ? p.n : areaName(p)),
  );
  return `${name.ask} | Open Liverpool`;
}
