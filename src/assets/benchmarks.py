"""Medición opcional en la base de pruebas: python src/manage.py test assets.benchmarks."""

from statistics import median
from time import perf_counter

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from .models import Asset, AssetMovement, MovementType
from .tests.helpers import make_catalog, make_user


class NavigationBenchmark(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.reader = make_user("benchmark", "Operador")
        admin = make_user("registrador", "Administrador")
        kind, a, b = make_catalog()
        assets = Asset.objects.bulk_create([
            Asset(tag=f"VFD-{i:05}", name="" if i % 10 == 4 else f"Motor {i}", asset_type=kind)
            for i in range(10_000)
        ], batch_size=500)
        movements = []
        for i, asset in enumerate(assets):
            group = i % 10
            if group < 2:
                continue
            movements.append(AssetMovement(asset=asset, movement_type=MovementType.CHECK_IN,
                                           to_zone=a, performed_by=admin))
            if group < 6:
                movements.append(AssetMovement(asset=asset, movement_type=MovementType.RELOCATION,
                                               from_zone=a, to_zone=b, performed_by=cls.reader))
            if group < 4:
                movements.append(AssetMovement(asset=asset, movement_type=MovementType.DECOMMISSION,
                                               from_zone=b, performed_by=admin))
        AssetMovement.objects.bulk_create(movements, batch_size=500)

    def test_first_page(self):
        self.client.force_login(self.reader)
        for view in ("assets:list", "assets:anomalies"):
            url = reverse(view)
            self.client.get(url)  # calentar plantillas y sesión
            times = []
            for _ in range(3):
                with CaptureQueriesContext(connection) as queries:
                    start = perf_counter()
                    response = self.client.get(url)
                    times.append((perf_counter() - start) * 1000)
                self.assertEqual(response.status_code, 200)
            expected = 10_000 if view == "assets:list" else 5_000
            self.assertEqual(response.context["page"].paginator.count, expected)
            self.assertEqual(response.content.count(b'class="asset-link"'), 25)
            print(connection.vendor, view, f"{median(times):.1f} ms", len(response.content),
                  "bytes", len(queries), "SQL", response.content.count(b'class="asset-link"'), "filas",
                  flush=True)
