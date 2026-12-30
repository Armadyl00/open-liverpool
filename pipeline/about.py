"""Write site/data/about.js: "What is it like to live in?" for every ward, and for names shared by several wards.

It only reads core.js and facts.js, so run it after build.py and facts.py.
"""

import json

import build
import periods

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
# Well-known quarters that match no ward, made from the small areas that mostly fall inside them. Overlaps were measured
# on 29 December 2026 against the streets around each quarter, and the Canning Street conservation area (CA002).
QUARTERS = {
    "Baltic Triangle": (
        ["Cornhill", "Newhall Street", "Upper Frederick Street"],
        "No council ward matches the Baltic Triangle. These three small areas cover most of it and some streets around it.",
    ),
    "Georgian Quarter": (
        ["Cathedral Gate", "Falkner Street", "Huskisson Street"],
        "No council ward matches the Georgian Quarter. These three small areas cover most of the council’s "
        "Canning Street conservation area and some streets around it.",
    ),
    "Ropewalks": (
        ["Seel Street"],
        "No council ward matches Ropewalks. This small area covers about half of it, around Seel Street. "
        "We leave out the rest because its figures are mixed with those for Liverpool ONE and Rodney Street.",
    ),
}
UNCLEAR = {"Arundel", "Church", "County"}  # names that need "ward" after them to make sense
NOCAR, PRIVATE, SOCIAL, OWNED = 2, 3, 4, 5  # positions in each place's list of figures
NUMBER = {2: "two", 3: "three"}
STEADY = 30  # a typical price from fewer sales than this comes with a warning
# Don't divide a busy central district's police records by a small, older residential population.
CENTRAL = {"City Centre North", "City Centre South", "Waterfront North", "Waterfront South"}
BUSY = 1.5  # how far above the city's crime rate a place must be before we explain visitors


def load(name):
    text = (build.ROOT / "site" / "data" / f"{name}.js").read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(text, text.index(",") + 1)[0]


pounds = lambda v: f"£{int(v / 1000 + 0.5) * 1000:,}"  # rounds a half up, like the site does
whole = lambda v: int(v + 0.5)
listed = lambda names: f"{', '.join(names[:-1])} and {names[-1]}"


def ask(name):
    if name in UNCLEAR:
        name += " ward"
    if name.endswith(("Triangle", "Quarter")):
        name = f"the {name}"
    return f"What is {name}{'' if 'Liverpool' in name else ', Liverpool'} like to live in?"


VISITORS = " That includes crimes against visitors and people who work here."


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


def about(ward, more, core, facts, *, central=False):
    city, say = core["city"], []
    price, usual = ward["sold"][0], core["citySold"][0]
    if price:
        gap = price / usual - 1
        words = "cost about the same as" if abs(gap) < 0.05 else "are cheaper than" if gap < 0 else "cost more than"
        typical = f"A typical one sold for {pounds(price)}, compared with {pounds(usual)}."
        say.append(f"Homes {words} in Liverpool overall. {typical}")
    say.append(homes(ward["v"], city))
    say.append(f"{whole(ward['v'][NOCAR])}% of homes have no car or van. Across Liverpool it is {whole(city[NOCAR])}%.")
    crime = f"Police recorded {more['crimes']:,} crimes in a year."
    here = None
    if central or ward["n"] in CENTRAL:
        crime += VISITORS
    else:
        here, there = rate(more["crimes"], ward["v"][0]), rate(facts["city"]["crimes"], city[0])
        crime += f" That’s {here} per 1,000 residents counted in 2021, compared with {there} across Liverpool."
        if here > BUSY * there:
            crime += VISITORS
    return {"ask": ask(ward["n"]), "say": [*say, crime], "rate": here}


def named(name, start, group, kind, counts, rates, core, facts):
    """The range across the parts that share a name. Their middle prices can't be added up, so they stay apart."""
    city = core["city"]

    def across(what, values, write, overall):
        there = f"Across Liverpool it is {write(overall)}."
        low, high = min(values), max(values)
        if write(low) == write(high):
            return f"{what} are {write(low)} in {'both' if len(values) == 2 else 'all three'}. {there}"
        at = lambda v: group[values.index(v)]["n"]
        return f"{what} run from {write(low)} in {at(low)} to {write(high)} in {at(high)}. {there}"

    prices = across("Typical sold prices", [x["sold"][0] for x in group], pounds, core["citySold"][0])
    if min(x["sold"][1] for x in group) < STEADY:
        prices += " Few homes sold in some parts, so treat the prices as a guide."
    crime = f"Police recorded {sum(counts):,} crimes in a year across these {NUMBER[len(group)]} {kind}."
    if rates is None or None in rates:
        rates = None
        crime += VISITORS
    else:
        usual = rate(facts["city"]["crimes"], city[0])
        crime += " " + across("Crimes per 1,000 residents counted in 2021", rates, lambda v: f"{v:,}", usual)
        if max(rates) > BUSY * usual:
            crime += VISITORS
    cars = across("Homes without a car", [x["v"][NOCAR] for x in group], lambda v: f"{whole(v)}%", city[NOCAR])
    return {"n": name, "ask": ask(name), "say": [start, prices, cars, crime], "rates": rates}


def split_name(name, inside, core, facts, out):
    at = {w["n"]: i for i, w in enumerate(core["wards"])}
    ids = [at[w] for w in inside]
    many = NUMBER[len(ids)]
    start = f"The council splits this part of the city into {many} wards: {listed(inside)}."
    group, rates = [core["wards"][i] for i in ids], [out[i]["rate"] for i in ids]
    counts = [facts["wards"][i]["crimes"] for i in ids]
    return named(name, start, group, "wards", counts, rates, core, facts) | {"wards": ids}


def quarter(name, inside, start, core, facts):
    at = {a["n"]: i for i, a in enumerate(core["areas"])}
    ids = [at[a] for a in inside]
    if len(ids) == 1:
        told = about(core["areas"][ids[0]], facts["areas"][ids[0]], core, facts, central=True)
        return {"n": name, "ask": ask(name), "say": [start, *told["say"]], "rates": None, "areas": ids}
    group = [core["areas"][i] | {"n": f"the {core['areas'][i]['n']} area"} for i in ids]
    counts = [facts["areas"][i]["crimes"] for i in ids]
    return named(name, start, group, "areas", counts, None, core, facts) | {"areas": ids}


def main():
    core, facts = load("core"), load("facts")
    wards = core["wards"]
    out = [about(w, more, core, facts) for w, more in zip(wards, facts["wards"])]
    dates = periods.for_site()
    data = {
        "city": rate(facts["city"]["crimes"], core["city"][0]),
        "dates": f"Sold prices {dates['sales']}. Crimes {dates['crimes']}. Homes, cars and residents from the 2021 Census.",
        "wards": out,
        "names": [split_name(name, inside, core, facts, out) for name, inside in NAMES.items()]
        + [quarter(name, inside, start, core, facts) for name, (inside, start) in QUARTERS.items()],
    }
    print(f"about: {build.write('about', data) / 1e3:.0f} KB")


if __name__ == "__main__":
    main()
