/* Narrows the topic map to the small areas that fit every choice, such as cheaper homes and few cars. */
const FILTERS = ["price", "old", "private", "nocar"];
const MORE_FILTERS = ["btl", "take", "decile", "fuel"];
const FILTER_KEYS = [...FILTERS, ...MORE_FILTERS, "crime", "fires"]; // the last two filter from their own map key only
const LEFT_OUT = "#eef0ee";

// In an address, only=price-0,old-2 means the first colour on the price map and the third on the building age map.
function readFilters(text) {
  const parts = (text || "").split(",").map((part) => part.split("-"));
  return new Map(parts.filter(([k, b]) => FILTER_KEYS.includes(k) && /^[012]$/.test(b)).map(([k, b]) => [k, Number(b)]));
}
const writeFilters = (only) => [...only].map(([k, b]) => `${k}-${b}`).join(",");
const fits = (only, a) => [...only].every(([k, b]) => get(a, k) !== null && bandOf(k, get(a, k)) === b);

function finderHtml() {
  const choice = (k) => `<label>${MEASURES[k].name}<select data-filter="${k}"><option value="">Any</option>
    ${bandWords(k)
      .map((text, b) => `<option value="${b}">${text}</option>`)
      .join("")}</select></label>`;
  return `<div class="finder"><details><summary>Find areas</summary>
      <div class="choices">${FILTERS.map(choice).join("")}</div>
      <details><summary>More</summary><div class="choices">${MORE_FILTERS.map(choice).join("")}</div></details></details>
    <div class="chosen"><span class="chips"></span><span role="status"></span></div></div>`;
}

function finder(box, only, changed) {
  function fill() {
    box.querySelectorAll("select").forEach((s) => (s.value = only.get(s.dataset.filter) ?? ""));
    $(".chips", box).innerHTML = [...only]
      .map(([k, b]) => {
        const text = `${MEASURES[k].name}: ${bandWords(k)[b]}`;
        return `<button data-remove="${k}" aria-label="Remove ${text}">${text}<span aria-hidden="true">×</span></button>`;
      })
      .join("");
    const found = core.areas.filter((a) => fits(only, a)).length;
    $("[role=status]", box).textContent = only.size ? `${found} of ${core.areas.length} areas` : "";
  }
  function set(k, b) {
    if (b === null) only.delete(k);
    else only.set(k, b);
    fill();
    changed();
  }
  box.addEventListener("change", (e) => set(e.target.dataset.filter, e.target.value === "" ? null : Number(e.target.value)));
  box.addEventListener("click", (e) => {
    const k = e.target.closest("[data-remove]")?.dataset.remove;
    if (!k) return;
    set(k, null);
    ($("[data-remove]", box) || $("summary", box)).focus();
  });
  fill();
  return set;
}

// The map key, where each colour is a button that shows only its own areas.
function filterKey(key, only) {
  const buttons = bandWords(key).map(
    (text, b) =>
      `<li><button data-band="${b}" aria-pressed="${only.get(key) === b}"><i style="background:${OL.COLOURS.bands[b]}"></i>${text}</button></li>`,
  );
  const gaps = core.areas.some((a) => get(a, key) === null);
  return `<p class="keytitle">${MEASURES[key].unit}</p><ul class="key" aria-label="Show only">${buttons.join("")}
    ${gaps ? `<li><i style="background:${NO_FIGURE}"></i>${show(key, null)}</li>` : ""}</ul>`;
}

// The areas that fit, with their figures for the topic on the map and for each choice.
function matchList(into, key, only) {
  const FEW = 10;
  const keys = [key, ...[...only.keys()].filter((k) => k !== key)];
  const order = (a) => get(a, key) ?? -1;
  const found = core.areas.filter((a) => fits(only, a)).sort((a, b) => order(b) - order(a));
  if (key === "decile") found.reverse();
  const row = (a) => [placeLink(a, key), ...keys.map((k) => show(k, get(a, k)))];
  const box = document.createElement("section");
  box.className = "matches";
  const fill = (some) => {
    box.innerHTML = found.length
      ? `<h2>${found.length === 1 ? "1 area" : `${found.length} areas`}</h2>${grid(["Area", ...keys.map((k) => MEASURES[k].name)], some.map(row))}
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
