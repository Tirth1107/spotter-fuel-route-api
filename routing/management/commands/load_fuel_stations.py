import csv
from decimal import Decimal, InvalidOperation

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from routing.geo import lookup_place
from routing.models import FuelStation
from routing.stations import station_index


def _col(row, *names):
    for n in names:
        for k, v in row.items():
            if k and k.strip().lower() == n:
                return (v or "").strip()
    return ""


class Command(BaseCommand):
    help = "Load the fuel price CSV and place every station on the map (offline, no API calls)."

    def add_arguments(self, parser):
        parser.add_argument("csv_path")

    def handle(self, csv_path, **opts):
        try:
            f = open(csv_path, newline="", encoding="utf-8-sig")
        except OSError as e:
            raise CommandError(e)
        best = {}  # one row per station: the lowest listed price
        with f:
            for row in csv.DictReader(f):
                try:
                    price = Decimal(_col(row, "retail price", "price"))
                    opis = int(_col(row, "opis truckstop id", "id"))
                except (InvalidOperation, ValueError):
                    continue
                if opis not in best or price < best[opis]["price"]:
                    rack = _col(row, "rack id")
                    best[opis] = dict(
                        opis_id=opis, name=_col(row, "truckstop name", "name"),
                        address=_col(row, "address"), city=_col(row, "city"),
                        state=_col(row, "state").upper(), rack_id=int(rack) if rack.isdigit() else None,
                        price=price,
                    )
        if not best:
            raise CommandError("no rows read: check the CSV columns")
        missing = 0
        objs = []
        for d in best.values():
            hit = lookup_place(d["city"], d["state"])
            missing += hit is None
            objs.append(FuelStation(**d, lat=hit and hit[0], lon=hit and hit[1]))
        with transaction.atomic():
            FuelStation.objects.all().delete()
            FuelStation.objects.bulk_create(objs, batch_size=2000)
        station_index.cache_clear()
        self.stdout.write(self.style.SUCCESS(
            f"Loaded {len(objs)} stations; {len(objs) - missing} placed on the map, "
            f"{missing} skipped (town not found in the Census gazetteer)."
        ))
