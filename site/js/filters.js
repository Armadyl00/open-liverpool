/* Narrows the topic map to the small areas that fit every choice, such as cheaper homes and few cars. */
const FILTERS = [
  ["Homes", ["price", "private", "old"]],
  ["People", ["nocar", "fuel", "decile"]],
];
const FILTER_KEYS = FILTERS.flatMap(([, keys]) => keys);
const LEFT_OUT = "#eef0ee";

// In an address, only=price-0,old-2 means the first colour on the price map and the third on the building age map.
function readFilters(text) {
  const parts = (text || "").split(",").map((part) => part.split("-"));
  return new Map(parts.filter(([k, b]) => FILTER_KEYS.includes(k) && /^[012]$/.test(b)).map(([k, b]) => [k, Number(b)]));
}
const writeFilters = (only) => [...only].map(([k, b]) => `${k}-${b}`).join(",");
const fits = (only, a) => [...only].every(([k, b]) => get(a, k) !== null && bandOf(k, get(a, k)) === b);

// Every choice is a button, so all of them can be seen at once. Selecting one again removes it.
function finderHtml() {
  const choice = (k) =>
    `<div role="group" aria-label="${MEASURES[k].name}"><p>${MEASURES[k].name}</p><div class="bands">${bandWords(k)
      .map((text, b) => `<button data-filter="${k}" data-band="${b}">${text}</button>`)
      .join("")}</div></div>`;
  return `<div class="finder"><details><summary>Filter the map</summary><div class="choices">${FILTERS.map(
    ([name, keys]) => `<section><h2>${name}</h2>${keys.map(choice).join("")}</section>`,
  ).join("")}</div></details>
    <div class="chosen"><span class="chips"></span><span role="status"></span><button class="clear">Clear</button><button class="btn seemap">See the map</button></div></div>`;
}

function finder(box, only, changed) {
  function fill() {
    box
      .querySelectorAll("[data-filter]")
      .forEach((b) => b.setAttribute("aria-pressed", only.get(b.dataset.filter) === Number(b.dataset.band)));
    $(".chips", box).innerHTML = [...only]
      .map(([k, b]) => {
        const text = `${MEASURES[k].name}: ${bandWords(k)[b]}`;
        return `<button data-remove="${k}" aria-label="Remove ${text}">${text}<span aria-hidden="true">×</span></button>`;
      })
      .join("");
    const found = core.areas.filter((a) => fits(only, a)).length;
    $("[role=status]", box).textContent = only.size ? `${found} of ${core.areas.length} areas` : "";
    $(".clear", box).hidden = !only.size;
  }
  function update() {
    fill();
    changed();
  }
  box.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const { filter, band, remove } = b.dataset;
    if (filter) {
      if (only.get(filter) === Number(band)) only.delete(filter);
      else only.set(filter, Number(band));
      update();
      return;
    }
    if (b.matches(".seemap")) {
      $("details", box).open = false;
      $("summary", box).focus({ preventScroll: true });
      box.scrollIntoView();
      return;
    }
    if (remove) only.delete(remove);
    else only.clear();
    update();
    const chip = $("details", box).open ? null : $("[data-remove]", box); // hidden while the choices are open
    (chip || $("summary", box)).focus();
  });
  fill();
}

// The areas that fit, with their figures for the topic on the map and for each choice.
function matchList(into, key, only) {
  const FEW = 10;
  const crime = CRIME_MEASURES.includes(key);
  const other = crime ? CRIME_MEASURES.filter((k) => k !== key) : [];
  const keys = [key, ...other, ...[...only.keys()].filter((k) => k !== key)];
  const order = (a) => get(a, key) ?? -1;
  const found = core.areas.filter((a) => fits(only, a)).sort((a, b) => order(b) - order(a));
  if (key === "decile") found.reverse();
  const row = (a) => [placeLink(a, key), ...keys.map((k) => show(k, get(a, k))), ...(crime ? [crimePopulation(a.x)] : [])];
  const box = document.createElement("section");
  box.className = "matches";
  const fill = (some) => {
    box.innerHTML = found.length
      ? `<h2>${found.length === 1 ? "1 area" : `${found.length} areas`}</h2>${crime ? '<div class="wide">' : ""}${grid(["Area", ...keys.map((k) => MEASURES[k].name), ...(crime ? ["Residents"] : [])], some.map(row))}${crime ? "</div>" : ""}
        ${some.length < found.length ? `<button class="btn plain">Show all ${found.length}</button>` : ""}`
      : "<h2>No areas fit all of these</h2>";
    $(".btn", box)?.addEventListener("click", () => {
      fill(found);
      $(`tbody tr:nth-child(${FEW + 1}) a`, box).focus();
    });
  };
  fill(found.slice(0, FEW));
  into.prepend(box);
}
