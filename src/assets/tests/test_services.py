"""Pruebas UNITARIAS de la capa de servicios: autorización, atomicidad y reglas de negocio."""

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from assets import services
from assets.models import Asset, AssetMovement, AssetStatus, AssetType, MovementType, Zone

from .helpers import make_catalog, make_user


class ServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin_user = make_user("jefe", "Administrador")
        cls.operator = make_user("tecnico", "Operador")
        cls.asset_type, cls.z1, cls.z2 = make_catalog()

    def register(self, tag="UPS-001", user=None, zone=None):
        return services.register_asset(
            user=user or self.admin_user, tag=tag, name="UPS 3 kVA",
            asset_type=self.asset_type, zone=zone or self.z1,
        )

    # --- Alta ---

    def test_register_requires_permission(self):
        for label, user in [("anónimo", AnonymousUser()), ("operador", self.operator)]:
            with self.subTest(label), self.assertRaises(PermissionDenied):
                self.register(user=user)
        self.assertFalse(Asset.objects.exists())

    def test_register_creates_asset_and_signed_checkin(self):
        asset = self.register(tag="  UPS-001  ")
        movements = list(asset.movements.all())
        self.assertEqual(asset.tag, "UPS-001")                      # etiqueta normalizada
        self.assertEqual(len(movements), 1)
        self.assertEqual(movements[0].movement_type, MovementType.CHECK_IN)
        self.assertEqual(movements[0].performed_by, self.admin_user)
        self.assertEqual(asset.current_zone(), self.z1)

    def test_duplicate_tag_is_rejected_on_tag_field(self):
        self.register()
        with self.assertRaises(ValidationError) as ctx:
            self.register()
        self.assertIn("tag", ctx.exception.message_dict)             # el error apunta al campo correcto

    def test_register_is_atomic(self):
        # Zona no guardada: el CHECK_IN falla DESPUÉS de guardar el activo.
        # Si el servicio no fuera atómico, quedaría un activo huérfano.
        with self.assertRaises(ValueError):
            self.register(tag="ATOM-001", zone=Zone(code="NO-GUARDADA", name="x"))
        self.assertFalse(Asset.objects.filter(tag="ATOM-001").exists())

    # --- Reubicación ---

    def test_relocation_origin_is_derived_by_server(self):
        asset = self.register()
        movement = services.relocate_asset(user=self.operator, asset=asset, to_zone=self.z2)
        self.assertEqual(movement.from_zone, self.z1)
        self.assertEqual(asset.current_zone(), self.z2)

    def test_relocation_to_current_zone_is_rejected(self):
        asset = self.register()
        with self.assertRaises(ValidationError) as ctx:
            services.relocate_asset(user=self.operator, asset=asset, to_zone=self.z1)
        self.assertIn("to_zone", ctx.exception.message_dict)

    def test_asset_without_checkin_cannot_move(self):
        orphan = Asset.objects.create(tag="SIN-ALTA", name="x", asset_type=self.asset_type)
        with self.assertRaises(ValidationError):
            services.relocate_asset(user=self.operator, asset=orphan, to_zone=self.z2)

    # --- Baja ---

    def test_operator_cannot_decommission(self):
        asset = self.register()
        with self.assertRaises(PermissionDenied):
            services.decommission_asset(user=self.operator, asset=asset, note="x")

    def test_decommission_requires_reason(self):
        asset = self.register()
        with self.assertRaises(ValidationError) as ctx:
            services.decommission_asset(user=self.admin_user, asset=asset, note="   ")
        self.assertIn("note", ctx.exception.message_dict)

    def test_decommissioned_asset_cannot_move(self):
        asset = self.register()
        services.decommission_asset(user=self.admin_user, asset=asset, note="Daño por sobretensión")
        self.assertEqual(asset.current_status(), AssetStatus.DECOMMISSIONED)
        with self.assertRaises(ValidationError):
            services.relocate_asset(user=self.admin_user, asset=asset, to_zone=self.z1)

    # --- Consultas ---

    def assert_read_denied(self, read, **kwargs):
        cases = [
            ("sin usuario", None),
            ("anónimo", AnonymousUser()),
            ("sin grupo", make_user("sin_grupo")),
            ("inactivo", make_user("inactivo", "Administrador", is_active=False)),
        ]
        for label, user in cases:
            with self.subTest(label), self.assertRaises(PermissionDenied):
                read(user=user, **kwargs)

    def test_assets_with_state_requires_view_permission(self):
        self.assert_read_denied(services.assets_with_state)

    def test_anomaly_report_requires_view_permission(self):
        self.assert_read_denied(services.anomaly_report)

    def test_get_asset_requires_view_permission(self):
        self.assert_read_denied(services.get_asset, pk=self.register().pk)

    def test_get_asset_checks_permission_before_lookup(self):
        user = make_user("sin_grupo")
        self.assertFalse(user.has_perm("assets.view_asset"))  # deja los permisos en caché
        with self.assertNumQueries(0), self.assertRaises(PermissionDenied):
            services.get_asset(user=user, pk=999)
        with self.assertRaises(Asset.DoesNotExist):
            services.get_asset(user=self.operator, pk=999)

    def test_get_asset_returns_annotated_asset_in_one_query(self):
        asset = self.register()
        services.relocate_asset(user=self.operator, asset=asset, to_zone=self.z2)
        for user in (self.admin_user, self.operator):
            with self.subTest(user=user.username):
                self.assertTrue(user.has_perm("assets.view_asset"))
                with self.assertNumQueries(1):
                    result = services.get_asset(user=user, pk=asset.pk)
                    self.assertEqual(result, asset)
                    self.assertEqual(result.asset_type.name, self.asset_type.name)
                    self.assertEqual(result.zone_code, self.z2.code)
                    self.assertEqual(result.zone_name, self.z2.name)
                    self.assertEqual(result.last_movement_type, MovementType.RELOCATION)

    def test_assets_with_state_runs_a_single_query(self):
        for i in range(5):
            self.register(tag=f"UPS-{i:03}")
        with self.assertNumQueries(1):                               # falla si aparece el N+1
            rows = [(a.tag, a.asset_type.name, a.zone_code, a.last_movement_type)
                    for a in services.assets_with_state(user=self.admin_user)]
        self.assertEqual(len(rows), 5)
        self.assertTrue(all(r[2] == "Z-A1" for r in rows))

    def test_anomaly_report(self):
        active = self.register(tag="ACTIVO")
        retired = self.register(tag="BAJA")
        services.decommission_asset(user=self.admin_user, asset=retired, note="Fin de vida útil")
        Asset.objects.create(tag="SIN-ALTA", name="x", asset_type=self.asset_type)

        report = services.anomaly_report(user=self.admin_user)
        self.assertEqual([a.tag for a in report["sin_alta"]], ["SIN-ALTA"])
        self.assertEqual([a.tag for a in report["dados_de_baja"]], ["BAJA"])
        self.assertNotIn(active.tag, [a.tag for a in report["sin_alta"]])

    # --- RF-11: datos históricos que pueden llegar fuera del formulario de alta ---

    def test_report_detects_missing_identity_even_with_a_zone(self):
        unnamed_type = AssetType.objects.create(name="  ")
        cases = [
            ("", "Bomba", self.asset_type),
            ("  ", "Sensor", self.asset_type),
            ("UPS-01", "", self.asset_type),
            ("UPS-02", " \t\n", self.asset_type),
            ("UPS-03", "Conmutador", unnamed_type),
            ("UPS-04", "\u00a0", self.asset_type),  # espacio indivisible al pegar datos
        ]
        incomplete = []
        for tag, name, asset_type in cases:
            asset = Asset.objects.create(tag=tag, name=name, asset_type=asset_type)
            AssetMovement.objects.create(asset=asset, movement_type=MovementType.CHECK_IN,
                                         to_zone=self.z1, performed_by=self.admin_user)
            incomplete.append(asset)
        report = services.anomaly_report(user=self.operator)
        self.assertCountEqual(report["incompletos"], incomplete)
        self.assertFalse(report["sin_alta"])
        self.assertFalse(report["dados_de_baja"])

    def test_report_excludes_complete_relocated_asset_without_description(self):
        asset = self.register()
        services.relocate_asset(user=self.operator, asset=asset, to_zone=self.z2)
        report = services.anomaly_report(user=self.admin_user)
        self.assertEqual(set(report), {"sin_alta", "incompletos", "dados_de_baja"})
        for rows in report.values():
            self.assertFalse(rows)

    def test_report_checks_for_actual_checkin_even_with_multiple_movements(self):
        asset = Asset.objects.create(tag="HIST", name="PLC", asset_type=self.asset_type)
        for origin, destination in [(self.z1, self.z2), (self.z2, self.z1)]:
            AssetMovement.objects.create(asset=asset, movement_type=MovementType.RELOCATION,
                                         from_zone=origin, to_zone=destination, performed_by=self.operator)
        report = services.anomaly_report(user=self.operator)
        self.assertEqual(list(report["sin_alta"]), [asset])

    def test_report_categories_are_independent_and_do_not_duplicate_assets(self):
        orphan = Asset.objects.create(tag="", name="", asset_type=self.asset_type)
        retired = self.register()
        services.decommission_asset(user=self.admin_user, asset=retired, note="Retiro")
        retired.name = " "
        retired.save(update_fields=["name"])
        report = services.anomaly_report(user=self.admin_user)
        self.assertEqual(list(report["sin_alta"]), [orphan])
        self.assertCountEqual(report["incompletos"], [orphan, retired])
        self.assertEqual(list(report["dados_de_baja"]), [retired])

    # --- search_assets (RF-04) ---

    def test_search_assets_requires_view_permission(self):
        nobody = make_user("sin_grupo")
        for label, user in [("anónimo", AnonymousUser()), ("sin grupo", nobody)]:
            with self.subTest(label), self.assertRaises(PermissionDenied):
                services.search_assets(user=user)
        for label, user in [("operador", self.operator), ("admin", self.admin_user)]:
            with self.subTest(label):
                self.assertEqual(list(services.search_assets(user=user)), [])

    def test_search_assets_by_text(self):
        self.register(tag="VFD-010")
        services.register_asset(user=self.admin_user, tag="TAB-020", name="Tablero principal",
                                asset_type=self.asset_type, zone=self.z1)
        cases = [("vfd", ["VFD-010"]), ("tablero", ["TAB-020"]), ("", ["TAB-020", "VFD-010"])]
        for q, expected in cases:
            with self.subTest(q=q):
                tags = [a.tag for a in services.search_assets(user=self.operator, q=q)]
                self.assertEqual(sorted(tags), expected)

    def test_search_assets_by_status(self):
        self.register(tag="ACTIVO")
        retired = self.register(tag="BAJA")
        services.decommission_asset(user=self.admin_user, asset=retired, note="Fin de vida útil")
        Asset.objects.create(tag="SIN-ALTA", name="x", asset_type=self.asset_type)
        cases = [(services.STATUS_ACTIVE, ["ACTIVO"]),
                 (services.STATUS_DECOMMISSIONED, ["BAJA"]),
                 ("xyz", ["ACTIVO", "BAJA", "SIN-ALTA"])]          # desconocido: no filtra
        for status, expected in cases:
            with self.subTest(status=status):
                tags = [a.tag for a in services.search_assets(user=self.operator, status=status)]
                self.assertEqual(sorted(tags), expected)

    def test_search_assets_runs_a_single_query(self):
        for i in range(5):
            self.register(tag=f"UPS-{i:03}")
        qs = services.search_assets(user=self.operator, q="ups", status=services.STATUS_ACTIVE)
        # El permiso se resuelve al llamar (caché de has_perm); aquí solo se mide el listado
        with self.assertNumQueries(1):
            rows = [(a.tag, a.asset_type.name, a.zone_code, a.last_movement_type) for a in qs]
        self.assertEqual(len(rows), 5)

        # --- search_assets: tipo y zona actual (RF-04, Fase 2) ---

    def tags(self, **filters):
        """Etiquetas ordenadas que devuelve search_assets con los filtros dados (como Operador)."""
        return sorted(a.tag for a in services.search_assets(user=self.operator, **filters))

    def test_search_by_asset_type(self):
        plc = AssetType.objects.create(name="PLC")                      # segundo tipo, creado aquí: make_catalog no se toca
        self.register(tag="VFD-001")                                     # tipo del catálogo base
        services.register_asset(user=self.admin_user, tag="PLC-001", name="PLC línea 1",
                                asset_type=plc, zone=self.z1)
        self.assertEqual(self.tags(asset_type=plc), ["PLC-001"])
        self.assertEqual(self.tags(asset_type=self.asset_type), ["VFD-001"])

    def test_search_by_zone_uses_current_zone_not_history(self):
        # LA prueba clave de RF-04: detecta el error de filtrar por movements__to_zone
        a = self.register(tag="A")                                       # A: Z1 -> Z2
        services.relocate_asset(user=self.admin_user, asset=a, to_zone=self.z2)
        b = self.register(tag="B")                                       # B: Z1 -> Z2 -> Z1
        services.relocate_asset(user=self.admin_user, asset=b, to_zone=self.z2)
        services.relocate_asset(user=self.admin_user, asset=b, to_zone=self.z1)
        # Con el JOIN incorrecto, z1 devolvería A y B (y B repetido): ambos pasaron por Z1
        self.assertEqual(self.tags(zone=self.z1), ["B"])
        self.assertEqual(self.tags(zone=self.z2), ["A"])

    def test_search_by_zone_excludes_decommissioned_assets(self):
        retired = self.register(tag="BAJA")                              # alta en Z1 y luego baja
        services.decommission_asset(user=self.admin_user, asset=retired, note="Fin de vida útil")
        self.register(tag="ACTIVO")
        self.assertEqual(self.tags(zone=self.z1), ["ACTIVO"])           # CA-04.5: la baja no tiene zona actual

    def test_search_by_zone_excludes_assets_without_checkin(self):
        Asset.objects.create(tag="SIN-ALTA", name="x", asset_type=self.asset_type)   # sin movimientos
        self.assertEqual(self.tags(zone=self.z1), [])
        self.assertEqual(self.tags(zone=self.z2), [])

    def test_search_filters_are_combined_with_and(self):
        plc = AssetType.objects.create(name="PLC")
        self.register(tag="UPS-001")                                     # tipo base, Z1: falla el tipo
        services.register_asset(user=self.admin_user, tag="UPS-002", name="UPS 3 kVA",
                                asset_type=plc, zone=self.z1)            # cumple todo
        services.register_asset(user=self.admin_user, tag="UPS-003", name="UPS 3 kVA",
                                asset_type=plc, zone=self.z2)            # falla la zona
        services.register_asset(user=self.admin_user, tag="PLC-004", name="PLC",
                                asset_type=plc, zone=self.z1)            # falla el texto
        self.assertEqual(
            self.tags(q="ups", asset_type=plc, zone=self.z1, status=services.STATUS_ACTIVE),
            ["UPS-002"],
        )
        # Combinación válida sin coincidencias: lista vacía (CA-04.6), no un error
        self.assertEqual(self.tags(zone=self.z1, status=services.STATUS_DECOMMISSIONED), [])

    def test_search_assets_with_all_filters_runs_a_single_query(self):
        for i in range(5):
            self.register(tag=f"UPS-{i:03}")
        # La llamada resuelve el permiso (consulta aparte, fuera de la medición)
        qs = services.search_assets(user=self.operator, q="ups", status=services.STATUS_ACTIVE,
                                    asset_type=self.asset_type, zone=self.z1)
        with self.assertNumQueries(1):                                   # la subconsulta va DENTRO del mismo SELECT
            rows = [(a.tag, a.asset_type.name, a.zone_code, a.last_movement_type) for a in qs]
        self.assertEqual(len(rows), 5)    
