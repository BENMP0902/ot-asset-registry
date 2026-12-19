"""
Vistas de OT-Asset-Registry: traducen HTTP <-> servicios. Vistas DELGADAS (thin views).

Autorización en dos capas (defensa en profundidad):
1. Decorador @permission_required: responde 403 rápido, antes de procesar nada.
2. El servicio vuelve a verificar: es la frontera de confianza real. Si mañana
   alguien escribe otra vista y olvida el decorador, el servicio sigue protegiendo.

Orden de decoradores: @login_required va ARRIBA. Así un anónimo se redirige al login,
y un usuario autenticado sin permiso recibe 403.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from . import services
from .forms import AssetFilterForm, AssetRegisterForm, DecommissionForm, RelocateForm
from .models import Asset


def _get_asset_or_404(*, user, pk):
    try:
        return services.get_asset(user=user, pk=pk)
    except Asset.DoesNotExist as exc:
        raise Http404("Activo no encontrado.") from exc


@login_required
@permission_required("assets.view_asset", raise_exception=True)
@require_http_methods(["GET"])
def asset_list(request):
    """RF-04: listado filtrable por texto, tipo, zona actual y estado, con avisos de filtros inválidos."""
    form = AssetFilterForm(request.GET or None)      # sin parámetros: formulario sin ligar, sin errores
    form.is_valid()                                   # tras validar, cleaned_data solo tiene campos VÁLIDOS
    cleaned = form.cleaned_data if form.is_bound else {}
    q = cleaned.get("q", "")
    estado = cleaned.get("estado", "")
    tipo = cleaned.get("tipo")                        # instancia de AssetType o None
    zona = cleaned.get("zona")                        # instancia de Zone o None
    assets = services.search_assets(user=request.user, q=q, status=estado,
                                    asset_type=tipo, zone=zona)
    # Formulario de PRESENTACIÓN: sin ligar e inicializado solo con valores válidos.
    # Así nunca se re-renderiza un valor inválido ni un error (que podría contener la entrada).
    display_form = AssetFilterForm(initial={"q": q, "tipo": tipo, "zona": zona, "estado": estado})
    return render(request, "assets/asset_list.html", {
        "assets": assets,
        "form": display_form,
        "filter_warnings": form.warnings(),           # textos fijos; en el contexto y no en messages:
    })                                                # un GET no debe escribir en la sesión


@login_required
@permission_required("assets.view_asset", raise_exception=True)
@require_http_methods(["GET"])
def asset_detail(request, pk):
    """Ficha del activo con su historial completo (ledger)."""
    asset = _get_asset_or_404(user=request.user, pk=pk)
    movements = asset.movements.select_related("from_zone", "to_zone", "performed_by")
    return render(request, "assets/asset_detail.html", {"asset": asset, "movements": movements})


@login_required
@permission_required("assets.register_checkin", raise_exception=True)
@require_http_methods(["GET", "POST"])
def asset_register(request):
    """UC-04: alta atómica (Asset + CHECK_IN) vía servicio."""
    if request.method == "POST":
        form = AssetRegisterForm(request.POST)
        if form.is_valid():                              # 1) valida la ENTRADA
            try:
                asset = services.register_asset(user=request.user, **form.cleaned_data)  # 2) reglas de negocio
            except ValidationError as exc:
                form.add_error(None, exc)                # errores del servicio -> formulario
            else:
                messages.success(request, f"Activo {asset.tag} dado de alta.")
                return redirect("assets:detail", pk=asset.pk)   # patrón Post/Redirect/Get
    else:
        form = AssetRegisterForm()
    return render(request, "assets/asset_form.html", {"form": form, "title": "Alta de activo"})


@login_required
@permission_required(("assets.view_asset", "assets.relocate_asset"), raise_exception=True)
@require_http_methods(["GET", "POST"])
def asset_relocate(request, pk):
    """UC-07: reubicación. El formulario solo pide destino y nota."""
    asset = _get_asset_or_404(user=request.user, pk=pk)
    if request.method == "POST":
        form = RelocateForm(request.POST)
        if form.is_valid():
            try:
                services.relocate_asset(user=request.user, asset=asset, **form.cleaned_data)
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                messages.success(request, f"Activo {asset.tag} reubicado.")
                return redirect("assets:detail", pk=asset.pk)
    else:
        form = RelocateForm()
    return render(request, "assets/movement_form.html",
                  {"form": form, "asset": asset, "title": "Reubicar activo", "danger": False})


@login_required
@permission_required(("assets.view_asset", "assets.decommission_asset"), raise_exception=True)
@require_http_methods(["GET", "POST"])
def asset_decommission(request, pk):
    """UC-08: baja con motivo obligatorio. Exclusiva del Administrador."""
    asset = _get_asset_or_404(user=request.user, pk=pk)
    if request.method == "POST":
        form = DecommissionForm(request.POST)
        if form.is_valid():
            try:
                services.decommission_asset(user=request.user, asset=asset, **form.cleaned_data)
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                messages.warning(request, f"Activo {asset.tag} dado de baja.")
                return redirect("assets:detail", pk=asset.pk)
    else:
        form = DecommissionForm()
    return render(request, "assets/movement_form.html",
                  {"form": form, "asset": asset, "title": "Dar de baja", "danger": True})


@login_required
@permission_required("assets.view_asset", raise_exception=True)
@require_http_methods(["GET"])
def anomalies(request):
    """RF-11: altas ausentes, datos incompletos y bajas."""
    report = services.anomaly_report(user=request.user)
    category = request.GET.get("categoria", "")
    if category not in report:
        category = ""
    query = request.GET.get("q", "").strip()[:100]
    return render(request, "assets/anomaly_report.html", {
        **_report_context(report, category, query),
        "category": category,
        "query": query,
    })


def _report_context(report, category, query):
    """Una fila por activo. Los contadores siempre describen el reporte completo."""
    by_pk = {}
    for key, assets in report.items():
        for asset in assets:
            row = by_pk.setdefault(asset.pk, {"asset": asset, "categories": []})
            row["categories"].append(key)

    rows = []
    needle = query.casefold()
    for row in by_pk.values():
        if category and category not in row["categories"]:
            continue
        asset = row["asset"]
        fields = (asset.tag, asset.name, asset.asset_type.name, asset.zone_code, asset.zone_name)
        if needle and not any(needle in value.casefold() for value in fields if value):
            continue
        rows.append(row)
    rows.sort(key=lambda row: row["asset"].tag)
    return {"report": report, "rows": rows, "total": len(by_pk)}
