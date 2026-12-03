# Fuel Route API

Give it a start and finish in the USA and it returns the driving route, where to fuel up
so the trip is as cheap as possible, and the total fuel cost.

- Truck range: 500 miles per tank
- Fuel economy: 10 miles per gallon
- Fuel prices: `data/fuel-prices-for-be-assessment.csv`
- Routing: [OSRM](https://project-osrm.org/) public server (free, no API key), **one call per trip**

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py load_fuel_stations data/fuel-prices-for-be-assessment.csv
python manage.py runserver
```

## Usage

```
GET /api/route/?start=New York, NY&finish=Los Angeles, CA
```

`start` and `finish` can be `City, ST`, `City, State` or `lat,lon`.

Optional parameters:

| Parameter | Default | Meaning |
|---|---|---|
| `start_fuel_miles` | 500 | How much range is in the tank at the start |
| `stop_cost` | 15 | Dollars one fuel stop is worth in time. Used only to choose stops, not added to the cost. `0` gives the cheapest possible plan, even if it means stopping for 1 gallon to save a cent |

Example response (cut down):

```json
{
  "start": {"name": "New York, NY", "lat": 40.66, "lon": -73.94},
  "finish": {"name": "Los Angeles, CA", "lat": 34.02, "lon": -118.41},
  "distance_miles": 2810.5,
  "drive_hours": 50.3,
  "total_fuel_cost": 705.52,
  "total_gallons": 231.0,
  "fuel_stops": [
    {
      "stop": 1,
      "mile": 396.2,
      "name": "SHEETZ #639",
      "city": "Youngstown",
      "state": "OH",
      "price_per_gallon": 3.059,
      "gallons": 35.7,
      "cost": 109.21
    }
  ],
  "route": {"type": "LineString", "coordinates": [[-73.94, 40.66], "..."]},
  "map_url": "http://127.0.0.1:8000/api/route/map/?start=New York, NY&finish=Los Angeles, CA",
  "routing_api_calls": 1,
  "timing_ms": {"routing_api": 1256, "total": 1367},
  "cached": false
}
```

Open `map_url` in a browser to see the route and the numbered fuel stops on a map.
`postman_collection.json` has a few ready-made requests.

## How it works

**Loading stations** (`load_fuel_stations`). The CSV has addresses but no coordinates, and
geocoding 6,700 addresses through a free API would be slow and rate-limited. Instead, each
station gets the coordinates of its town from the US Census gazetteer (`data/us_places.csv`,
public domain). 6,434 of 6,738 stations are placed; the rest are in Canada or in tiny
unincorporated towns. Duplicate rows keep the lowest price.

**Route** (`routing/osrm.py`). One request to OSRM returns the full road geometry, distance
and drive time.

**Stations along the route** (`routing/stations.py`). Stations are kept in memory in a grid of
0.25° cells. The route is checked every 2 miles, and any station whose town is within 10 miles
of the road is kept with its mile marker.

**Choosing stops** (`routing/fuel_planner.py`). Dynamic programming over (station, fuel left
in the tank in miles). At each station the truck either drives past or stops and fills up to
any level. This finds the cheapest plan, and the `stop_cost` keeps it from making silly
1-gallon stops. For New York to Los Angeles it picks 6 stops for $705.52; the strictly
cheapest plan is $698.48 but needs 17 stops.

**Caching**. The same trip is served from cache for an hour without calling OSRM again.

A coast-to-coast request takes about 1.3 seconds, almost all of it waiting for OSRM. Planning
takes under 0.1 seconds, and a cached trip about 5 ms.

## Assumptions

- The truck starts with a full tank, so the total cost is the fuel bought along the way.
- Station locations are town-level, since the CSV doesn't include coordinates.
- Detours to reach a station aren't counted in the distance.
- The public OSRM server is fine for a demo. Set `OSRM_URL` to use your own.

## Tests

```bash
python manage.py test
```

The fuel planner tests include a brute-force check on 150 random trips. The API tests mock
the OSRM call.
