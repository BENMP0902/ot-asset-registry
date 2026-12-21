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
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from . import services
from .forms import AssetFilterForm, AssetRegisterForm, DecommissionForm, RelocateForm, ReportFilterForm
from .models import Asset
from .navigation import paginate, return_links


def _redirect_to_detail(request, asset):
    return redirect(reverse("assets:detail", args=[asset.pk]) + return_links(request)["nav_suffix"])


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
    form = AssetFilterForm(request.GET)
    form.is_valid()
    filters = form.cleaned_data
    assets = services.search_assets(
        user=request.user, q=filters.get("q", ""), status=filters.get("estado", ""),
        asset_type=filters.get("tipo"), zone=filters.get("zona"), last_zone=filters.get("ultima_zona"),
    )
    nav = paginate(request, assets, filters)
    return render(request, "assets/asset_list.html", {
        **nav, "assets": nav["page"].object_list,
        "form": AssetFilterForm(initial=filters), "filter_warnings": form.warnings(),
    })


@login_required
@permission_required("assets.view_asset", raise_exception=True)
@require_http_methods(["GET"])
def asset_detail(request, pk):
    """Ficha del activo con su historial completo (ledger)."""
    asset = _get_asset_or_404(user=request.user, pk=pk)
    movements = asset.movements.select_related("from_zone", "to_zone", "performed_by")
    return render(request, "assets/asset_detail.html", {**return_links(request), "asset": asset, "movements": movements})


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
                return _redirect_to_detail(request, asset)   # patrón Post/Redirect/Get
    else:
        form = AssetRegisterForm()
    return render(request, "assets/asset_form.html", {**return_links(request), "form": form, "title": "Alta de activo"})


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
                return _redirect_to_detail(request, asset)
    else:
        form = RelocateForm()
    return render(request, "assets/movement_form.html",
                  {**return_links(request), "form": form, "asset": asset, "title": "Reubicar activo", "danger": False})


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
                return _redirect_to_detail(request, asset)
    else:
        form = DecommissionForm()
    return render(request, "assets/movement_form.html",
                  {**return_links(request), "form": form, "asset": asset, "title": "Dar de baja", "danger": True})


@login_required
@permission_required("assets.view_asset", raise_exception=True)
@require_http_methods(["GET"])
def anomalies(request):
    """RF-11: altas ausentes, datos incompletos y bajas."""
    report = services.anomaly_report(user=request.user)
    category = request.GET.get("categoria", "")
    if category not in report:
        category = ""
    form = ReportFilterForm(request.GET)
    form.is_valid()
    filters = form.cleaned_data
    query = filters.get("q", "")
    last_zone = filters.get("ultima_zona")
    rows = report.search(category=category, q=query, last_zone=last_zone)
    counts = report.counts()
    count = None if query or last_zone else counts[category or "total"]
    nav = paginate(request, rows, {**filters, "categoria": category}, report=True, count=count)
    return render(request, "assets/anomaly_report.html", {
        **nav, "rows": nav["page"].object_list, "counts": counts, "category": category,
        "query": query, "form": ReportFilterForm(initial=filters), "filter_warnings": form.warnings(),
    })
