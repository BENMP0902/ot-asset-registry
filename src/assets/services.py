"""
Capa de servicios de OT-Asset-Registry.

Aquí vive la lógica de negocio que involucra VARIAS filas o la identidad del usuario:
- Autorización (permisos de negocio), verificada donde ocurre la acción, no en la UI.
- Atomicidad: el alta crea el Asset y su CHECK_IN juntos, o no crea nada.
- Reglas que una restricción CHECK no puede ver: "no mover un activo dado de baja".
- Consultas de estado derivado SIN el problema N+1.

Las vistas (Bloque 4b) solo traducen HTTP <-> llamadas a estas funciones.
Convención de errores:
- PermissionDenied -> el usuario no puede hacerlo   (Django lo convierte en HTTP 403)
- ValidationError  -> la operación viola una regla   (la vista lo muestra en el formulario)
"""

import re
from collections.abc import Mapping

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Exists, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce

from .models import Asset, AssetMovement, MovementType

# Valores del filtro de estado tal como viajan en la query string (?estado=...).
# Van en español porque son interfaz visible y ya existen enlaces guardados con ellos.
STATUS_ACTIVE = "activos"
STATUS_DECOMMISSIONED = "baja"


# -----------------------------------------------------------------------------
# Utilidades internas
# -----------------------------------------------------------------------------

def _require_perm(user, codename):
    """Autoriza o lanza PermissionDenied. Ocultar un botón NO es control de acceso."""
    # has_perm ya devuelve False para usuarios inactivos (is_active=False)
    if user is None or not user.is_authenticated or not user.has_perm(f"assets.{codename}"):
        raise PermissionDenied(f"No tienes permiso para esta operación ({codename}).")


def _lock_asset(asset):
    """
    Bloquea la fila del activo hasta que termine la transacción.
    En PostgreSQL emite SELECT ... FOR UPDATE: si dos usuarios mueven el MISMO activo
    a la vez, el segundo espera al primero y lee su movimiento (evita CWE-362, race condition).
    En SQLite se ignora: la propia BD serializa las escrituras.
    """
    return Asset.objects.select_for_update().get(pk=asset.pk)


def _last_movement_or_error(asset):
    """Último movimiento de un activo OPERATIVO. Regla de varias filas: un CHECK no la puede ver."""
    last = asset.last_movement()
    if last is None:
        raise ValidationError("El activo no tiene alta registrada (anomalía); no admite movimientos.")
    if last.movement_type == MovementType.DECOMMISSION:
        raise ValidationError("El activo está dado de baja; no admite más movimientos.")
    return last


# -----------------------------------------------------------------------------
# Comandos: cambian el estado (siempre dentro de una transacción)
# -----------------------------------------------------------------------------

def register_asset(*, user, tag, name, asset_type, zone, description="", note=""):
    """UC-04: alta = Asset + movimiento CHECK_IN, de forma ATÓMICA."""
    _require_perm(user, "register_checkin")
    if zone is None:
        raise ValidationError({"zone": "El alta requiere una zona inicial."})

    with transaction.atomic():                       # todo o nada: nunca queda un activo sin CHECK_IN
        asset = Asset(
            tag=tag.strip(),                         # normaliza: " VFD-001 " y "VFD-001" son el mismo
            name=name.strip(),
            asset_type=asset_type,
            description=description,
        )
        asset.full_clean()                           # valida longitudes, obligatorios y unicidad del tag
        try:
            asset.save()
        except IntegrityError as exc:                # carrera: otro usuario registró el mismo tag entre
            raise ValidationError(                   # full_clean() y save(). La BD tiene la última palabra.
                {"tag": "Ya existe un activo con esta etiqueta."}
            ) from exc
        AssetMovement.objects.create(
            asset=asset,
            movement_type=MovementType.CHECK_IN,
            to_zone=zone,
            performed_by=user,                       # la firma sale de la sesión, nunca del formulario
            note=note,
        )
    return asset


def relocate_asset(*, user, asset, to_zone, note=""):
    """UC-07: reubicación. El ORIGEN lo deriva el servidor; el cliente solo elige el destino."""
    _require_perm(user, "relocate_asset")
    if to_zone is None:
        raise ValidationError({"to_zone": "Selecciona la zona destino."})

    with transaction.atomic():
        asset = _lock_asset(asset)                   # relee el activo con la fila bloqueada
        last = _last_movement_or_error(asset)
        if last.to_zone_id == to_zone.pk:
            raise ValidationError({"to_zone": "El activo ya está en esa zona."})
        return AssetMovement.objects.create(
            asset=asset,
            movement_type=MovementType.RELOCATION,
            from_zone_id=last.to_zone_id,            # derivado del ledger: el usuario no puede mentir sobre el origen
            to_zone=to_zone,
            performed_by=user,
            note=note,
        )


def decommission_asset(*, user, asset, note):
    """UC-08: baja. Exclusiva del Administrador y SIEMPRE con motivo (trazabilidad)."""
    _require_perm(user, "decommission_asset")
    if not (note or "").strip():
        raise ValidationError({"note": "La baja requiere un motivo."})

    with transaction.atomic():
        asset = _lock_asset(asset)
        last = _last_movement_or_error(asset)
        return AssetMovement.objects.create(
            asset=asset,
            movement_type=MovementType.DECOMMISSION,
            from_zone_id=last.to_zone_id,            # de dónde salió de operación
            to_zone=None,                            # la restricción CHECK exige destino nulo
            performed_by=user,
            note=note.strip(),
        )


# -----------------------------------------------------------------------------
# Consultas: leen el estado derivado en UNA sola consulta
# -----------------------------------------------------------------------------

