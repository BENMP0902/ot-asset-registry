# 01 — Requerimientos (funcionales y no funcionales)

**Proyecto:** OT-Asset-Registry
**Materia:** Aplicaciones de Ingeniería de Software (Hybridge Education)
**Fase:** 2 — Análisis de requerimientos
**Autor:** Benjamín Martínez Pérez (`BENMP0902`)
**Fecha:** 2026-10-25

---

## Nota conceptual

- **Requerimiento funcional (RF):** una *acción* que el sistema ejecuta
  (verbos: registra, lista, consulta). Responde *qué hace*.
- **Requerimiento no funcional (RNF):** una *cualidad* del sistema (seguridad,
  rendimiento, portabilidad). Responde *qué tan bien lo hace*. Debe enunciarse
  con un criterio **verificable**, no como "debe ser seguro".

## Requerimientos funcionales (MVP)

| ID | Requerimiento | Rol |
|---|---|---|
| RF-01 | Gestionar catálogo de tipos de activo (`AssetType`): crear, editar, consultar | Admin |
| RF-02 | Gestionar zonas (`Zone`): CRUD | Admin |
| RF-03 | Dar de alta un activo (`Asset`) → genera movimiento `CHECK_IN` | Admin |
| RF-04 | Listar/consultar activos con filtros (tipo, zona actual, última zona conocida, estado) | Admin + Operador |
| RF-05 | Editar datos descriptivos de un activo | Admin |
| RF-06 | Registrar reubicación de activo entre zonas → movimiento `RELOCATION` | Admin + Operador |
| RF-07 | Dar de baja un activo → movimiento `DECOMMISSION` | Solo Admin |
| RF-08 | Consultar el historial de movimientos de un activo (ledger) | Admin + Operador |
| RF-09 | Autenticarse (login / logout) | Todos |
| RF-10 | Aplicar permisos diferenciados por rol | Sistema |
| RF-11 | Reportar activos anómalos: sin zona, dados de baja o incompletos | Admin + Operador |
| RF-12 | Derivar estado y ubicación actual de cada activo desde su último movimiento | Sistema |

## Requerimientos no funcionales

| ID | Categoría | Criterio verificable |
|---|---|---|
| RNF-01 | Seguridad | Hash PBKDF2+salt en contraseñas; protección CSRF en formularios; consultas parametrizadas vía ORM (anti-SQLi) |
| RNF-02 | Integridad / Auditabilidad | El ledger `AssetMovement` es append-only: los movimientos no se editan ni se eliminan |
| RNF-03 | Trazabilidad | Cada movimiento registra quién (usuario), qué (tipo) y cuándo (timestamp) |
| RNF-04 | Control de acceso | Separación admin/operador; el operador no puede ejecutar `DECOMMISSION` (privilegio mínimo) |
| RNF-05 | Portabilidad | SQLite en desarrollo, PostgreSQL en target; conmutable por configuración |
| RNF-06 | Mantenibilidad | Catálogo de tipos extensible sin modificar código (Open/Closed Principle) |
| RNF-07 | Usabilidad | Interfaz en español, operable por un técnico sin capacitación extensa |

## Criterios de aceptación

### RF-04 — Listar/consultar activos con filtros

| ID | Criterio verificable |
|---|---|
| CA-04.1 | Usuarios con permiso `assets.view_asset` (Administrador y Operador) acceden al listado; un anónimo es redirigido al login. El permiso se verifica también en la capa de servicios. |
| CA-04.2 | El listado se filtra por texto (`q`, etiqueta o nombre, sin distinguir mayúsculas; se consideran solo los primeros 100 caracteres). |
| CA-04.3 | El listado se filtra por estado (`estado`): `activos` (último movimiento Alta o Reubicación) o `baja` (último movimiento Baja). "Todos" incluye además los activos sin alta. |
| CA-04.4 | El listado se filtra por tipo de activo (`tipo`). |
| CA-04.5 | El listado se filtra por zona actual (`zona`): la zona destino del último movimiento (RF-12), nunca una zona del historial. Un activo dado de baja o sin alta no tiene zona actual y nunca aparece con este filtro. |
| CA-04.6 | Los filtros se combinan con Y lógico. Una combinación válida sin coincidencias (por ejemplo, zona actual + `baja`) devuelve una lista vacía sin aviso: los avisos son solo para entrada inválida. |
| CA-04.7 | Los selectores de tipo y de zona ofrecen todo el catálogo, ordenado por código o nombre, incluidas las entradas sin activos. |
| CA-04.8 | Un valor de filtro inválido (no numérico, negativo, decimal, inexistente o fuera de rango, incluido un entero mayor a 64 bits) no produce error 500: la respuesta es 200, ese filtro se ignora, los demás filtros válidos se aplican y se muestra un aviso de texto fijo que nombra solo el campo. El aviso no reproduce el valor enviado, es idéntico para un identificador inexistente y para cualquier otro valor inválido, y no muestra trazas técnicas. |
| CA-04.9 | El formulario muestra seleccionados los filtros válidos aplicados. |
| CA-04.10 | El número de consultas a la base de datos por petición es constante: no crece con la cantidad de activos. |
| CA-04.11 | Ningún dato mostrado (nombres de activos, zonas o tipos) se interpreta como HTML (anti-XSS). |
| CA-04.12 | La última zona conocida (`ultima_zona`) se deriva del movimiento más reciente con ubicación. Se usa el destino y, si falta, el origen. Un activo sin ubicación registrada queda fuera del filtro. |
| CA-04.13 | La lista se pagina de 25 en 25 y admite orden ascendente y descendente por columna. Los empates se resuelven por identificador. Aplicar filtros u ordenar reinicia la página. |
| CA-04.14 | El regreso desde la ficha recupera la consulta original, incluidos los filtros válidos, la página y el orden. Si la página ha dejado de existir se muestra la última disponible. |

