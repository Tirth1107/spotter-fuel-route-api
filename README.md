# Fuel Route API

A Django API that takes a start and finish anywhere in the USA and returns:

- the driving route (GeoJSON) and a link to an interactive map of it,
- the cheapest places to fuel up along the way, for a vehicle with a **500-mile range**,
- the total fuel cost at **10 miles per gallon**.

It makes **one** call to an external API per trip (the OSRM route), and nothing else
leaves the server: fuel stations and "City, ST" inputs are placed on the map from the
US Census gazetteer bundled in `data/`.

## Run it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py load_fuel_stations data/fuel-prices-for-be-assessment.csv
python manage.py runserver
```

```bash
curl "http://127.0.0.1:8000/api/route/?start=New%20York,%20NY&finish=Los%20Angeles,%20CA"
```

Open the `map_url` from the response in a browser to see the route and the stops.

### Endpoints

| Method | Path | Returns |
|---|---|---|
| GET | `/api/route/?start=…&finish=…` | JSON plan (below) |
| GET | `/api/route/map/?start=…&finish=…` | HTML map (Leaflet + Esri street tiles, no key) of the same plan |

`start` and `finish` accept `City, ST`, `City, State` or `lat,lon`.
Optional:
- `start_fuel_miles` (0–500, default 500 = full tank at the start)
- `stop_cost` (USD, default 15): what one fuel stop is worth in time when choosing stops. `0` gives the strictly cheapest plan, which can include 1-gallon top-ups to save a fraction of a cent.

### Response (shortened)

```json
{
  "distance_miles": 2810.5,
  "fuel_stops": [
    {"stop": 1, "mile_marker": 455.2, "name": "…", "city": "…", "state": "OH",
     "price_per_gallon": 3.199, "gallons": 45.5, "cost": 145.55}
  ],
  "total_gallons_purchased": 231.0,
  "total_fuel_cost": 742.18,
  "route": {"type": "LineString", "coordinates": [[-74.0, 40.7], "…"]},
  "map_url": "http://127.0.0.1:8000/api/route/map/?start=…",
  "external_api_calls": 1,
  "timing_ms": {"routing_api": 1300, "optimisation": 40},
  "cached": false
}
```

## How it works

1. **Load once** (`load_fuel_stations`): reads the price CSV, keeps the lowest price per
   station, and gives each station the coordinates of its town from the Census gazetteer
   (places + county subdivisions, public domain). No geocoding API, so loading is instant.
2. **Route** (`routing/routing_api.py`): one request to OSRM (`router.project-osrm.org`,
   free, no key) for the full road geometry, distance and time.
3. **Stations on the route** (`routing/stations.py`): stations sit in an in-memory grid
   built once per process; the route is sampled every 2 miles and every station within
   10 miles of it gets a mile marker. A coast-to-coast route takes tens of milliseconds.
4. **Cheapest plan** (`routing/optimizer.py`): dynamic programming over (station, miles of
   fuel in the tank) in 1-mile steps. At each station the truck drives past or stops and fills
   to any level; each stop is charged `stop_cost` when comparing plans. A running minimum makes
   each station O(500), so ~450 stations take well under 0.1 s. With `stop_cost=0` a test checks it
   against a brute-force solver on 150 random routes. New York → Los Angeles: 6 stops and $705.52
   (the strictly cheapest plan is $698.48 but needs 17 stops).
5. **Caching**: identical trips are served from cache with no external call.

## Assumptions

- The vehicle starts with a full tank (change with `start_fuel_miles`); the total cost is
  the fuel bought along the way.
- A station counts as "on the route" if its town is within 10 miles of the road
  (`FUEL_CORRIDOR_MILES`). Station positions are town-level, since the CSV has addresses
  but no coordinates.
- Stations whose town is not in the gazetteer are skipped: 6,435 of 6,738 stations are placed;
  the rest are in Canada (outside the USA) or tiny unincorporated postal towns.
- The fuel cost counts only fuel; `stop_cost` only influences which stops are chosen.
- The public OSRM demo server is fine for a demo; set `OSRM_URL` to a self-hosted OSRM for production.

## Tests

```bash
python manage.py test
```
