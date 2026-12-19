"""Integración de las vistas de inventario, los temas y el reporte RF-11."""

from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from assets import services
from assets.models import Asset

from .helpers import make_catalog, make_user


class InterfaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user("jefe", "Administrador")
        cls.operator = make_user("tecnico", "Operador")
        cls.asset_type, cls.zone, _ = make_catalog()
        cls.active = services.register_asset(
            user=cls.admin, tag="PLC-001", name="Controlador",
            asset_type=cls.asset_type, zone=cls.zone,
        )
        cls.orphan = Asset.objects.create(tag="", name="Módulo auxiliar", asset_type=cls.asset_type)
        cls.report = reverse("assets:anomalies")

    def test_theme_picker_on_login_and_asset_pages(self):
        self.assert_theme_picker(self.client.get(reverse("login")))
        self.client.force_login(self.admin)
        urls = [reverse("assets:list"), self.report, reverse("assets:register")]
        urls.extend(reverse(f"assets:{view}", args=[self.active.pk])
                    for view in ("detail", "relocate", "decommission"))
        for url in urls:
            with self.subTest(url=url):
                self.assert_theme_picker(self.client.get(url))

    def assert_theme_picker(self, page):
        self.assertContains(page, 'aria-label="Tema visual"')
        for theme in ("industrial", "cyber", "contrast"):
            self.assertContains(page, f'data-theme-choice="{theme}"', count=1)

    def test_theme_files_are_served_locally(self):
        page = self.client.get(reverse("login"))
        for path in ("assets/registry.css", "assets/themes.js"):
            self.assertIsNotNone(finders.find(path))
            self.assertContains(page, f"/static/{path}")

    def test_multiple_categories_share_one_row_and_link(self):
        self.client.force_login(self.operator)
        page = self.client.get(self.report)
        self.assertContains(page, "Activos reportados (1)")
        self.assertContains(page, "Sin alta registrada (1)")
        self.assertContains(page, "Datos incompletos (1)")
        self.assertContains(page, reverse("assets:detail", args=[self.orphan.pk]), count=1)
        self.assertNotContains(page, self.active.tag)

    def test_report_combines_category_and_text_without_changing_counts(self):
        self.client.force_login(self.operator)
        Asset.objects.create(tag="PLC-002", name="Módulo remoto", asset_type=self.asset_type)
        page = self.client.get(self.report, {"categoria": "incompletos", "q": "MÓDULO"})
        self.assertContains(page, "Módulo auxiliar")
        self.assertNotContains(page, "Módulo remoto")
        self.assertContains(page, "Activos reportados (2)")
        page = self.client.get(self.report, {"categoria": "sin_alta", "q": "remoto"})
        self.assertContains(page, "Módulo remoto")
        self.assertNotContains(page, "Módulo auxiliar")

    def test_report_unknown_category_and_html_input_are_safe(self):
        self.client.force_login(self.operator)
        page = self.client.get(self.report, {"categoria": "<script>bad()</script>"})
        self.assertContains(page, "Módulo auxiliar")
        self.assertNotContains(page, "bad()")
        page = self.client.get(self.report, {"q": "<script>bad()</script>"})
        self.assertNotContains(page, "<script>bad()</script>")
        self.assertContains(page, "No hay coincidencias")

    def test_missing_tag_has_accessible_identifier_in_inventory_and_detail(self):
        self.client.force_login(self.operator)
        for url in (reverse("assets:list"), reverse("assets:detail", args=[self.orphan.pk])):
            self.assertContains(self.client.get(url), f"Activo #{self.orphan.pk}")
