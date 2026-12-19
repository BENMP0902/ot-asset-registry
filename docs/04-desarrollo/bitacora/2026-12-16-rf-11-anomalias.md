# 2026-12-16 — RF-11 · Reporte de anomalías

Rama `feat/rf-11-anomaly-report` · Base `eced010` · [Criterios CA-11](../../02-requerimientos/01-requerimientos-rf-rnf.md#rf-11--reporte-de-anomalías)

## 1. Modelo mental

El reporte responde tres preguntas independientes. ¿Consta el alta? ¿Se puede identificar el equipo? ¿Su último movimiento fue una baja? Una ficha incompleta puede tener un historial válido. Sumar las cantidades de las secciones contaría varias veces a algunos activos.

## 2. Decisiones

| Decisión | Motivo |
|---|---|
| Buscar si existe un CHECK_IN en el historial con Exists | Un movimiento aislado de reubicación puede ocultar la ausencia de alta en datos cargados fuera del flujo normal. Evita duplicar activos por cada movimiento. |
| Detectar texto vacío en etiqueta, nombre y nombre del tipo | El modelo exige esos datos. El tipo es una referencia obligatoria. El nombre del tipo se corrige en el catálogo. La descripción y las notas opcionales no originan avisos. |
| Mantener las bajas según el último movimiento | Conserva RF-12. La restricción de zonas exige destino en altas y reubicaciones. Sin movimientos o después de una baja se muestra «Sin zona actual». |
| Conservar consultas independientes por grupo | Se reutiliza el selector autorizado. Cada sección usa los mismos resultados para contar y mostrar. El número de consultas es constante, pero el volumen de datos aún depende de la cantidad de anomalías. |
| Mostrar el identificador si falta la etiqueta | La ficha sigue siendo accesible desde el reporte sin inventar una etiqueta de inventario. |

«Incompleto» se limita a ausencia de datos obligatorios. Comprobar formatos específicos de fabricantes o exigir números de serie requeriría nuevas reglas.

## 3. Seguridad

- **CWE-862 / OWASP A01.** La vista y el servicio mantienen el control de lectura de RF-10. El reporte acepta GET y no modifica datos.
- **CWE-79 / OWASP A03.** La plantilla conserva el escape automático de los datos del catálogo y los activos. Los enlaces usan el identificador numérico.
- La expresión regular de espacios es fija. Se amplió para que los espacios indivisibles se traten igual en los dos motores y en la plantilla.
- Se preservan los roles, las migraciones y las restricciones del historial. No se agregaron dependencias.

## 4. Conexión IT/OT

Un equipo sin alta requiere revisar la trazabilidad. Un tipo sin nombre requiere corregir el catálogo. Una baja puede ser legítima y se muestra para consulta. Ninguna de estas condiciones implica por sí sola una intrusión.

## 5. Vocabulario

| English | Español | Contexto |
|---|---|---|
| Check-in | Alta | Primer registro de incorporación al inventario |
| Non-breaking space | Espacio indivisible | Carácter invisible que puede aparecer al copiar datos |

## 6. Preguntas para Ben

1. ¿Por qué una reubicación aislada no demuestra que hubo un alta?
2. ¿Qué ocurre con los contadores si un activo dado de baja tiene la etiqueta vacía?
3. ¿Dónde conviene corregir el nombre de un tipo que comparten varios equipos?

## 7. English practice

- Suggested commit message — `feat: report missing check-ins and incomplete asset data (RF-11)`
- Review question — Does the report retain a usable link when the asset tag is blank?

## 8. Evidencia

- Línea base de 77 pruebas correctas. La primera ejecución de las nueve pruebas nuevas reprodujo cinco fallos y dos errores por la categoría ausente.
- SQLite y PostgreSQL 17.12 temporal con Psycopg 3.3.10 pasaron 86 de 86 pruebas después de corregir la diferencia con el espacio indivisible. [Salida de SQLite](../../05-pruebas/resultado-pruebas.txt).
- Se probaron ambos roles, ausencia de alta con otros movimientos, datos incompletos, categorías coincidentes, activo operativo sin descripción, secciones vacías, escape de HTML y número constante de consultas.
- Se verificaron el flujo de ambos roles con CSRF y dos casos de concurrencia en PostgreSQL. En Chromium se revisó el reporte vacío, con datos de ejemplo y con textos largos a 320, 375, 768 y 1280 píxeles de ancho.
- `check`, `migrate --check` y `makemigrations --check --dry-run` sin incidencias. `check --deploy` mantiene las cinco advertencias del perfil local sobre HSTS, HTTPS, cookies seguras y depuración.
