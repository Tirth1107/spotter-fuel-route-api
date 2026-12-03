"""Offline geography helpers: distances and a US place-name -> coordinates index.

The index is built from the public-domain US Census Gazetteer (places + county
subdivisions), so neither the fuel stations nor "City, ST" inputs need a
geocoding API.
"""
import csv
import math
import re
from functools import lru_cache
from pathlib import Path

from django.conf import settings

EARTH_RADIUS_MILES = 3958.8

STATE_NAMES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "district of columbia": "DC",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID", "illinois": "IL",
    "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
    "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
    "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR",
    "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC", "south dakota": "SD",
    "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA",
    "washington": "WA", "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
}

# Census names carry a legal suffix ("Tomah city", "Big Cabin town"); fuel data does not.
_SUFFIX = re.compile(
    r"\s+(city and borough|consolidated government|metropolitan government|unified government|"
    r"urban county|city|town|village|borough|township|plantation|municipality|cdp|charter township|"
    r"\(balance\)|corporation)\b.*$"
)
_ABBREV = [(r"\bst\.?\s", "saint "), (r"\bste\.?\s", "sainte "), (r"\bft\.?\s", "fort "),
           (r"\bmt\.?\s", "mount "), (r"\bn\.?\s", "north "), (r"\bs\.?\s", "south "),
           (r"\be\.?\s", "east "), (r"\bw\.?\s", "west ")]


def haversine_miles(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))


def normalize_place(name):
    s = name.lower().strip()
    s = _SUFFIX.sub("", s)
    s = s + " "
    for pattern, repl in _ABBREV:
        s = re.sub(pattern, repl, s)
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", s).split())


@lru_cache(maxsize=1)
def place_index():
    """{(STATE, normalized name): (lat, lon)}; first (largest-coverage) entry wins."""
    index = {}
    path = Path(settings.BASE_DIR) / "data" / "us_places.csv"
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            point = (float(row["lat"]), float(row["lon"]))
            state = row["state"].upper()
            names = {normalize_place(row["name"])}
            # "Nashville-Davidson metropolitan government (balance)" -> also "nashville"
            if "-" in row["name"]:
                names.add(normalize_place(row["name"].split("-")[0]))
            for name in names:
                index.setdefault((state, name), point)
                index.setdefault((state, name.replace(" ", "")), point)  # "Mc Calla" == "McCalla"
    return index


def lookup_place(city, state):
    name, state = normalize_place(city), state.strip().upper()
    idx = place_index()
    return idx.get((state, name)) or idx.get((state, name.replace(" ", "")))


_LATLON = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


class LocationError(ValueError):
    pass


def resolve_location(text):
    """Accepts "lat,lon" or "City, ST" / "City, State". Returns (lat, lon, label)."""
    if not text or not text.strip():
        raise LocationError("location is required")
    m = _LATLON.match(text)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        if not (18 <= lat <= 72 and -180 <= lon <= -65):
            raise LocationError(f"{text!r} is outside the USA")
        return lat, lon, text.strip()
    parts = [p.strip() for p in text.split(",")]
    if len(parts) < 2:
        raise LocationError(f"use 'City, ST' or 'lat,lon', got {text!r}")
    city, state = parts[0], parts[-1]
    state = STATE_NAMES.get(state.lower(), state).upper()
    if len(state) != 2:
        raise LocationError(f"unknown US state in {text!r}")
    hit = lookup_place(city, state)
    if not hit:
        raise LocationError(f"could not find {city}, {state} in the USA")
    return hit[0], hit[1], f"{city}, {state}"
