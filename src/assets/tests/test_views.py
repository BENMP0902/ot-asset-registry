"""
Pruebas FUNCIONALES: el sistema visto desde HTTP, como lo usaría un navegador (o un atacante).
"""

from unittest.mock import patch

from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from assets import services
from assets.models import Asset, AssetStatus, AssetType, Zone

from .helpers import make_catalog, make_user


class ViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin_user = make_user("jefe", "Administrador")
        cls.operator = make_user("tecnico", "Operador")
        cls.asset_type, cls.z1, cls.z2 = make_catalog()

    def setUp(self):
        self.admin_client = Client()
        self.admin_client.force_login(self.admin_user)      # sesión iniciada sin pasar por el formulario
        self.operator_client = Client()
        self.operator_client.force_login(self.operator)
        self.register_url = reverse("assets:register")

    def form_data(self, tag, name="Tablero de distribución"):
        return {"tag": tag, "name": name, "asset_type": self.asset_type.pk,
                "zone": self.z1.pk, "description": "", "note": ""}

    def make_asset(self, tag="TAB-001"):
        return services.register_asset(user=self.admin_user, tag=tag, name="Tablero",
                                       asset_type=self.asset_type, zone=self.z1)

    # --- Autenticación ---

    def test_anonymous_is_redirected_to_login(self):
        list_url = reverse("assets:list")
        response = Client().get(list_url)
        self.assertRedirects(response, f"{reverse('login')}?next={list_url}")

    def test_logout_requires_post(self):
        self.assertEqual(self.operator_client.get(reverse("logout")).status_code, 405)
        self.assertRedirects(self.operator_client.post(reverse("logout")), reverse("login"))

    # --- Autorización de lecturas (RF-10) ---

    def test_read_views_protect_inventory(self):
        asset = self.make_asset()
        urls = [
            reverse("assets:list"),
            reverse("assets:detail", args=[asset.pk]),
            reverse("assets:anomalies"),
        ]
        nobody = Client()
        nobody.force_login(make_user("sin_grupo"))
        for url in urls:
            with self.subTest(url=url):
                self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")
                self.assertNotContains(nobody.get(url), asset.tag, status_code=403)
                for client in (self.operator_client, self.admin_client):
                    self.assertEqual(client.get(url).status_code, 200)

    def test_read_views_respect_service_denial(self):
        # El usuario pasa el decorador. La vista aún debe respetar la decisión del servicio.
        pk = self.make_asset().pk
        cases = [
            ("detail", "get_asset", {"pk": pk}),
            ("relocate", "get_asset", {"pk": pk}),
            ("decommission", "get_asset", {"pk": pk}),
            ("anomalies", "anomaly_report", {}),
        ]
        for view, service, kwargs in cases:
            with self.subTest(view=view), patch.object(services, service, side_effect=PermissionDenied) as read:
                response = self.admin_client.get(reverse(f"assets:{view}", kwargs=kwargs))
                self.assertEqual(response.status_code, 403)
                read.assert_called_once_with(user=self.admin_user, **kwargs)

    def test_read_permission_alone_does_not_allow_movements(self):
        asset = self.make_asset()
        user = make_user("solo_lectura")
        user.user_permissions.add(Permission.objects.get(
            content_type__app_label="assets", codename="view_asset",
        ))
        self.client.force_login(user)
        self.assertContains(self.client.get(reverse("assets:detail", args=[asset.pk])), asset.tag)
        for view, data in [("relocate", {"to_zone": self.z2.pk}), ("decommission", {"note": "Retiro"})]:
            with self.subTest(view=view):
                url = reverse(f"assets:{view}", args=[asset.pk])
                self.assertEqual(self.client.get(url).status_code, 403)
                self.assertEqual(self.client.post(url, data).status_code, 403)
        self.assertEqual(asset.movements.count(), 1)

    def test_movement_views_require_read_permission_before_get_or_post(self):
        asset = self.make_asset()
        user = make_user("solo_acciones")
        user.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="assets", codename__in=["relocate_asset", "decommission_asset"],
        ))
        self.assertTrue(user.has_perms(["assets.relocate_asset", "assets.decommission_asset"]))
        self.assertFalse(user.has_perm("assets.view_asset"))
        self.client.force_login(user)
        for view, data in [("relocate", {"to_zone": self.z2.pk}), ("decommission", {"note": "Retiro"})]:
            for pk in (asset.pk, asset.pk + 1):
                with self.subTest(view=view, pk=pk):
                    url = reverse(f"assets:{view}", args=[pk])
                    self.assertNotContains(self.client.get(url), asset.tag, status_code=403)
                    self.assertEqual(self.client.post(url, data).status_code, 403)
        self.assertEqual(asset.movements.count(), 1)

    def test_authorized_views_return_404_for_missing_asset(self):
        for view in ("detail", "relocate", "decommission"):
            with self.subTest(view=view):
                url = reverse(f"assets:{view}", args=[999])
                self.assertEqual(self.admin_client.get(url).status_code, 404)

    # --- Alta ---

    def test_admin_registers_asset_through_form(self):
        response = self.admin_client.post(self.register_url, self.form_data("TAB-001"))
        asset = Asset.objects.get(tag="TAB-001")
        self.assertRedirects(response, reverse("assets:detail", args=[asset.pk]))
        self.assertEqual(asset.current_zone(), self.z1)

    def test_operator_forced_browsing_gets_custom_403(self):
        for method in ("get", "post"):
            with self.subTest(method):
                response = getattr(self.operator_client, method)(self.register_url, self.form_data("TAB-X"))
                self.assertEqual(response.status_code, 403)          # la página amable conserva el 403
                self.assertTemplateUsed(response, "403.html")
                self.assertContains(response, "No tienes permiso", status_code=403)
        self.assertFalse(Asset.objects.filter(tag="TAB-X").exists())

    def test_403_page_does_not_leak_internal_permission_names(self):
        asset = self.make_asset()
        response = self.operator_client.post(reverse("assets:decommission", args=[asset.pk]), {"note": "x"})
        self.assertNotContains(response, "decommission_asset", status_code=403)   # CWE-209

    # --- Lo que ve cada rol (comodidad visual; la seguridad la prueban los 403) ---

    def test_detail_shows_actions_by_role(self):
        url = reverse("assets:detail", args=[self.make_asset().pk])
        operator_page = self.operator_client.get(url)
        admin_page = self.admin_client.get(url)
        self.assertContains(operator_page, "Reubicar")
        self.assertNotContains(operator_page, "Dar de baja")
        self.assertContains(admin_page, "Dar de baja")

    # --- Reubicación y baja ---

    def test_operator_relocates_and_sees_service_errors(self):
        asset = self.make_asset()
        url = reverse("assets:relocate", args=[asset.pk])
        response = self.operator_client.post(url, {"to_zone": self.z2.pk, "note": ""})
        self.assertRedirects(response, reverse("assets:detail", args=[asset.pk]))
        self.assertEqual(asset.current_zone(), self.z2)

        response = self.operator_client.post(url, {"to_zone": self.z2.pk, "note": ""})
        self.assertContains(response, "ya está en esa zona")           # error del servicio en el formulario

    def test_decommission_requires_reason_then_succeeds(self):
        asset = self.make_asset()
        url = reverse("assets:decommission", args=[asset.pk])
        self.assertEqual(self.admin_client.post(url, {"note": "   "}).status_code, 200)
        self.assertEqual(asset.current_status(), AssetStatus.ACTIVE)

        self.admin_client.post(url, {"note": "Fin de vida útil"})
        self.assertEqual(asset.current_status(), AssetStatus.DECOMMISSIONED)

    # --- Seguridad web ---

    def test_stored_xss_is_escaped(self):
        self.admin_client.post(self.register_url, self.form_data("XSS-001", name="<script>alert(1)</script>"))
        response = self.admin_client.get(reverse("assets:list"))
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_post_without_csrf_token_is_rejected(self):
        browser = Client(enforce_csrf_checks=True)       # exige token, como un navegador real
        browser.force_login(self.admin_user)
        response = browser.post(self.register_url, self.form_data("CSRF-001"))
        self.assertContains(response, "No se pudo verificar el formulario", status_code=403)
        self.assertFalse(Asset.objects.filter(tag="CSRF-001").exists())

    # --- Rendimiento ---

    def test_asset_list_query_count_is_constant(self):
        self.make_asset("TAB-000")
        url = reverse("assets:list")
        self.operator_client.get(url)                    # calentamiento: consume mensajes pendientes

        with CaptureQueriesContext(connection) as before:
            self.operator_client.get(url)
        for i in range(1, 6):
            self.make_asset(f"TAB-{i:03}")
        with CaptureQueriesContext(connection) as after:
            response = self.operator_client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(before), len(after))         # 1 activo o 6 activos: mismas consultas

    def test_anomaly_report_is_available_to_operator(self):
        self.assertEqual(self.operator_client.get(reverse("assets:anomalies")).status_code, 200)

    # --- RF-11 ---

    def test_report_shows_counts_and_links_for_both_roles(self):
        orphan = Asset.objects.create(tag="SIN-ALTA", name="Bomba", asset_type=self.asset_type)
        retired = self.make_asset("BAJA")
        services.decommission_asset(user=self.admin_user, asset=retired, note="Retiro")
        self.make_asset("ACTIVO-SANO")
        for client in (self.admin_client, self.operator_client):
            response = client.get(reverse("assets:anomalies"))
            self.assertContains(response, "Sin alta registrada (1)")
            self.assertContains(response, "Datos incompletos (0)")
            self.assertContains(response, "Dados de baja (1)")
            self.assertNotContains(response, "ACTIVO-SANO")
            for asset in (orphan, retired):
                self.assertContains(response, reverse("assets:detail", args=[asset.pk]))

    def test_report_identifies_missing_fields_and_keeps_link_readable(self):
        blank_type = AssetType.objects.create(name=" ")
        asset = Asset.objects.create(tag="  ", name="", asset_type=blank_type)
        response = self.operator_client.get(reverse("assets:anomalies"))
        self.assertContains(response, "Datos incompletos (1)")
        self.assertContains(response, f"Activo #{asset.pk}")
        self.assertContains(response, "Sin etiqueta")
        self.assertContains(response, "Sin nombre")
        self.assertContains(response, "Tipo sin nombre")
        self.assertContains(response, reverse("assets:detail", args=[asset.pk]))

    def test_report_escapes_asset_and_catalog_data(self):
        marker = "<script>alert(1)</script>"
        asset_type = AssetType.objects.create(name=marker)
        Asset.objects.create(tag=marker, name="", asset_type=asset_type)
        response = self.operator_client.get(reverse("assets:anomalies"))
        self.assertNotContains(response, marker)
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_report_has_empty_states(self):
        response = self.operator_client.get(reverse("assets:anomalies"))
        self.assertContains(response, "Sin registros en esta categoría.", count=3)

    def test_report_query_count_is_constant(self):
        url = reverse("assets:anomalies")
        counts = []
        for batch in (range(1), range(1, 6)):
            for i in batch:
                Asset.objects.create(tag=f"SIN-{i}", name="", asset_type=self.asset_type)
                asset = self.make_asset(f"BAJA-{i}")
                services.decommission_asset(user=self.admin_user, asset=asset, note="Retiro")
            with CaptureQueriesContext(connection) as queries:
                response = self.operator_client.get(url)
            self.assertEqual(response.status_code, 200)
            counts.append(len(queries))
        self.assertEqual(counts[0], counts[1])

    # --- Caracterización de RF-04 (q y estado) ---
    # Fijan el comportamiento ACTUAL antes del refactor a search_assets/AssetFilterForm:
    # si el refactor cambia algo observable, estas pruebas lo delatan.

    def listed_tags(self, response):
        return sorted(a.tag for a in response.context["assets"])

    def test_asset_list_text_search_matches_tag_or_name(self):
        services.register_asset(user=self.admin_user, tag="VFD-010", name="Variador bomba",
                                asset_type=self.asset_type, zone=self.z1)
        services.register_asset(user=self.admin_user, tag="TAB-020", name="Tablero principal",
                                asset_type=self.asset_type, zone=self.z1)
        url = reverse("assets:list")
        cases = [("vfd", ["VFD-010"]),                   # por etiqueta, en minúsculas
                 ("TABLERO", ["TAB-020"]),               # por nombre, en mayúsculas
                 ("bomba", ["VFD-010"])]
        for q, expected in cases:
            with self.subTest(q=q):
                response = self.operator_client.get(url, {"q": q})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(self.listed_tags(response), expected)

    def test_asset_list_filters_by_status(self):
        self.make_asset("ACT-001")
        retired = self.make_asset("BAJ-001")
        services.decommission_asset(user=self.admin_user, asset=retired, note="Fin de vida útil")
        Asset.objects.create(tag="SIN-001", name="Sin alta", asset_type=self.asset_type)
        url = reverse("assets:list")
        cases = [({"estado": "activos"}, ["ACT-001"]),
                 ({"estado": "baja"}, ["BAJ-001"]),
                 ({}, ["ACT-001", "BAJ-001", "SIN-001"])]   # "Todos" incluye el activo sin alta
        for params, expected in cases:
            with self.subTest(params=params):
                response = self.operator_client.get(url, params)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(self.listed_tags(response), expected)

    def test_asset_list_unknown_status_lists_all(self):
        self.make_asset("ACT-001")
        retired = self.make_asset("BAJ-001")
        services.decommission_asset(user=self.admin_user, asset=retired, note="Fin de vida útil")
        response = self.operator_client.get(reverse("assets:list"), {"estado": "xyz"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.listed_tags(response), ["ACT-001", "BAJ-001"])

    def test_asset_list_long_query_is_truncated(self):
        response = self.operator_client.get(reverse("assets:list"), {"q": "a" * 150})
        self.assertEqual(response.status_code, 200)
        # Se verifica el HTML y no el contexto: el input debe reflejar exactamente 100 caracteres
        self.assertContains(response, f'value="{"a" * 100}"')
        self.assertNotContains(response, "a" * 101)

    # --- RF-04 Fase 2: solo responsabilidades HTTP (la semántica ya está en test_services) ---

    WARN_TIPO = "El filtro «Tipo de activo» no es válido y se ignoró."
    WARN_ZONA = "El filtro «Zona actual» no es válido y se ignoró."
    WARN_ESTADO = "El filtro «Estado» no es válido y se ignoró."

    def test_asset_list_filters_by_zone_via_get(self):
        # Smoke test de cableado: el parámetro GET llega hasta el servicio
        moved = self.make_asset("TAB-Z2")
        services.relocate_asset(user=self.admin_user, asset=moved, to_zone=self.z2)
        self.make_asset("TAB-Z1")
        response = self.operator_client.get(reverse("assets:list"), {"zona": self.z2.pk})
        self.assertEqual(self.listed_tags(response), ["TAB-Z2"])

    def test_asset_list_invalid_filter_values_are_ignored(self):
        self.make_asset("TAB-001")
        bad_values = ["abc", "-1", "1.5", "1 OR 1=1", "999999", "99999999999999999999"]
        cases = [("tipo", v, self.WARN_TIPO) for v in bad_values]
        cases += [("zona", v, self.WARN_ZONA) for v in bad_values]
        cases.append(("estado", "xyz", self.WARN_ESTADO))
        for field, value, warning in cases:
            with self.subTest(field=field, value=value):
                response = self.operator_client.get(reverse("assets:list"), {field: value})
                self.assertEqual(response.status_code, 200)              # nunca 500
                self.assertEqual(self.listed_tags(response), ["TAB-001"])  # el filtro se ignoró
                self.assertContains(response, warning)

    def test_asset_list_invalid_filter_does_not_drop_valid_ones(self):
        moved = self.make_asset("TAB-Z2")
        services.relocate_asset(user=self.admin_user, asset=moved, to_zone=self.z2)
        self.make_asset("TAB-Z1")
        response = self.operator_client.get(reverse("assets:list"),
                                            {"tipo": "abc", "zona": self.z2.pk})
        self.assertEqual(self.listed_tags(response), ["TAB-Z2"])         # la zona válida SÍ se aplicó
        self.assertContains(response, self.WARN_TIPO)
        self.assertNotContains(response, self.WARN_ZONA)

    def test_asset_list_warning_does_not_echo_submitted_value(self):
        marker = "ZZMARK<script>"
        response = self.operator_client.get(reverse("assets:list"),
                                            {"tipo": marker, "zona": marker, "estado": marker})
        self.assertContains(response, self.WARN_TIPO)
        self.assertNotContains(response, "ZZMARK")                       # ni crudo ni escapado

    def test_asset_list_preserves_selected_filters(self):
        url = reverse("assets:list")
        response = self.operator_client.get(url, {"tipo": self.asset_type.pk, "zona": self.z2.pk})
        form = response.context["form"]
        self.assertEqual(form["tipo"].value(), self.asset_type.pk)       # value() devuelve el pk
        self.assertEqual(form["zona"].value(), self.z2.pk)
        response = self.operator_client.get(url, {"zona": "abc"})
        self.assertIsNone(response.context["form"]["zona"].value())     # lo inválido no se re-renderiza

    def test_asset_list_zone_filter_query_count_is_constant(self):
        self.make_asset("TAB-000")
        url = reverse("assets:list")
        params = {"tipo": self.asset_type.pk, "zona": self.z1.pk}
        self.operator_client.get(url, params)                            # calentamiento
        with CaptureQueriesContext(connection) as before:
            self.operator_client.get(url, params)
        for i in range(1, 6):
            self.make_asset(f"TAB-{i:03}")
        with CaptureQueriesContext(connection) as after:
            response = self.operator_client.get(url, params)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(before), len(after))                        # 1 o 6 activos: mismas consultas

    def test_zone_name_is_escaped_in_filter_select(self):
        Zone.objects.create(code="Z-XSS", name="<script>alert(1)</script>")
        response = self.operator_client.get(reverse("assets:list"))
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_operator_can_filter_asset_list(self):
        response = self.operator_client.get(reverse("assets:list"), {
            "q": "tab", "tipo": self.asset_type.pk, "zona": self.z1.pk, "estado": "activos",
        })
        self.assertEqual(response.status_code, 200)
