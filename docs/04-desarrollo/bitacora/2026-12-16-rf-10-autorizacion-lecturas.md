# 2026-12-16 — RF-10 · Autorización de lecturas de inventario

Rama `feat/rf-10-autorizacion-lecturas` · Base `eef1475` · [Plan](../planes/2026-11-29-autorizacion-lecturas.md) · [Criterios CA-10](../../02-requerimientos/01-requerimientos-rf-rnf.md#rf-10--permisos-de-consulta-y-operaciones-por-rol)

## 1. Modelo mental

Los permisos para consultar un activo y para cambiar su ubicación son independientes.
Los dos grupos del proyecto ya tienen permiso de lectura. En una cuenta con permisos
asignados individualmente puede faltar uno de ellos. Por eso un formulario que muestra
el activo y permite moverlo exige ambos permisos, tanto en GET como en POST.

## 2. Decisiones

| Decisión | Alternativa considerada | Consecuencia |
|---|---|---|
| Aplicar la alternativa A del plan y exigir `user` por nombre | Conservar funciones públicas sin usuario | Se adaptaron dos llamadas en pruebas existentes y se conservaron sus aserciones. |
| Centralizar la autorización en `assets_with_state(user=...)` | Repetir la comprobación en cada consulta | `get_asset`, `search_assets` y `anomaly_report` pasan por el mismo control. Solo la función autorizada usa el selector privado `_assets_with_state()`. |
| Dejar que `get_asset` lance `Asset.DoesNotExist` | Lanzar un error HTTP desde el servicio | La vista traduce únicamente la ausencia a HTTP 404. Un permiso denegado sigue su curso hasta HTTP 403. |
| Exigir lectura y acción en ambas vistas de movimientos | Comprobar solo la acción | Las cuentas con permisos individuales necesitan ambos. Los grupos y los comandos de escritura conservan sus permisos actuales. |

## 3. Revisión de seguridad

| Riesgo | Referencia | Resultado |
|---|---|---|
| Lecturas de inventario sin comprobar permisos en el servicio | CWE-862, OWASP A01 | Se comprueba el permiso antes de construir la consulta o devolver resultados. |
| Distinguir si existe un activo sin contar con permiso de lectura | CWE-203 | La misma solicitud sin permiso devuelve 403 para ambos casos. Solo las solicitudes autorizadas pueden obtener un 404 por ausencia. |
| Modificar el historial con permisos insuficientes desde un formulario | CWE-285, OWASP A01 | Si falta lectura o acción, se deniega el envío antes de registrar el movimiento. |

El control se aplica a los servicios públicos de inventario. Las consultas directas al ORM
quedan fuera de esta interfaz. La política actual es global por permiso. El registro
persistente de eventos denegados sigue previsto para la fase 6.

## 4. Conexión IT/OT

Una ficha puede revelar la ubicación de un equipo y su historial. Una cuenta técnica con un
permiso de operación aislado necesita autorización de lectura para ver esos datos en la aplicación.

## 5. Vocabulario

| English | Español | Contexto |
|---|---|---|
| Least privilege | Mínimo privilegio | Cada cuenta recibe los permisos necesarios para su tarea. |
| Permission cache | Caché de permisos | Django puede reutilizar los permisos ya consultados para la misma instancia de usuario. |

## 6. Preguntas para Ben

1. ¿Qué podría pasar si una vista nueva usara directamente el selector privado?
2. ¿Por qué se comprueban los permisos antes de buscar el activo?
3. ¿Qué diferencia hay entre medir las consultas de permisos y medir las del inventario?

## 7. English practice

- Suggested commit message — `refactor: enforce view permission in read services`
- Review question — Does every public inventory query check the user's permission before looking up an asset?

## 8. Evidencia

- Antes del cambio pasaban las 67 pruebas originales. Las pruebas nuevas reprodujeron respuestas 200 y 404 al abrir formularios con permiso de acción y sin lectura. También detectaron las firmas sin usuario y la ausencia de `get_asset`.
- Se agregaron cinco pruebas de servicio y cinco de vistas. [Resultado en SQLite](../../05-pruebas/resultado-pruebas.txt) y ejecución con PostgreSQL 17.12 temporal mediante `DATABASE_URL` y Psycopg 3.3.10, ambas con 77/77 correctas.
- Con permisos en caché, la consulta de detalle autorizada obtiene el tipo, la zona y el último movimiento en una consulta. La denegada ejecuta cero consultas.
- También pasaron los flujos con CSRF activo en ambos motores y las dos pruebas externas de concurrencia en PostgreSQL.
- `check`, `migrate --check` y `makemigrations --check --dry-run` sin incidencias. El perfil local mantiene las cinco advertencias de `check --deploy` sobre HSTS, HTTPS, cookies seguras y depuración.
