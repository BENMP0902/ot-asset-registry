"""Pruebas UNITARIAS de formularios: validación y limpieza de la entrada, sin HTTP ni servicios."""

from django.test import SimpleTestCase

from assets.forms import AssetFilterForm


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
