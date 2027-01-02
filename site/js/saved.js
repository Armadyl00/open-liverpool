/* Places explicitly saved by the visitor, on this browser only. */
const SAVED_KEY = "openliverpool.savedPlaces.v1";
const SAVED_LIMIT = 100;
const savedButtons = new WeakMap();
const savedId = ({ kind, code, street, section }) => JSON.stringify([kind, code, street || "", section || ""]);
const savedText = (s) => typeof s === "string" && s.length > 0 && s.length <= 250;
function savedEntry(p) {
  // Storage is not trusted: retain only the public identifiers and display names we use.
  if (
    !p ||
    !["area", "street", "ward"].includes(p.kind) ||
    typeof p.borough !== "string" ||
    !Object.hasOwn(PLACES, p.borough) ||
    !savedText(p.name)
  )
    return null;
  if (typeof p.code !== "string" || !(p.kind === "ward" ? /^E05\d{6}$/ : /^E010\d{5}$/).test(p.code)) return null;
  if (p.kind === "street" && !savedText(p.street)) return null;
  if (
    p.section !== undefined &&
    (p.kind !== "street" || typeof p.section !== "string" || !/^E010\d{5}(?:\.E010\d{5})*$/.test(p.section))
  )
    return null;
  return {
    kind: p.kind,
    code: p.code,
    borough: p.borough,
    name: p.name,
    ...(p.kind === "street" ? { street: p.street } : {}),
    ...(p.section ? { section: p.section } : {}),
    ...(p.section && savedText(p.detail) ? { detail: p.detail } : {}),
  };
}
function readSaved() {
  try {
    const list = JSON.parse(localStorage.getItem(SAVED_KEY) || "[]");
    if (!Array.isArray(list)) return null;
    const unique = new Map();
    for (const item of list.slice(0, SAVED_LIMIT)) {
      const p = savedEntry(item);
      if (p) unique.set(savedId(p), p);
    }
    return [...unique.values()];
  } catch {
    return null;
  }
}
function writeSaved(items) {
  try {
    if (items.length) localStorage.setItem(SAVED_KEY, JSON.stringify(items));
    else localStorage.removeItem(SAVED_KEY);
    syncSavedButtons();
    return true;
  } catch {
    return false;
  }
}
const savedLabel = (p) =>
  (p.kind === "ward" ? p.name + " ward" : p.kind === "area" ? p.name + " area" : p.street + " · " + p.name + " area") +
  (p.detail ? " · " + p.detail : "") +
  ", " +
  PLACES[p.borough].name;
