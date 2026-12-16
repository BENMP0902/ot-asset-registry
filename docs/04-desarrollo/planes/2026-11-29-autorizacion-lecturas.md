# RF-10 — Autorización de lecturas en los servicios

**Implementado y probado** en `feat/rf-10-autorizacion-lecturas`. La [bitácora del ciclo](../bitacora/2026-12-16-rf-10-autorizacion-lecturas.md) documenta la alternativa A, los permisos de los formularios y la validación. Se conserva a continuación la propuesta original como antecedente.

## 1. Objetivo y alcance
- **Objetivo:** que ninguna lectura pública del servicio entregue datos sin verificar `assets.view_asset`. Hoy `assets_with_state()` y `anomaly_report()` (`/home/benmp/dev/ot-asset-registry/src/assets/services.py`, líneas 132–170) no reciben `user`, y las vistas `asset_detail`, `asset_relocate`, `asset_decommission` y `anomalies` (`/home/benmp/dev/ot-asset-registry/src/assets/views.py`, líneas 47–126) dependen solo de los decoradores.
- **Entra:** funciones públicas de lectura con `user` obligatorio, las vistas actualizadas y las pruebas nuevas.
- **No entra:** cambios de roles o permisos (0003), ni comandos (ya verifican), ni LOGGING (Fase 6).

## 2. Requerimiento relacionado
RF-10 (permisos por rol), RNF-04 (control de acceso), invariante 2 de `CLAUDE.md`. Estas lecturas no tienen CA propios.

## 3. Diseño propuesto
- Renombrar el selector actual a `_assets_with_state()` (privado y sin verificación). Solo lo usan funciones del servicio que ya verificaron permisos (`search_assets`, `filter_choices` y las nuevas).
- Funciones públicas que verifican primero con `_require_perm(user, "view_asset")`:
  - `assets_with_state(*, user)`
  - `get_asset(*, user, pk)`, que devuelve el activo anotado o lanza `Http404`/`DoesNotExist`. La vista mantiene `get_object_or_404`; ver la pregunta 2.
  - `anomaly_report(*, user)`
- Las vistas de detalle y anomalías pasan `user=request.user`.
- `asset_relocate` y `asset_decommission` obtienen el activo con `get_asset` (pregunta 2). La autorización de la acción ya la hacen `relocate_asset` y `decommission_asset`.

## 4. Alternativas
| Enfoque | Ventajas | Desventajas | Cuándo usar |
|---|---|---|---|
| **A. `user` obligatorio en las públicas + selector privado `_` interno** (recomendado) | Invariante uniforme; olvidar el `user` provoca un `TypeError` inmediato | Cambia firmas usadas por 2 pruebas existentes | Si Ben aprueba ajustar esas llamadas |
| B. Funciones públicas nuevas (`list_assets`, `get_asset`, `get_anomaly_report`) y conservar las actuales como internas documentadas | No toca ninguna prueba existente | Dos nombres por concepto; las actuales siguen siendo públicas por convención, no por diseño | Si no se quiere tocar ninguna prueba |
| C. `user=None` opcional | Compatible hacia atrás | Llamar sin `user` saltaría el control: anula el objetivo | Descartado |
| D. Nada (solo decoradores) | Cero trabajo | Viola el invariante 2 en lecturas | Descartado |

## 5. Pruebas primero
- `test_assets_with_state_requires_view_permission` (anónimo y sin grupo lanzan `PermissionDenied`)
- `test_anomaly_report_requires_view_permission`
- `test_get_asset_requires_view_permission`
- `test_get_asset_returns_annotated_asset_in_one_query`
- `test_asset_detail_view_uses_service_authorization`: con un `mock.patch` que simula un usuario sin permiso más allá del decorador, o con una prueba unitaria del servicio. Mantenerla simple.
- **Impacto en pruebas existentes:** con la alternativa A, `test_assets_with_state_runs_a_single_query` y `test_anomaly_report` (`/home/benmp/dev/ot-asset-registry/src/assets/tests/test_services.py`, líneas 97–115) tendrían que pasar `user=self.admin_user`. No se debilitan (las aserciones quedan iguales), pero **se modifican**, y por el invariante 7 eso requiere tu aprobación explícita. Con la alternativa B no se tocan.

## 6. Riesgos de seguridad
CWE-862 / CWE-285 (OWASP A01): una vista nueva sin decorador podría filtrar el inventario. Este plan cierra ese hueco. CWE-639 (IDOR) no aplica hoy, porque no hay permisos por objeto. Si en el futuro hay activos por planta o área, `get_asset` es el punto donde agregar ese control.

## 7. Invariantes en juego
2 (objetivo de esta tarea); 7 (ver el punto 5); 1, 3, 4 y 5 no se tocan.

## 8. Pasos
1. Pruebas nuevas en rojo.
2. Selector privado y funciones públicas con `user`.
3. Vistas actualizadas.
4. Suite en verde.
5. Commit sugerido: `refactor: enforce view permission in read services`.

## 9. Preguntas abiertas para Ben
1. ¿Alternativa A (ajustar dos llamadas en pruebas existentes, sin debilitarlas) o B (sin tocar pruebas, a costa de nombres duplicados)?
2. Las vistas de reubicación y baja hoy cargan el activo con `assets_with_state()`. ¿Deben exigir también `view_asset`, vía `get_asset`, o basta con el permiso de la acción? Hoy ambos roles tienen los dos permisos, así que en la práctica no hay diferencia.
3. ¿Se registra (Fase 6) un `PermissionDenied` en lecturas igual que en comandos?
