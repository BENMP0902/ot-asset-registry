"""
Formularios de OT-Asset-Registry.

Son formularios simples (forms.Form), NO ModelForm: no guardan nada. Solo validan
la ENTRADA (tipos, obligatorios, longitudes) y entregan cleaned_data a los servicios,
que son los dueños de la lógica de negocio.

Los nombres de campo coinciden con los parámetros de los servicios y con las llaves
de sus ValidationError. Así, form.add_error(None, exc) coloca cada error del servicio
junto al campo correcto.
"""

from django import forms

from .models import AssetType, Zone
from .services import STATUS_ACTIVE, STATUS_DECOMMISSIONED

# Textos FIJOS de aviso (RF-04, CA-04.8). Nunca se arman con la entrada ni con form.errors:
# el mensaje por defecto de ChoiceField incluye el valor enviado (%(value)s), y repetirlo
# en la página abre la puerta a XSS reflejado (CWE-79). El orden del dict = orden de los avisos.
FILTER_WARNINGS = {
    "tipo": "El filtro «Tipo de activo» no es válido y se ignoró.",
    "zona": "El filtro «Zona actual» no es válido y se ignoró.",
    "estado": "El filtro «Estado» no es válido y se ignoró.",
}


class AssetRegisterForm(forms.Form):
    """UC-04: alta de activo con su zona inicial."""

    tag = forms.CharField(label="Etiqueta", max_length=50)
    name = forms.CharField(label="Nombre", max_length=150)
    asset_type = forms.ModelChoiceField(        # solo acepta IDs que existen en la BD
        label="Tipo de activo", queryset=AssetType.objects.all(),
    )
    zone = forms.ModelChoiceField(label="Zona inicial", queryset=Zone.objects.all())
    description = forms.CharField(
        label="Descripción", required=False, max_length=2000,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    note = forms.CharField(label="Nota del alta", required=False, max_length=500)


class RelocateForm(forms.Form):
    """UC-07: el usuario elige SOLO el destino. El origen lo deriva el servidor."""

    to_zone = forms.ModelChoiceField(label="Zona destino", queryset=Zone.objects.all())
    note = forms.CharField(
        label="Nota", required=False, max_length=500,
        widget=forms.Textarea(attrs={"rows": 2}),
    )


class DecommissionForm(forms.Form):
    """UC-08: la baja exige motivo."""

    note = forms.CharField(                     # strip=True (por defecto): "   " cuenta como vacío
        label="Motivo de la baja", max_length=500,
        widget=forms.Textarea(attrs={"rows": 3}),
    )


class AssetFilterForm(forms.Form):
    """
    RF-04: filtros del listado (GET). Los nombres de campo son los parámetros de la query
    string en español (q, estado) para no romper enlaces guardados; la vista los traduce
    a los kwargs en inglés del servicio.
    """

    QUERY_MAX_LENGTH = 100

    # Sin max_length en el campo: un texto largo no debe invalidar el formulario,
    # se recorta en clean_q (mismo comportamiento que antes del refactor).
    q = forms.CharField(
        label="Buscar", required=False,
        widget=forms.SearchInput(attrs={"maxlength": QUERY_MAX_LENGTH,
                                        "placeholder": "Etiqueta o nombre"}),
    )

        # ModelChoiceField = lista blanca contra la BD: solo acepta ids que existen en el queryset.
    # "abc", "-1", "1.5", "1 OR 1=1" o un id inexistente -> error de campo, nunca llegan al servicio.
    tipo = forms.ModelChoiceField(
        label="Tipo de activo", required=False,
        queryset=AssetType.objects.all(),            # catálogo completo (CA-04.7), orden de Meta.ordering
        empty_label="Todos los tipos",               # la opción vacía = sin filtro
    )
    zona = forms.ModelChoiceField(
        label="Zona actual", required=False,
        queryset=Zone.objects.all(),
        empty_label="Todas las zonas",
    )

    estado = forms.ChoiceField(
        label="Estado", required=False,
        choices=[("", "Todos"), (STATUS_ACTIVE, "Activos"), (STATUS_DECOMMISSIONED, "Dados de baja")],
    )

    def clean_q(self):
        # Acotar la longitud limita el costo del LIKE; recortar (y no rechazar) evita
        # castigar al usuario por pegar un texto largo.
        return self.cleaned_data["q"].strip()[: self.QUERY_MAX_LENGTH]

    def warnings(self):
        """Avisos fijos, uno por cada filtro inválido. Lista vacía si el formulario no está ligado."""
        if not self.is_bound:                        # sin parámetros GET no hay nada que avisar
            return []
        # self.errors ejecuta la validación si aún no se hizo; solo leemos QUÉ campos fallaron,
        # nunca el contenido del error (que podría contener la entrada)
        return [text for field, text in FILTER_WARNINGS.items() if field in self.errors]   