const savedPlace = (p) => ({ n: p.name, c: p.code, at: PLACES[p.borough] });
// Names come only from the published street group, not the user's input.
function streetSectionDetail(a, group) {
  const other = group.areas.filter((part) => part !== a);
  return other.length ? "Also covers " + other.map(areaName).join(", ") : "Only " + areaName(a);
}
function savedUrl(p) {
  const place = savedPlace(p);
  if (p.kind === "ward") return wardUrl(place);
  return p.kind === "area" ? areaUrl(place) + "?areaOnly=1" : streetUrl(place, p.street, p.section);
}
function syncSavedButtons() {
  const list = readSaved() || [];
  document.querySelectorAll(".save-place").forEach((button) => {
    const p = savedButtons.get(button);
    if (!p) return;
    const pressed = String(list.some((item) => savedId(item) === savedId(p)));
    if (button.getAttribute("aria-pressed") !== pressed) {
      button.setAttribute("aria-pressed", pressed);
      $(".saved-status", button.parentElement).textContent = "";
    }
  });
}
addEventListener("storage", (e) => {
  if (e.key === SAVED_KEY || e.key === null) syncSavedButtons();
});
function savePlaceButton(button, place, kind, street, section, detail) {
  const p = savedEntry({
    kind,
    code: place.c,
    borough: Object.keys(PLACES).find((k) => PLACES[k] === place.at),
    name: place.n,
    street,
    ...(section ? { section, detail } : {}),
  });
  if (!p) return (button.hidden = true);
  button.setAttribute("aria-label", button.textContent.trim());
  savedButtons.set(button, p);
  syncSavedButtons();
  const status = $(".saved-status", button.parentElement);
  button.addEventListener("click", () => {
    const list = readSaved();
    const saved = list?.some((item) => savedId(item) === savedId(p));
    if (!list || (!saved && list.length >= SAVED_LIMIT)) {
      status.textContent = list ? "Saved places is full. Remove a place first." : "Saved places is unavailable in this browser.";
      return;
    }
    const next = saved ? list.filter((item) => savedId(item) !== savedId(p)) : [...list, p];
    status.textContent = writeSaved(next)
      ? saved
        ? "Removed from saved places."
        : "Saved on this device."
      : "Could not change saved places.";
  });
}
function openSavedPlaces() {
  const d = document.createElement("dialog");
  d.className = "saved-places";
  d.setAttribute("aria-labelledby", "saved-title");
  d.innerHTML = `<h2 id="saved-title">Saved places</h2>
    <p class="cap">Saved in this browser, not an account. Saving a postcode search saves the surrounding area, not the postcode.</p>
    <ul class="saved-list"></ul><p class="saved-message" role="status"></p>
    <p class="cap">Choose two saved areas or streets to compare.</p>
    <p class="actions"><button class="btn saved-compare" disabled>Compare selected</button>
    <button class="btn plain saved-clear">Clear saved places</button><button class="btn plain saved-close" autofocus>Close</button></p>`;
  document.body.append(d);
  const list = $(".saved-list", d);
  const status = $(".saved-message", d);
  const compareButton = $(".saved-compare", d);
  const clearButton = $(".saved-clear", d);
  const closeButton = $(".saved-close", d);
  const selected = new Set();
  const mark = () => {
    compareButton.disabled = selected.size !== 2;
    list.querySelectorAll("input").forEach((input) => (input.disabled = selected.size === 2 && !input.checked));
  };
  const render = (message = "") => {
    const places = readSaved();
    const ids = new Set(places?.map(savedId));
    for (const id of selected) if (!ids.has(id)) selected.delete(id);
    list.replaceChildren();
    status.textContent =
      message || (!places ? "Saved places is unavailable in this browser." : places.length ? "" : "No places saved yet.");
    clearButton.disabled = !!places && !places.length;
    for (const p of places || []) {
      const id = savedId(p);
      const li = document.createElement("li");
      const name = savedLabel(p);
      if (p.kind !== "ward") {
        const input = document.createElement("input");
        input.type = "checkbox";
        input.setAttribute("aria-label", "Select " + name + " for comparison");
        input.checked = selected.has(id);
        input.addEventListener("change", () => {
          if (input.checked) selected.add(id);
          else selected.delete(id);
          mark();
        });
        li.append(input);
      }
      const link = document.createElement("a");
      link.href = savedUrl(p);
      link.textContent = name;
      link.addEventListener("click", (e) => {
        if (!ordinaryClick(e)) return;
        e.preventDefault();
        d.close();
        // Opening a saved public place must not restore a previous precise postcode search.
        note = null;
        go(savedUrl(p));
      });
      const remove = document.createElement("button");
      remove.className = "saved-remove";
      remove.textContent = "Remove";
      remove.setAttribute("aria-label", "Remove " + name);
      remove.addEventListener("click", () => {
        const current = readSaved();
        if (!current || !writeSaved(current.filter((item) => savedId(item) !== id)))
          return (status.textContent = "Could not remove the place.");
        render("Removed " + name + ".");
        ($(".saved-remove", list) || closeButton).focus();
      });
      li.append(link, remove);
      list.append(li);
    }
    mark();
  };
  compareButton.addEventListener("click", () => {
    const places = (readSaved() || []).filter((p) => p.kind !== "ward" && selected.has(savedId(p)));
    if (places.length !== 2) return render("Choose two saved areas or streets.");
    const pair = places.map((p) => ({
      a: savedPlace(p),
      street: p.street || p.name,
      areaOnly: p.kind === "area",
      section: p.section,
    }));
    d.close();
    go(compareUrl(pair, "nocar"));
  });
  clearButton.addEventListener("click", () => {
    if (!writeSaved([])) return (status.textContent = "Could not clear saved places.");
    render("Saved places cleared.");
    closeButton.focus();
  });
  closeButton.addEventListener("click", () => d.close());
  d.addEventListener("close", () => d.remove());
  render();
  d.showModal();
}