### RF-10 — Permisos de consulta y operaciones por rol

| ID | Criterio verificable |
|---|---|
| CA-10.1 | Administrador y Operador pueden consultar el listado, la ficha con historial y el reporte de anomalías. Sin sesión, la aplicación redirige al inicio de sesión. |
| CA-10.2 | Los servicios públicos de lectura requieren `user` y comprueban `assets.view_asset` antes de consultar el inventario. Ante un usuario nulo, anónimo, inactivo o sin permiso lanzan `PermissionDenied`. |
| CA-10.3 | Una cuenta autenticada sin los permisos necesarios recibe HTTP 403 tanto si existe el activo como si no. Con los permisos de la vista, un activo inexistente produce HTTP 404. |
| CA-10.4 | Abrir o enviar los formularios de reubicación y baja exige lectura y el permiso de la operación. Si falta cualquiera de los dos, el historial permanece intacto. |
| CA-10.5 | Ambos roles pueden reubicar. Solo el Administrador puede dar de alta o de baja. Los servicios de escritura verifican el permiso de cada operación. |

### RF-11 — Reporte de anomalías

| ID | Criterio verificable |
|---|---|
| CA-11.1 | Administrador y Operador consultan el reporte. La vista y el servicio comprueban `assets.view_asset` conforme a RF-10. |
| CA-11.2 | «Sin alta registrada» incluye todo activo sin un `CHECK_IN` en su historial, incluso si tiene otros movimientos. |
| CA-11.3 | «Datos incompletos» incluye activos cuya etiqueta, nombre o nombre de tipo estén vacíos o contengan solo espacios en blanco. La descripción y las notas son opcionales. |
| CA-11.4 | «Dados de baja» incluye activos cuyo último movimiento es `DECOMMISSION`. Las altas y reubicaciones exigen zona destino. Los activos sin movimientos y las bajas se muestran sin zona actual. |
| CA-11.5 | Cada activo aparece una vez por categoría aplicable. Los contadores son independientes. Un activo operativo completo con alta registrada queda fuera del reporte. |
| CA-11.6 | Cada categoría indica su cantidad y muestra un mensaje si está vacía. La tabla muestra un registro por equipo con sus categorías, enlace a la ficha, datos faltantes y zona actual. Si falta la etiqueta, se usa «Activo #» seguido de su identificador. |
| CA-11.7 | La vista escapa el texto de los activos y del catálogo. La cantidad de consultas no crece con la cantidad de registros. El reporte es de solo lectura. |
| CA-11.8 | El total cuenta activos únicos. Se puede combinar una categoría con texto por etiqueta, nombre, tipo y zona actual. Los filtros solo cambian las filas y el contador de resultados. |
| CA-11.9 | El reporte comparte los criterios CA-04.12 a CA-04.14. Al volver desde la ficha se recupera también la categoría elegida. Ordenar por categoría usa la primera insignia de la fila. |

### RNF-07 — Visualización

| ID | Criterio verificable |
|---|---|
| CA-07.1 | El usuario puede elegir Industrial, Ciberseguridad o Alto contraste desde el acceso y las vistas de activos sin perder filtros ni entradas de formulario. |
| CA-07.2 | El navegador conserva la preferencia entre páginas si admite almacenamiento local. Sin JavaScript se usa Industrial y se mantienen las operaciones de inventario. |
| CA-07.3 | Los estados usan texto además del color. En pantallas estrechas los valores de las tablas se acompañan de sus etiquetas. |

## Mapeo a estándares de seguridad

- **RNF-01** → OWASP A03 (Injection), A07 (Identification and Authentication Failures).
- **RNF-02 / RNF-03** → CIS Control 8 (Audit Log Management); familia AU de NIST SP 800-53.
- **RNF-04** → OWASP A01 (Broken Access Control); principio de privilegio mínimo.
