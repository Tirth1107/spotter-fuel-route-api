import csv
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from routing.locations import find_place
from routing.models import FuelStation
from routing.stations import stations_by_cell


class Command(BaseCommand):
    help = "Load the fuel prices CSV and find each station's location (no API calls)."

    def add_arguments(self, parser):
        parser.add_argument("csv_file")

    def handle(self, csv_file, **options):
        # The file lists some stations more than once; keep the cheapest price for each.
        cheapest = {}
        with open(csv_file, newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                station_id = int(row["OPIS Truckstop ID"])
                price = Decimal(row["Retail Price"])
                if station_id not in cheapest or price < cheapest[station_id].price:
                    cheapest[station_id] = FuelStation(
                        opis_id=station_id,
                        name=row["Truckstop Name"].strip(),
                        address=row["Address"].strip(),
                        city=row["City"].strip(),
                        state=row["State"].strip(),
                        rack_id=int(row["Rack ID"]) if row["Rack ID"].strip().isdigit() else None,
                        price=price,
                    )

        not_found = 0
        for station in cheapest.values():
            point = find_place(station.city, station.state)
            if point:
                station.lat, station.lon = point
            else:
                not_found += 1

        with transaction.atomic():
            FuelStation.objects.all().delete()
            FuelStation.objects.bulk_create(cheapest.values(), batch_size=1000)
        stations_by_cell.cache_clear()

        self.stdout.write(
            self.style.SUCCESS(
                f"Loaded {len(cheapest)} stations. {not_found} could not be placed on the map "
                "(towns outside the USA or not in the Census list) and will be ignored."
            )
        )
