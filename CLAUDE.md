# CLAUDE.md — OT-Asset-Registry

Memoria de largo plazo del proyecto para agentes de IA (Claude Code y sus subagentes).
Se carga en cada sesión. Mantenerla corta: cada línea aquí cuesta contexto en TODAS las tareas.
Si una regla deja de ser cierta, se corrige aquí en el mismo commit que cambia el código.

## Qué es

Inventario y trazabilidad de activos OT (eléctricos, de red, de control) con un ledger
append-only de movimientos. Proyecto integrador académico (Hybridge). Alineado a NIST CSF ID.AM
y CIS Control 1. No es un sistema certificado para planta.

## Stack y comandos

- Python 3.10+, Django 5.2 LTS, django-environ. SQLite en desarrollo; PostgreSQL objetivo.
- El código vive en `src/`. Ejecutar todo desde la raíz del repo.
- Pruebas: `python src/manage.py test assets` (deben pasar todas antes de proponer un commit).
- Verificación de configuración: `python src/manage.py check --deploy` (revisar, no silenciar).
- Migraciones nuevas: `python src/manage.py makemigrations assets` y revisar el archivo generado.

## Invariantes que NINGÚN agente puede romper

1. `AssetMovement` es append-only: sin `update()`, `delete()` ni edición de filas existentes,
   tampoco en Admin. Zona y estado de un activo se DERIVAN del último movimiento; nunca se
   agregan columnas `zone`/`status` a `Asset`.
2. La autorización se verifica en la capa de servicios (`services.py`), no solo en vistas o
   plantillas. Ocultar un botón no es un control.
3. Alta de activo + `CHECK_IN` ocurren en la misma transacción atómica.
4. Reubicación y baja bloquean la fila del activo (`select_for_update`).
5. Las migraciones ya aplicadas (`0001`–`0003`) no se editan: los cambios van en migraciones nuevas.
6. Nunca leer, imprimir ni commitear `.env`, secretos o credenciales.
7. No se eliminan ni debilitan pruebas existentes para "hacer pasar" un cambio.

## Convenciones

- Código, nombres y mensajes de commit en inglés; documentación y comentarios didácticos en español.
- Conventional Commits (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`), cambios atómicos.
- TDD: primero la prueba que falla, luego el código mínimo, luego refactor.
- Arquitectura: monolito modular por capas. No agregar patrones, capas o dependencias sin una
  justificación escrita (trade-off) en la bitácora. Acumular patrones no es un objetivo.
- Cada dependencia nueva se fija con versión exacta en `src/requirements.txt`.

## Flujo de trabajo con agentes (human-in-the-loop)

1. `arquitecto` propone un plan (solo lectura). **Ben aprueba o corrige el plan.**
2. `implementador` ejecuta el plan con TDD y corre la suite.
3. `revisor-seguridad` audita el diff (solo lectura) y reporta hallazgos con CWE/OWASP.
4. `tutor` documenta en `docs/04-desarrollo/bitacora/` qué se decidió, por qué y qué alternativas
   se descartaron, y deja preguntas de comprensión para Ben.
5. **Ben revisa el diff, responde las preguntas del tutor y hace el commit.** Ningún agente
   hace `git push` ni commits sin aprobación explícita.

## Pendientes conocidos (backlog)

- Paginacion
- Filtro de ultima zona conocida.
- Autorizacion en lecturas
- Centralizar la subconsulta del "último movimiento" (`order_by("-timestamp", "-id")`), hoy
  triplicada en `Asset.last_movement()`, `assets_with_state()` y el `alias()` de `search_assets`
  (aceptada en RF-04 v3; el refactor sí toca `assets_with_state()`).
- Fase 6: LOGGING a archivo de eventos de seguridad (403, login fallido) con usuario e IP,
  pensado como fuente para Wazuh/SOC.
- Adaptador de PostgreSQL y validación del despliegue con `DATABASE_URL`.
- Despliegue en servidor propio con telemetría (Wazuh).
