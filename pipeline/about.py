"""Write site/data/about.js: "What is it like to live in?" for every ward, and for names shared by several wards.

It only reads core.js and facts.js, so run it after build.py and facts.py.
"""

import json

import build
import fetch

# Everyday names that the council splits between wards. Each gets a page with its wards side by side.
NAMES = {
    "Clubmoor": ["Clubmoor East", "Clubmoor West"],
    "Everton": ["Everton East", "Everton North", "Everton West"],
    "Fazakerley": ["Fazakerley East", "Fazakerley North", "Fazakerley West"],
    "Kirkdale": ["Kirkdale East", "Kirkdale West"],
    "Liverpool city centre": ["City Centre North", "City Centre South"],
    "Old Swan": ["Old Swan East", "Old Swan West"],
    "Tuebrook": ["Tuebrook Breckside Park", "Tuebrook Larkhill"],
    "Wavertree": ["Wavertree Garden Suburb", "Wavertree Village"],
    "West Derby": ["West Derby Deysbrook", "West Derby Leyfield", "West Derby Muirhead"],
    "Woolton": ["Much Woolton & Hunts Cross", "Woolton Village"],
}
UNCLEAR = {"Arundel", "Church", "County"}  # names that need "ward" after them to make sense
NOCAR, PRIVATE, SOCIAL, OWNED = 2, 3, 4, 5  # positions in each place's list of figures
BUSY = 1.5  # how far above the city's crime rate a place must be before we explain visitors


def load(name):
    text = (build.ROOT / "site" / "data" / f"{name}.js").read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(text, text.index(",") + 1)[0]


pounds = lambda v: f"£{int(v / 1000 + 0.5) * 1000:,}"  # rounds a half up, like the site does
whole = lambda v: int(v + 0.5)
listed = lambda names: f"{', '.join(names[:-1])} and {names[-1]}"
MONTHS = "January February March April May June July August September October November December".split()


def month(date, back=0):
    year, m = divmod(int(date[:4]) * 12 + int(date[5:7]) - 1 - back, 12)
    return f"{MONTHS[m]} {year}"


def ask(name):
    if name in UNCLEAR:
        name += " ward"
    return f"What is {name}{'' if 'Liverpool' in name else ', Liverpool'} like to live in?"


VISITORS = " That includes crimes against visitors, which push the figure up where more people visit or work than live."


def rate(crimes, people):
    return whole(1000 * crimes / people)


def homes(figures, city):
    """Who lives in the homes, led by the largest group."""
    kinds = {
        OWNED: "owned by the people living in them",
        SOCIAL: "rented from the council or a housing association",
        PRIVATE: "rented privately",
    }
    most = max(kinds, key=lambda k: figures[k])
    start = "Most homes are" if figures[most] > 50 else "The largest group of homes is"
    return f"{start} {kinds[most]}: {whole(figures[most])}%, compared with {whole(city[most])}% across Liverpool."


def about(ward, more, core, facts):
    city, say = core["city"], []
    price, usual = ward["sold"][0], core["citySold"][0]
    if price:
        gap = price / usual - 1
        words = "cost about the same as" if abs(gap) < 0.05 else "are cheaper than" if gap < 0 else "cost more than"
        say.append(f"Homes {words} in Liverpool overall. A typical one sold for {pounds(price)}, compared with {pounds(usual)}.")
    say.append(homes(ward["v"], city))
    say.append(f"{whole(ward['v'][NOCAR])}% of homes have no car or van. Across Liverpool it is {whole(city[NOCAR])}%.")
    here, there = rate(more["crimes"], ward["v"][0]), rate(facts["city"]["crimes"], city[0])
    crime = f"Police recorded {more['crimes']:,} crimes in a year, or {here} for every 1,000 residents. Across Liverpool it is {there}."
    if here > BUSY * there:
        crime += VISITORS
    return {"ask": ask(ward["n"]), "say": [*say, crime], "rate": here}


def named(name, inside, wards, out, core, facts):
    """The range across the wards that share a name. Their middle prices can't be added up, so they stay apart."""
    group = [wards[i] for i in inside]
    many = {2: "two", 3: "three"}[len(group)]
    say = [f"The council splits this part of the city into {many} wards: {listed([w['n'] for w in group])}."]

    city, usual = core["city"], rate(facts["city"]["crimes"], core["city"][0])

    def across(start, value, write, overall):
        there = f"Across Liverpool it is {write(overall)}."
        low, *_, high = sorted(range(len(group)), key=value)
        if write(value(low)) == write(value(high)):
            return f"{start.replace('run from', 'are')} {write(value(low))} in {'both' if len(group) == 2 else 'all three'}. {there}"
        return f"{start} {write(value(low))} in {group[low]['n']} to {write(value(high))} in {group[high]['n']}. {there}"

    say += [
        across("Typical sold prices run from", lambda i: group[i]["sold"][0], pounds, core["citySold"][0]),
        across("Homes without a car run from", lambda i: group[i]["v"][NOCAR], lambda v: f"{whole(v)}%", city[NOCAR]),
        across("Recorded crimes for every 1,000 residents run from", lambda i: out[inside[i]]["rate"], str, usual),
    ]
    if max(out[i]["rate"] for i in inside) > BUSY * usual:
        say[-1] += VISITORS
    return {"n": name, "ask": ask(name), "say": say, "wards": inside}


def main():
    core, facts = load("core"), load("facts")
    wards = core["wards"]
    at = {w["n"]: i for i, w in enumerate(wards)}
    out = [about(w, more, core, facts) for w, more in zip(wards, facts["wards"])]
    data = {
        "city": rate(facts["city"]["crimes"], core["city"][0]),
        "dates": f"Sold prices {month(build.NOW[0])} to {month(build.NOW[1], 1)}. Crimes {month(fetch.MONTHS[0])} to {month(fetch.MONTHS[-1])}. "
        "Homes, cars and residents from the 2021 Census.",
        "wards": out,
        "names": [named(name, [at[w] for w in inside], wards, out, core, facts) for name, inside in NAMES.items()],
    }
    print(f"about: {build.write('about', data) / 1e3:.0f} KB")


if __name__ == "__main__":
    main()
