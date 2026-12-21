"""Orden, paginación y regreso a consultas GET del inventario y del reporte."""

from django.core.paginator import Paginator
from django.db.models import Case, F, When
from django.http import QueryDict
from django.urls import reverse

from .models import MovementType

PAGE_SIZE = 25
IDENTITY = {"etiqueta": ("Etiqueta", "tag"), "nombre": ("Nombre", "name"),
            "tipo": ("Tipo", "asset_type__name")}
ZONE = ("Zona actual", "zone_code")
INVENTORY = {**IDENTITY, "zona": ZONE, "estado": ("Estado", "status_rank")}
REPORT = {**IDENTITY, "categoria": ("Categoría", "category_rank"), "zona": ZONE}


def _sort_key(raw, columns):
    return raw if raw.removeprefix("-") in columns else "etiqueta"


def _ordered(qs, order, columns):
    key = order.removeprefix("-")
    if key == "estado":
        qs = qs.alias(status_rank=Case(
            When(last_movement_type__isnull=True, then=2),
            When(last_movement_type=MovementType.DECOMMISSION, then=1), default=0,
        ))
    elif key == "categoria":
        # En caso de coincidencia manda la primera insignia visible.
        qs = qs.alias(category_rank=Case(
            When(missing_checkin=True, then=0), When(incomplete=True, then=1), default=2,
        ))
    field = F(columns[key][1])
    first = field.desc(nulls_last=True) if order.startswith("-") else field.asc(nulls_last=True)
    return qs.order_by(first, "pk")


def _positive(value):
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return 1


def _suffix(params):
    return "?" + params.urlencode() if params else ""


def paginate(request, qs, filters, *, report=False, count=None):
    """Genera enlaces desde los filtros validados. Nunca copia request.GET completo."""
    columns = REPORT if report else INVENTORY
    order = _sort_key(request.GET.get("orden", ""), columns)
    paginator = Paginator(_ordered(qs, order, columns), PAGE_SIZE)
    if count is not None:
        # El resumen del reporte ya calculó el total para la categoría sin búsqueda.
        paginator.count = count
    page = paginator.get_page(_positive(request.GET.get("pagina")))
    params = QueryDict(mutable=True)
    for key, value in filters.items():
        if value:
            params[key] = str(getattr(value, "pk", value))
    if order != "etiqueta":
        params["orden"] = order
    origin = params.copy()
    if page.number > 1:
        origin["pagina"] = str(page.number)
    if report:
        origin["origen"] = "anomalias"
    headers = []
    for key, (label, _) in columns.items():
        direction = "ascending" if order == key else "descending" if order == "-" + key else ""
        headers.append({"label": label, "key": key, "direction": direction,
                        "next": "-" + key if order == key else key})
    return {
        "page": page, "page_numbers": paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1),
        "headers": headers, "order": order, "params": params, "nav_suffix": _suffix(origin),
    }


def return_links(request):
    """El origen solo elige entre dos rutas locales. No se reciben URL de redirección."""
    data = request.GET
    report = data.get("origen") == "anomalias"
    params = QueryDict(mutable=True)
    if data.get("q"):
        params["q"] = data["q"][:100]
    for field in (("ultima_zona",) if report else ("tipo", "zona", "ultima_zona")):
        value = data.get(field, "")
        if value.isascii() and value.isdigit() and len(value) <= 19:
            params[field] = value
    if report and data.get("categoria") in ("sin_alta", "incompletos", "dados_de_baja"):
        params["categoria"] = data["categoria"]
    if not report and data.get("estado") in ("activos", "baja"):
        params["estado"] = data["estado"]
    order = _sort_key(data.get("orden", ""), REPORT if report else INVENTORY)
    if order != "etiqueta":
        params["orden"] = order
    number = _positive(data.get("pagina"))
    if number > 1:
        params["pagina"] = str(number)
    back = reverse("assets:anomalies" if report else "assets:list") + _suffix(params)
    if report:
        params["origen"] = "anomalias"
    return {"back_url": back, "from_report": report, "nav_suffix": _suffix(params)}
