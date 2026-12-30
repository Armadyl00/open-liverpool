"""List the speeches since the last check that name a place in NAMES, for someone to read before they go in mentions.csv.

Many will be about something else: a football club, a lord's title, a constituency or a place elsewhere.
"""

import csv
import datetime
import html
import re

import council
import fetch

SEARCH = "https://hansard-api.parliament.uk/search/contributions/Spoken.json"
FIELDS = ["name", "date", "house", "debate", "id", "speaker", "title", "quote"]


def spoken(name, start, end):
    skip = 0
    while True:
        asked = {"searchTerm": f'"{name}"', "startDate": start, "endDate": end, "take": 100, "skip": skip}
        page = fetch.get(SEARCH, params={f"queryParameters.{k}": v for k, v in asked.items()}).json()
        yield from page["Results"]
        skip += len(page["Results"])
        if not page["Results"] or skip >= page["TotalResultCount"]:
            return


def plain(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", text or ""))).strip()


def around(text, name, reach=110):
    """The words around the first use of the name. Tidy them into a whole sentence when you add the speech."""
    at = re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text)
    if not at:
        return ""
    start, end = max(0, at.start() - reach), min(len(text), at.end() + reach)
    return ("… " if start else "") + text[start:end].strip() + (" …" if end < len(text) else "")


def main():
    known = {(r["name"], r["id"]) for r in council.rows(council.MENTIONS)}
    names = sorted({n for places in council.NAMES.values() for some in places.values() for n in some})
    out = []
    for name in names:
        for r in spoken(name, council.CHECKED[1], str(datetime.date.today())):
            quote = around(plain(r["ContributionTextFull"]), name)
            if quote and (name, r["ContributionExtId"]) not in known:
                who = plain(r["AttributedTo"]).split(" (")[0]
                debate = [r["House"], r["DebateSectionExtId"], r["ContributionExtId"], who, plain(r["DebateSection"])]
                out.append([name, r["SittingDate"][:10], *debate, quote])
    path = fetch.RAW / "mentions_to_check.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows([FIELDS, *out])
    print(f"{len(out)} speeches to read in {path}")


if __name__ == "__main__":
    main()
