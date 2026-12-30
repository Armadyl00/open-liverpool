/* The picture people can save or share for a street. */
async function drawing(svg) {
  const img = new Image();
  img.src = `data:image/svg+xml,${encodeURIComponent(svg)}`;
  await img.decode();
  return img;
}
async function picture(a, street, key) {
  const [W, H] = [1080, 1350];
  const canvas = document.createElement("canvas");
  const x = canvas.getContext("2d");
  canvas.width = W;
  canvas.height = H;
  // Writes text, made smaller until it fits, and returns its width.
  const text = (s, px, py, size, weight = 400, fill = "#22282c", room = W - 120) => {
    do x.font = `${weight} ${size}px Cabin, sans-serif`;
    while (x.measureText(s).width > room && size-- > 18);
    x.fillStyle = fill;
    x.fillText(s, px, py);
    return x.measureText(s).width;
  };
  await Promise.all([OL.load(`${a.at.path}streets`), OL.load(a.c, "homes/")]);
  x.fillStyle = "#fff";
  x.fillRect(0, 0, W, H);
  text(street, 60, 118, 84, 700);
  text(`and nearby streets, mostly in ${wardOf(a).n} ward, ${a.at.name}`, 60, 176, 36, 400, "#566066");
  x.drawImage(
    OL.picture(
      { kind: "area", at: a.at, selected: [{ i: core.areas.indexOf(a), colour: BLUE }], names: [street] },
      a.box,
      W / 2,
      290,
    ),
    0,
    216,
    W,
    580,
  );
  if (key === "decile") {
    const d = get(a, key);
    text(`${deprivationLevel(d)} deprivation`, 60, 890, 56, 700, "#22282c", W - 120);
    text(`${deprivationDescription(d)}, 2025`, 60, 945, 34, 400, "#22282c", W - 120);
    DEPRIVATION_LEVELS.forEach((level, i) => {
      const on = i === levelOf(d);
      x.fillStyle = on ? BLUE : "#dfe3e2";
      x.fillRect(60 + i * 193, 995, 188, 130);
      x.textAlign = "center";
      text(level, 60 + i * 193 + 94, 1072, 36, 600, on ? "#fff" : "#22282c");
      x.textAlign = "left";
    });
  } else {
    const v = get(a, key);
    const house = (k) => (k < Math.round(v) ? brick(k) : "h");
    const rows = [0, 1, 2, 3].map((r) => `<g transform="translate(0 ${r * 47})">${houseRow(25, r * 25, house)}</g>`).join("");
    const w = text(inHundred(v, true), 60, 880, 60, 700);
    text(`homes ${MEASURES[key].house}`, 60 + w + 18, 880, 36, 400, "#22282c", W - 138 - w);
    const img = await drawing(
      `<svg xmlns="http://www.w3.org/2000/svg" width="960" height="301" viewBox="0 0 600 188">${SYMBOLS}${rows}</svg>`,
    );
    x.drawImage(img, 60, 908, 960, 301);
    text(`Across ${borough.name} it was ${inHundred(cityGet(key))}.`, 60, 1250, 34);
  }
  const mark = await drawing(LOGO.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" width="72" height="88" '));
  x.drawImage(mark, 60, 1282, 34, 42);
  const used = 46 + text("Open Liverpool", 106, 1314, 30, 700);
  x.textAlign = "right";
  const from = { decile: "Indices of deprivation 2025", fuel: "Fuel poverty statistics 2024" }[key] || "Census 2021";
  const credit = (line, y) => text(line, W - 60, y, 21, 400, "#404b51", W - 150 - used);
  credit(`${from} · © OpenStreetMap contributors · https://www.openstreetmap.org/copyright`, 1280);
  credit("Contains OS data © Crown copyright and database right 2026.", 1305);
  credit("Source: Office for National Statistics. Open Government Licence v3.0.", 1330);
  return new Promise((done, fail) => canvas.toBlob((b) => (b ? done(b) : fail(new Error("No picture"))), "image/png"));
}
function save(url, name) {
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
}
async function openPicture(a, street, key) {
  const d = document.createElement("dialog");
  d.setAttribute("aria-label", "Picture to share");
  d.innerHTML = `<div class="shot"><p>Making the picture.</p></div><p class="actions"></p>`;
  document.body.append(d);
  const buttons = $(".actions", d);
  const add = (label, act, quiet) => {
    const b = document.createElement("button");
    b.className = `btn${quiet ? " plain" : ""}`;
    b.textContent = label;
    b.addEventListener("click", act);
    buttons.append(b);
  };
  let url;
  d.addEventListener("close", () => {
    d.remove();
    if (url) URL.revokeObjectURL(url);
  });
  d.addEventListener("click", (e) => {
    if (e.target === d) d.close();
  });
  d.showModal();
  try {
    const blob = await picture(a, street, key);
    const name = `${plain(street).replace(/ /g, "-") || "street"}.png`;
    const file = new File([blob], name, { type: "image/png" });
    const shown =
      key === "decile" ? "level of deprivation" : `houses showing ${inHundred(get(a, key))} homes that ${MEASURES[key].house}`;
    url = URL.createObjectURL(blob);
    $(".shot", d).innerHTML = `<img alt="${esc(street)} and nearby streets: map and ${shown}">`;
    $("img", d).src = url;
    if (navigator.canShare && navigator.canShare({ files: [file] }))
      add("Share", () => navigator.share({ files: [file], title: `${street}, ${a.at.name}` }).catch(() => {}));
    add("Save picture", () => save(url, name));
  } catch (e) {
    console.error(e);
    $(".shot", d).innerHTML = "<p>The picture couldn’t be made. Try again.</p>";
  }
  add("Close", () => d.close(), true);
}
