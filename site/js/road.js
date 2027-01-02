/* A street can run through several statistical areas. Keep streets with the same name in different parts of
   a borough separate. Area names identify the figures, not necessarily cross streets or junctions. */
function roadAreas(el, here, street, selected, section) {
  const mine = turn;
  const fill = () => {
    if (mine !== turn) return;
    const match = streetGroup(here, street, section);
    if (!match || match.areas.length < 2) return;
    const { areas } = match;
    section = match.section;
    const available = COMPARED.filter((k) => !MEASURES[k].noMap && areas.some((a) => get(a, k) !== null));
    const key = available.includes(selected) ? selected : available[0];
    const option = (k) => `<option value="${k}"${k === key ? " selected" : ""}>${MEASURES[k].name}</option>`;
    const options = available.map(option).join("");
    el.innerHTML = `<summary>Compare ${areas.length} areas along ${esc(street)}</summary>
      <div class="along">
        <div>
          <label>Compare by<select>${options}</select></label>
          <p class="cap"><span class="scale-note" hidden>Compared with the rest of England. </span>Each figure covers the whole area around that part of ${esc(street)}.</p>
          <p class="src"></p>
        </div>
        <ul></ul>
      </div>`;
    el.hidden = false;
    const select = $("select", el);
    function draw() {
      const k = select.value;
      const max = Math.max(...areas.map((a) => get(a, k)), 1);
      // Keep the selected area first. A missing observation is different from a measured zero.
      const order = (a) => (a === here ? -2 : get(a, k) === null ? 1 : -get(a, k) / max);
      const row = (a) => {
        const value = get(a, k);
        const item = { a, street, section };
        const query = new URLSearchParams({ street });
        if (section) query.set("section", section);
        if (value !== null) query.set("show", k);
        const url = areaUrl(a) + "?" + query;
        const name = esc(areaName(a));
        const where = a === here ? `<b>${name}</b>` : `<a href="${esc(url)}">${name}</a>`;
        const compare =
          a === here
            ? "Selected"
            : value === null || get(here, k) === null
              ? ""
              : `<a href="${esc(compareUrl([{ a: here, street, section }, item], k))}">Compare<span class="hide"> ${name} with ${esc(areaName(here))}</span></a>`;
        const scale = k === "decile" || value === null ? "" : `<i style="width:${(100 * value) / max}%"></i>`;
        return `<li${a === here ? ' class="selected"' : ""}>
          <span>${where}<small>${esc(wardOf(a).n)} ward</small></span>
          <span class="roadbar">${scale}</span><strong>${show(k, value)}</strong>
          <span class="roadlink">${compare}</span></li>`;
      };
      $("ul", el).innerHTML = [...areas]
        .sort((a, b) => order(a) - order(b))
        .map(row)
        .join("");
      $(".scale-note", el).hidden = k !== "decile";
      $(".src", el).textContent = source(k);
    }
    select.onchange = draw;
    draw();
  };
  loadStreets(here.at).then(fill, () => {});
}
