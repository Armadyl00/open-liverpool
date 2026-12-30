/* Who speaks for a ward, and where its name came up in Parliament. It loads after the rest of the ward page. */
const FIRST_SPEECHES = 5;
const HANSARD = "https://hansard.parliament.uk/";
const theyWork = (seat) => `https://www.theyworkforyou.com/mp/?c=${encodeURIComponent(seat)}`;
const joined = (words) => (words.length > 1 ? `${words.slice(0, -1).join(", ")} or ${words.at(-1)}` : words[0]);

function council(into, w) {
  const place = borough; // someone may change borough before this loads
  OL.load(`${place.path}council`).then(
    (found) => {
      if (!into.isConnected) return;
      const at = place.core.wards.indexOf(w);
      const ward = found.wards[at];
      into.innerHTML = represent(w, ward, found) + (ward.names ? mentioned(ward, found, at) : "");
      $(".speeches + .btn", into)?.addEventListener("click", (e) => {
        const list = $(".speeches", into);
        list.innerHTML = ward.said.map((i) => speech(found.speeches[i])).join("");
        e.target.remove();
        $(`li:nth-child(${FIRST_SPEECHES + 1}) a`, list).focus();
      });
    },
    () => {
      into.innerHTML = "<p>The councillors and MPs couldn’t load. Check your connection and reload the page.</p>";
    },
  );
}

function represent(w, { people, seats }, found) {
  const rows = people.map(([name, party, until]) => [esc(name), esc(party), until]);
  const mps = seats.map((i) => {
    const [seat, name, party] = found.seats[i];
    return `<li>${name ? `<b>${esc(name)}</b>, ${esc(party)}` : "No MP at the moment"}, for <a href="${theyWork(seat)}">${esc(seat)}</a></li>`;
  });
  const many = people.length === 1 ? "one councillor" : `${["", "", "two", "three"][people.length]} councillors`;
  return `<section class="speaks"><h2>Councillors and MP${seats.length > 1 ? "s" : ""}</h2>
    <p>${esc(w.n)} has ${many}.</p>${grid(["Councillor", "Party", "Next election"], rows)}
    ${seats.length > 1 ? "<p>The ward is split between constituencies, so your MP depends on your address.</p>" : ""}
    <ul class="mps">${mps.join("")}</ul>
    <p class="src">Councillors after the May 2026 elections, from Open Council Data UK. Later changes aren’t shown. MPs on ${day(found.seatsDate)}, from UK Parliament. Links go to TheyWorkForYou, which has votes and speeches.</p></section>`;
}

const speech = ([date, who, title, quote, link]) => `<li><blockquote>“${esc(quote)}”</blockquote>
  <p>${who ? `${esc(who)}, ` : ""}${day(date)}. <a href="${HANSARD}${esc(link)}">${esc(title)}</a></p></li>`;

function mentioned({ names, said }, { checked, speeches, wards }, at) {
  const name = joined(names.map(esc));
  const since = checked[0].slice(0, 4);
  const shared = wards.some((other, i) => i !== at && other.names?.some((n) => names.includes(n)));
  const count = said.length === 1 ? "once" : said.length === 2 ? "twice" : `${said.length} times`;
  const told = said.length
    ? `We found ${name} mentioned ${count} in debates since ${since}.${shared ? " This counts the name, so other wards that share it show the same speeches." : ""}`
    : `We found no mention of ${name} in debates since ${since}.`;
  return `<section class="speaks"><h2>Mentioned in Parliament</h2><p>${told}</p>
    ${
      said.length
        ? `<ul class="speeches">${said
            .slice(0, FIRST_SPEECHES)
            .map((i) => speech(speeches[i]))
            .join("")}</ul>`
        : ""
    }
    ${said.length > FIRST_SPEECHES ? `<button class="btn plain">Show all ${said.length}</button>` : ""}
    <p class="src">Hansard, House of Commons and House of Lords, to ${day(checked[1])}. We read each one and left out football clubs, people’s titles and other places with the same name. Some may be missing.</p></section>`;
}