def _assets_with_state():
    """
    Activos anotados con su estado derivado, resuelto por la BD en una sola consulta.

    current_zone() del modelo hace 1 consulta por activo (N+1). Aquí una subconsulta
    correlacionada (Subquery + OuterRef) obtiene "el último movimiento de cada activo"
    dentro del mismo SELECT.

    Nombres de anotación distintos a los métodos del modelo (current_zone, current_status)
    a propósito: una anotación con el mismo nombre taparía el método.
    """
    # Meta.ordering fija el último movimiento por fecha y desempata por id.
    last = AssetMovement.objects.filter(asset=OuterRef("pk"))
    # Una baja válida registra el origen. Si falta en datos antiguos, buscar
    # hacia atrás el movimiento más reciente con una zona conocida.
    known = last.exclude(to_zone=None, from_zone=None).annotate(
        zone_pk=Coalesce("to_zone_id", "from_zone_id"),
        code=Coalesce("to_zone__code", "from_zone__code"),
    )
    return (
        Asset.objects.select_related("asset_type")
        .alias(
            current_zone_pk=Subquery(last.values("to_zone_id")[:1]),
            last_zone_pk=Subquery(known.values("zone_pk")[:1]),
        )
        .annotate(
            last_movement_type=Subquery(last.values("movement_type")[:1]),
            zone_code=Subquery(last.values("to_zone__code")[:1]),
            zone_name=Subquery(last.values("to_zone__name")[:1]),
            last_zone_code=Subquery(known.values("code")[:1]),
        )
    )


def assets_with_state(*, user):
    """RF-10: autoriza la lectura antes de construir la consulta de inventario."""
    _require_perm(user, "view_asset")
    return _assets_with_state()


def get_asset(*, user, pk):
    """Devuelve el activo con su estado o lanza Asset.DoesNotExist tras autorizar."""
    return assets_with_state(user=user).get(pk=pk)


def _text_filter(q, *fields):
    """Búsqueda literal. En SQLite, LIKE ignora mayúsculas solo para ASCII."""
    term = q[:100]
    lookup = "icontains" if term.isascii() else "iregex"
    if lookup == "iregex":
        term = re.escape(term)
    match = Q()
    for field in fields:
        match |= Q(**{f"{field}__{lookup}": term})
    return match


def search_assets(*, user, q="", status="", asset_type=None, zone=None, last_zone=None):
    """
    RF-04: listado filtrado por texto, estado, tipo, zona actual y última zona conocida (AND), en una sola consulta.

    assets_with_state verifica view_asset antes de aplicar los filtros.

    asset_type, zone y last_zone llegan como INSTANCIAS ya validadas por el formulario, o None.
    El servicio nunca recibe texto crudo de la URL.
    """
    qs = assets_with_state(user=user)
    if q:
        qs = qs.filter(_text_filter(q, "tag", "name"))
    if status == STATUS_ACTIVE:
        qs = qs.filter(last_movement_type__in=[MovementType.CHECK_IN, MovementType.RELOCATION])
    elif status == STATUS_DECOMMISSIONED:
        qs = qs.filter(last_movement_type=MovementType.DECOMMISSION)
    # Cualquier otro valor de status no filtra: lista blanca, no lista negra.
    if asset_type is not None:
        qs = qs.filter(asset_type=asset_type)        # FK directa, indexada automáticamente
    if zone is not None:
        qs = qs.filter(current_zone_pk=zone.pk)
    if last_zone is not None:
        qs = qs.filter(last_zone_pk=last_zone.pk)
    return qs


class _AnomalyReport(Mapping):
    """Mantiene la consulta por categoría y ofrece totales y filas sin cargar el inventario."""

    groups = {
        "sin_alta": Q(missing_checkin=True),
        "incompletos": Q(incomplete=True),
        "dados_de_baja": Q(last_movement_type=MovementType.DECOMMISSION),
    }
    any_group = groups["sin_alta"] | groups["incompletos"] | groups["dados_de_baja"]

    def __init__(self, assets):
        self.assets = assets

    def __iter__(self):
        return iter(self.groups)

    def __len__(self):
        return len(self.groups)

    def __getitem__(self, key):
        return self.assets.filter(self.groups[key])

    def counts(self):
        # Las condiciones se solapan. El total cuenta cada fila de Asset una sola vez.
        return self.assets.aggregate(
            total=Count("pk", filter=self.any_group),
            **{key: Count("pk", filter=condition) for key, condition in self.groups.items()},
        )

    def search(self, *, category="", q="", last_zone=None):
        qs = self.assets.filter(self.groups.get(category, self.any_group))
        if last_zone is not None:
            qs = qs.filter(last_zone_pk=last_zone.pk)
        if q:
            qs = qs.filter(_text_filter(q, "tag", "name", "asset_type__name", "zone_code", "zone_name"))
        return qs


def anomaly_report(*, user):
    """
    RF-11: cada categoría es independiente. Los campos opcionales no generan avisos.

    CHECK_IN y RELOCATION exigen destino. Un activo sin zona está sin movimientos
    o dado de baja. Además, un historial importado puede carecer de CHECK_IN.
    """
    qs = assets_with_state(user=user)
    checkins = AssetMovement.objects.filter(asset=OuterRef("pk"), movement_type=MovementType.CHECK_IN)
    # PostgreSQL interpreta \s según la configuración regional. Incluimos los
    # espacios Unicode que str.strip() reconoce en formularios y plantillas.
    blank = "^[\\s\x1c-\x1f\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]*$"
    return _AnomalyReport(qs.annotate(
        missing_checkin=~Exists(checkins),
        incomplete=Q(tag__regex=blank) | Q(name__regex=blank) | Q(asset_type__name__regex=blank),
    ))
