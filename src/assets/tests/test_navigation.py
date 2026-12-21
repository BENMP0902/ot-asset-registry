"""Etapa 3: paginación, orden estable, retorno y última zona conocida."""

from urllib.parse import parse_qs, urlsplit

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from assets import services
from assets.models import Asset, AssetMovement, MovementType

from .helpers import make_catalog, make_user


class NavigationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user("admin", "Administrador")
        cls.reader = make_user("lector", "Operador")
        cls.kind, cls.a, cls.b = make_catalog()
        cls.inventory = reverse("assets:list")
        cls.report = reverse("assets:anomalies")
        Asset.objects.bulk_create([
            Asset(tag=f"PLC-{i:03}", name="Área & línea", asset_type=cls.kind) for i in range(55)
        ])
        cls.moved = services.register_asset(user=cls.admin, tag="VFD-001", name="Bomba",
                                            asset_type=cls.kind, zone=cls.a)
        services.relocate_asset(user=cls.admin, asset=cls.moved, to_zone=cls.b)
        cls.retired = services.register_asset(user=cls.admin, tag="VFD-002", name="Motor",
                                              asset_type=cls.kind, zone=cls.a)
        services.relocate_asset(user=cls.reader, asset=cls.retired, to_zone=cls.b)
        services.decommission_asset(user=cls.admin, asset=cls.retired, note="Retiro")

    def setUp(self):
        self.client.force_login(self.reader)

    def test_paging_is_stable_when_all_names_match(self):
        for url in (self.inventory, self.report):
            tags = []
            for number, size in [(1, 25), (2, 25), (3, 5)]:
                res = self.client.get(url, {"q": "PLC", "orden": "nombre", "pagina": number})
                page = res.context["page"]
                self.assertEqual(page.paginator.count, 55)
                self.assertEqual(len(page), size)
                tags.extend(a.tag for a in page)
            self.assertEqual(tags, [f"PLC-{i:03}" for i in range(55)])

    def test_out_of_range_and_invalid_parameters(self):
        for url in (self.inventory, self.report):
            for value, expected in [("-1", 1), ("nada", 1), ("0", 1), ("999", 3)]:
                with self.subTest(url=url, value=value):
                    res = self.client.get(url, {"pagina": value, "orden": "invalido", "extra": "ignorado"})
                    self.assertEqual(res.context["page"].number, expected)
                    self.assertNotContains(res, "invalido")
                    self.assertNotContains(res, "ignorado")
            empty = self.client.get(url, {"q": "No existe", "pagina": 8})
            self.assertEqual(empty.context["page"].number, 1)
            self.assertEqual(empty.context["page"].paginator.count, 0)

    def test_sort_whitelist_and_descending(self):
        for url, column in [(self.inventory, "estado"), (self.report, "categoria")]:
            for order in ("etiqueta", "nombre", "tipo", "zona", column):
                for prefix in ("", "-"):
                    res = self.client.get(url, {"orden": prefix + order})
                    self.assertEqual(res.context["order"], prefix + order)
                    self.assertEqual(len(res.context["page"]), 25)
            res = self.client.get(url, {"orden": "-etiqueta"})
            self.assertEqual(res.context["page"][0].tag, "VFD-002")

    def test_last_zone_is_independent_of_current_and_history(self):
        for url in (self.inventory, self.report):
            old = self.client.get(url, {"ultima_zona": self.a.pk})
            self.assertEqual(old.context["page"].paginator.count, 0)
            res = self.client.get(url, {"ultima_zona": self.b.pk})
            expected = [self.moved, self.retired] if url == self.inventory else [self.retired]
            self.assertEqual(list(res.context["page"]), expected)
            self.assertContains(res, f"Última: {self.b.code}")
            self.assertContains(res, "Sin zona")
        current = self.client.get(self.inventory, {"zona": self.b.pk, "ultima_zona": self.b.pk})
        self.assertEqual(list(current.context["assets"]), [self.moved])
        retired = self.client.get(self.inventory, {"estado": "baja", "ultima_zona": self.b.pk})
        self.assertEqual(list(retired.context["assets"]), [self.retired])

    def test_invalid_last_zone_is_not_repeated_in_links(self):
        for url in (self.inventory, self.report):
            res = self.client.get(url, {"q": "PLC", "ultima_zona": "99999999999999999999"})
            self.assertEqual(res.context["page"].paginator.count, 55)
            self.assertContains(res, "Última zona conocida» no es válido")
            self.assertNotContains(res, "99999999999999999999")

    def test_report_keeps_global_counts_when_searching_and_paging(self):
        res = self.client.get(self.report, {"q": "ÁREA & LÍNEA", "categoria": "sin_alta", "pagina": 3})
        self.assertContains(res, "Activos reportados (56)")
        self.assertContains(res, "Sin alta registrada (55)")
        self.assertContains(res, "Dados de baja (1)")
        self.assertEqual(len(res.context["page"]), 5)

    def test_results_are_limited_by_database(self):
        for url in (self.inventory, self.report):
            with CaptureQueriesContext(connection) as queries:
                self.client.get(url, {"pagina": 2})
            sql = [q["sql"] for q in queries if 'FROM "assets_asset"' in q["sql"]]
            self.assertTrue(any("LIMIT 25 OFFSET 25" in q for q in sql))
            self.assertFalse([q for q in sql if "COUNT(" not in q and "LIMIT 25" not in q])

    def test_return_preserves_filters_order_page_and_origin(self):
        for url in (self.inventory, self.report):
            params = {"q": "Área & línea", "orden": "-nombre", "pagina": "2"}
            if url == self.report:
                params["categoria"] = "sin_alta"
            else:
                params["tipo"] = str(self.kind.pk)
            listing = self.client.get(url, params)
            asset = listing.context["page"][0]
            detail = reverse("assets:detail", args=[asset.pk]) + listing.context["nav_suffix"]
            page = self.client.get(detail)
            back = urlsplit(page.context["back_url"])
            self.assertEqual(back.path, url)
            self.assertEqual(parse_qs(back.query), {k: [v] for k, v in params.items()})

    def test_return_never_uses_an_external_destination(self):
        url = reverse("assets:detail", args=[self.moved.pk])
        res = self.client.get(url, {"origen": "//example.org", "next": "https://example.org"})
        self.assertEqual(res.context["back_url"], self.inventory)
        self.assertNotContains(res, "example.org")

    def test_relocate_redirect_keeps_navigation(self):
        url = reverse("assets:relocate", args=[self.moved.pk])
        res = self.client.post(url + "?q=Bomba&orden=-tipo", {"to_zone": self.a.pk})
        self.assertEqual(res.status_code, 302)
        self.assertEqual(parse_qs(urlsplit(res.url).query), {"q": ["Bomba"], "orden": ["-tipo"]})

    def test_search_is_literal_and_case_insensitive_in_both_lists(self):
        Asset.objects.create(tag="SEN-1", name="Módulo [A].*", asset_type=self.kind)
        for url in (self.inventory, self.report):
            for term in ("MÓDULO", "[A].*", ".*"):
                with self.subTest(url=url, term=term):
                    res = self.client.get(url, {"q": term})
                    self.assertEqual([a.tag for a in res.context["page"]], ["SEN-1"])

    def test_report_card_icons_use_local_symbols(self):
        report = self.client.get(self.report, {"q": "PLC", "categoria": "sin_alta"})
        for icon in ("layers", "warn", "file", "minus"):
            self.assertContains(report, f'<use href="#i-{icon}"')

    def test_legacy_decommission_without_origin_uses_last_recorded_zone(self):
        AssetMovement.objects.create(
            asset=self.moved, movement_type=MovementType.DECOMMISSION, performed_by=self.admin,
        )
        for url in (self.inventory, self.report):
            res = self.client.get(url, {"ultima_zona": self.b.pk, "q": self.moved.tag})
            self.assertEqual(len(res.context["page"]), 1)
            asset = res.context["page"][0]
            self.assertIsNone(asset.zone_code)
            self.assertEqual(asset.last_zone_code, self.b.code)

    def test_inventory_reads_zone_catalog_once_for_both_selectors(self):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(self.inventory)
        self.assertContains(response, str(self.a), count=2)
        self.assertEqual(sum('FROM "assets_zone"' in q["sql"] for q in queries), 1)
