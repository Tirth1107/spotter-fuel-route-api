import csv
import math
import re
from functools import lru_cache

from django.conf import settings

EARTH_RADIUS_MILES = 3958.8

STATES = {
    "alabama": "AL",
    "alaska": "AK",
    "arizona": "AZ",
    "arkansas": "AR",
    "california": "CA",
    "colorado": "CO",
    "connecticut": "CT",
    "delaware": "DE",
    "district of columbia": "DC",
    "florida": "FL",
    "georgia": "GA",
    "hawaii": "HI",
    "idaho": "ID",
    "illinois": "IL",
    "indiana": "IN",
    "iowa": "IA",
    "kansas": "KS",
    "kentucky": "KY",
    "louisiana": "LA",
    "maine": "ME",
    "maryland": "MD",
    "massachusetts": "MA",
    "michigan": "MI",
    "minnesota": "MN",
    "mississippi": "MS",
    "missouri": "MO",
    "montana": "MT",
    "nebraska": "NE",
    "nevada": "NV",
    "new hampshire": "NH",
    "new jersey": "NJ",
    "new mexico": "NM",
    "new york": "NY",
    "north carolina": "NC",
    "north dakota": "ND",
    "ohio": "OH",
    "oklahoma": "OK",
    "oregon": "OR",
    "pennsylvania": "PA",
    "rhode island": "RI",
    "south carolina": "SC",
    "south dakota": "SD",
    "tennessee": "TN",
    "texas": "TX",
    "utah": "UT",
    "vermont": "VT",
    "virginia": "VA",
    "washington": "WA",
    "west virginia": "WV",
    "wisconsin": "WI",
    "wyoming": "WY",
}

# Census names end with the place type ("Tomah city", "Big Cabin town"), the fuel CSV doesn't.
PLACE_TYPE = re.compile(
    r"\s+(city and borough|consolidated government|metropolitan government|unified government|"
    r"urban county|charter township|city|town|village|borough|township|plantation|municipality|cdp)\b.*$"
)
ABBREVIATIONS = {"st": "saint", "ste": "sainte", "ft": "fort", "mt": "mount"}


class LocationError(ValueError):
    pass


def distance_miles(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(math.radians, (lat1, lon1, lat2, lon2))
    a = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))


def clean_place_name(name):
    name = PLACE_TYPE.sub("", name.lower().strip())
    words = re.sub(r"[^a-z0-9 ]", " ", name).split()
    return " ".join(ABBREVIATIONS.get(w, w) for w in words)


@lru_cache
def load_places():
    """(state, name) -> (lat, lon) for every US city and town in the Census gazetteer."""
    places = {}
    with open(settings.BASE_DIR / "data" / "us_places.csv", newline="") as f:
        for row in csv.DictReader(f):
            point = (float(row["lat"]), float(row["lon"]))
            names = {clean_place_name(row["name"])}
            if "-" in row["name"]:  # "Nashville-Davidson metropolitan government"
                names.add(clean_place_name(row["name"].split("-")[0]))
            for name in names:
                places.setdefault((row["state"], name), point)
                places.setdefault((row["state"], name.replace(" ", "")), point)  # "Mc Calla" vs "McCalla"
    return places


def find_place(city, state):
    name = clean_place_name(city)
    state = state.strip().upper()
    places = load_places()
    return places.get((state, name)) or places.get((state, name.replace(" ", "")))


def parse_location(text):
    """Accepts "lat,lon", "City, ST" or "City, State". Returns (lat, lon, label)."""
    text = (text or "").strip()
    if not text:
        raise LocationError("This field is required.")

    numbers = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", text)
    if numbers:
        lat, lon = float(numbers[1]), float(numbers[2])
        if not (18 <= lat <= 72 and -180 <= lon <= -65):
            raise LocationError(f"{text} is not in the USA.")
        return lat, lon, text

    if "," not in text:
        raise LocationError("Use 'City, ST' or 'lat,lon'.")
    city, state = (part.strip() for part in text.rsplit(",", 1))
    state = STATES.get(state.lower(), state.upper())
    point = find_place(city, state)
    if not point:
        raise LocationError(f"Could not find {city}, {state} in the USA.")
    return point[0], point[1], f"{city}, {state}"
