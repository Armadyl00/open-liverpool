"""Counts for each Census question. Different tables can have slightly different totals."""

import build

GENERAL_HEALTH = {
    "healthVeryGood": "Very good health",
    "healthGood": "Good health",
    "healthFair": "Fair health",
    "healthBad": "Bad health",
    "healthVeryBad": "Very bad health",
}

QUESTIONS = {
    "ts003": {
        "households": ["composition: Total"],
        "olderAlone": ["One person household: Aged 66 years and over"],
        "lone": ["Single family household: Lone parent family"],
        "loneKids": ["Lone parent family: With dependent children"],
        "children": [
            "Married or civil partnership couple: Dependent children",
            "Cohabiting couple family: With dependent children",
            "Lone parent family: With dependent children",
            "Other household types: With dependent children",
        ],
    },
    "ts045": {
        "carsBase": ["Total: All households"],
        "noCar": ["No cars or vans in household"],
        "twoCars": ["2 cars or vans in household", "3 or more cars or vans in household"],
    },
    "ts052": {"bedsBase": ["Total: All households"], "spare": ["bedrooms: +1", "bedrooms: +2 or more"]},
    "ts037": {
        "healthBase": ["General health: Total: All usual residents"],
        **{key: [f"General health: {answer}"] for key, answer in GENERAL_HEALTH.items()},
    },
    "ts038": {"people": ["Total: All usual residents"], "disabled": ["Disability: Disabled under the Equality Act"]},
    "ts039": {
        "overFive": ["Total: All usual residents aged 5 and over"],
        "carers": [
            f"Provides {hours} unpaid care a week" for hours in ("19 hours or less", "20 to 49 hours", "50 or more hours")
        ],
    },
    "ts030": {
        "religionBase": ["Total: All usual residents"],
        **{
            name: [name]
            for name in (
                "Christian",
                "Muslim",
                "Buddhist",
                "Hindu",
                "Jewish",
                "Sikh",
                "Other religion",
                "No religion",
                "Not answered",
            )
        },
    },
    "ts054": {
        "tenureBase": ["Total: All households"],
        "owned": ["household: Owned"],
        "social": ["household: Social rented"],
        "landlord": ["Private landlord or letting agency"],
    },
}


def detail(city):
    for table, questions in QUESTIONS.items():
        whole = build.census(table, "ltla")[build.CITY]
        columns = {key: [build.column(whole, word) for word in group] for key, group in questions.items()}

        def add(target, row, columns=columns):
            target.setdefault("census", {}).update({k: sum(int(row[c]) for c in fields) for k, fields in columns.items()})

        add(city.out["city"], whole)
        for level, source in (("areas", build.census(table)), ("wards", build.ward_census(table))):
            for place, x in zip(getattr(city, level), city.out[level], strict=True):
                add(x, source[place["c"]])
    # Age-standardised general health is published for boroughs, but not for small areas or wards.
    standardised = build.census("ts037asp", "ltla")[build.CITY]
    city.out["city"]["healthStandardised"] = {
        key: float(standardised[build.column(standardised, f"General Health: {answer}")])
        for key, answer in GENERAL_HEALTH.items()
    }
    languages = build.census("ts024", "ltla")[build.CITY]
    # Use only leaf categories so, for example, British Sign Language isn't counted twice.
    prefix = "Main language (detailed): "
    labels = [k for k in languages if k.startswith(prefix) and not k.startswith(prefix + "Total:")]
    counts = {k.split(": ")[-1]: int(languages[k]) for k in labels if not any(o.startswith(k + ": ") for o in labels)}
    if sum(counts.values()) != int(languages[build.column(languages, "Total: All usual residents aged 3 years and over")]):
        raise ValueError("Main language categories do not match the published total")
    city.out["city"]["languages"] = counts
    city.out["history"] = [historical(year) for year in (2001, 2011)]


def historical(year):
    def read(topic, field="CELL_NAME"):
        counts = {}
        for row in build.rows(f"census{year}_{topic}.csv"):
            if row["GEOGRAPHY_CODE"] != build.CITY:
                continue
            label = row[field]
            if label in counts:
                raise ValueError(f"Duplicate {year} Census cell: {build.CITY} {label}")
            counts[label] = int(row["OBS_VALUE"])
        return counts

    cars = read("cars")
    tenure = read("tenure", "C_TENHUK11_NAME" if year == 2001 else "CELL_NAME")
    counts = {
        "carsBase": cars["All categories: Car or van availability"],
        "noCar": cars["No cars or vans in household"],
        "twoCars": sum(cars[f"{n} cars or vans in household"] for n in ("2", "3", "4 or more")),
    }
    if year == 2001:
        return counts | {
            "tenureBase": tenure["All categories: Tenure"],
            "owned": tenure["Owned outright"] + tenure["Owned with a mortgage or loan"],
            "social": tenure["Rented from council(local authority)"]
            + tenure["Rented from a housing association/registered social landlord"],
            "landlord": tenure["Rented from a private landlord or letting agency"],
        }
    return counts | {
        "tenureBase": tenure["All households"],
        "owned": tenure["Owned"],
        "social": tenure["Social rented"],
        "landlord": tenure["Private rented: Private landlord or letting agency"],
    }
