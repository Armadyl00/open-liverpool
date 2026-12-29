/* The front page: find a street, pick a ward on the map, or choose a topic. It shows no figures. */
const TRY = ["Penny Lane", "Lark Lane", "Smithdown Road"];
function front() {
  const topics = ([name, keys]) =>
    `<section><h3>${name}</h3><ul>${keys
      .map(
        (k) =>
          `<li><a href="${topicUrl(k)}">${topicName(k)}</a></li>` +
          (k === "take" ? `<li><a href="${foodUrl()}">Food hygiene ratings</a></li>` : ""),
      )
      .join("")}</ul></section>`;
  header("front");
  main.innerHTML = `<div class="front"><div class="ask"><h1 tabindex="-1">Look up a street in Liverpool</h1>
      <p class="lead">See what homes sell for, what happens after a crime, how old the houses are and more, all from public records.</p>
      <div class="slot"></div>
      <p class="try">Try ${TRY.map((s) => `<button>${s}</button>`).join(" ")}</p></div>
    <div class="map" role="region" aria-label="Map of Liverpool’s wards. You can also find a ward with the search box."></div></div>
    <div class="w across"><h2>Or see the whole city by topic</h2><div class="index">${CITY_GROUPS.map(topics).join("")}</div></div>`;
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
