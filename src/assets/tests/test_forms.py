"""Pruebas UNITARIAS de formularios: validación y limpieza de la entrada, sin HTTP ni servicios."""

from django.test import SimpleTestCase, TestCase

from assets.forms import AssetFilterForm

from .helpers import make_catalog

class AssetFilterFormTests(SimpleTestCase):
    def test_filter_form_truncates_q_to_100(self):
        form = AssetFilterForm({"q": "  " + "a" * 150 + "  "})
        # q nunca invalida el formulario: se normaliza en vez de rechazarse
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["q"], "a" * 100)

    def test_filter_form_unknown_status_is_excluded_from_cleaned_data(self):
        form = AssetFilterForm({"q": "vfd", "estado": "xyz"})
        self.assertFalse(form.is_valid())
        self.assertNotIn("estado", form.cleaned_data)
        self.assertEqual(form.cleaned_data["q"], "vfd")          # el campo válido se conserva

    
class AssetFilterFormWarningTests(TestCase):
    """Avisos de filtros inválidos (CA-04.8). TestCase: validar tipo/zona consulta la BD."""

    @classmethod
    def setUpTestData(cls):
        cls.asset_type, cls.z1, cls.z2 = make_catalog()

    def test_invalid_filters_produce_exact_fixed_warnings(self):
        form = AssetFilterForm({"tipo": "abc", "zona": "abc", "estado": "xyz"})
        self.assertFalse(form.is_valid())
        # Los textos van LITERALES (no importados): si alguien cambia el aviso, esta prueba lo delata
        self.assertEqual(form.warnings(), [
            "El filtro «Tipo de activo» no es válido y se ignoró.",
            "El filtro «Zona actual» no es válido y se ignoró.",
            "El filtro «Estado» no es válido y se ignoró.",
        ])

    def test_nonexistent_id_gives_same_warning_as_any_invalid_value(self):
        # Mismo aviso para "no existe" y "basura": no se confirma qué ids existen
        for field in ("tipo", "zona"):
            with self.subTest(field=field):
                missing = AssetFilterForm({field: "999999"}).warnings()
                garbage = AssetFilterForm({field: "abc"}).warnings()
                self.assertEqual(missing, garbage)
                self.assertEqual(len(missing), 1)

    def test_out_of_64bit_range_ids_are_invalid_without_exception(self):
        huge = "99999999999999999999"                    # > 2**63 - 1
        for field in ("tipo", "zona"):
            with self.subTest(field=field):
                form = AssetFilterForm({field: huge})
                # Si Django lanzara OverflowError, esta prueba daría ERROR (no FAIL): activa la contingencia
                self.assertFalse(form.is_valid())
                self.assertEqual(len(form.warnings()), 1)

    def test_empty_filter_values_produce_no_warnings(self):
        form = AssetFilterForm({"q": "", "tipo": "", "zona": "", "estado": ""})
        self.assertTrue(form.is_valid())                 # vacío = "sin filtro", no es un error
        self.assertEqual(form.warnings(), [])