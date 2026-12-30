/* An everyday name that matches no single ward, such as Everton or Ropewalks. Each part of it keeps its own figures. */
function sharedName(code) {
  const name = about.names.find((x) => x.c === code);
  if (!name) return missing();
  const split = !!name.wards;
  const parts = split ? name.wards.map((i) => core.wards[i]) : name.areas.map((i) => core.areas[i]);
  const link = (p) => `<a href="${split ? wardUrl(p) : areaUrl(p)}">${esc(split ? p.n : areaName(p))}</a>`;
  const KEYS = ["price", "owned", "private", "social", "nocar", "crime", "take", "tax"];
  const people = Math.round(parts.reduce((all, p) => all + p.v[0], 0) / 100) * 100;
  const usual = (key) =>
    key === "take" ? `${(cityGet(key) / core[split ? "wards" : "areas"].length).toFixed(1)} each` : show(key, cityGet(key));
  const figure = (p, key) => (split && AREA_ONLY.includes(key) ? rangeOf(p, key) : show(key, get(p, key)));
  const rows = KEYS.map((key) => [MEASURES[key].name, ...parts.map((p) => `<b>${figure(p, key)}</b>`), usual(key)]);
  const recorded = parts.map((p) => `<b>${number(p.x.crimes)}</b>`);
  rows.splice(5, 0, [`Crimes recorded<small>${WHEN.crimes}</small>`, ...recorded, number(facts.city.crimes)]);
  // Wards too new for a population estimate have no rate.
  const rates = name.rates.map((v) => v && `<b>${number(v)}</b>`);
  if (rates.every(Boolean)) rows.splice(6, 0, [rateName(), ...rates, number(about.city)]);
  // No ward is called Southport, so its wards are the ones that cover the town.
  const named = split && parts.some((p) => p.n.includes(name.n));
  const wards = `We use the wards that ${named || name.n === "Liverpool city centre" ? "carry the name" : "cover the town"}.`;
  const edges = split ? wards : "Nobody publishes figures for this exact place.";
  header("place", name.n);
  main.innerHTML = `<div class="home ward"><div class="side"><h1 tabindex="-1">${esc(name.n)}</h1>
      <p class="mute">${partsOf(name)} in ${borough.name}, about ${number(people)} people in 2021</p>
      <ul class="everywhere">${parts.map((p) => `<li>${link(p)}</li>`).join("")}</ul></div>
      <div class="map" role="region" aria-label="Map of ${esc(name.n)}. The table below gives the figures."></div></div>
    <div class="w">${likeToLive(name, `${edges} People may put its edges somewhere else.`)}
      <section class="figures"><h2>${parts.length > 1 ? "Side by side" : "Key figures"}</h2>
        <div class="wide">${grid(["", ...parts.map(link), borough.name], rows)}</div>
        <p class="src">Crime outcomes cover ${WHEN.outcomes}.${split ? " Council tax bills are the lowest and highest averages among each ward’s small areas." : ""}</p></section></div>`;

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
