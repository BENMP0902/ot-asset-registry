# OT-Asset-Registry

Sistema web para el inventario y la trazabilidad de activos industriales de tecnología operacional (OT). Permite registrar activos, consultar su ubicación y estado, documentar reubicaciones y bajas, y conservar un historial auditable de cada movimiento.

El proyecto se desarrolla como proyecto integrador de **Aplicaciones de Ingeniería de Software** de Hybridge Education. El escenario de uso es una instalación industrial simulada.

[![Python](https://img.shields.io/badge/Python-3.x-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Django](https://img.shields.io/badge/Django-5.2.18-092E20?logo=django&logoColor=white)](https://www.djangoproject.com/)
[![Database](https://img.shields.io/badge/Database-SQLite%20%7C%20PostgreSQL-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Tests](https://img.shields.io/badge/Tests-106%20passing-brightgreen)](#pruebas)

---

## Tabla de contenido

- [Propósito y contexto](#propósito-y-contexto)
- [Funcionalidades implementadas](#funcionalidades-implementadas)
- [Modelo de dominio y trazabilidad](#modelo-de-dominio-y-trazabilidad)
- [Roles y permisos](#roles-y-permisos)
- [Arquitectura](#arquitectura)
- [Tecnologías](#tecnologías)
- [Estructura del repositorio](#estructura-del-repositorio)
- [Requisitos previos](#requisitos-previos)
- [Instalación y ejecución](#instalación-y-ejecución)
- [Configuración](#configuración)
- [Pruebas](#pruebas)
- [Seguridad y decisiones de diseño](#seguridad-y-decisiones-de-diseño)
- [Estado del proyecto y alcance](#estado-del-proyecto-y-alcance)
- [Documentación](#documentación)
- [Autor](#autor)

## Propósito y contexto

En un entorno industrial, conocer qué activos existen, dónde están instalados y qué cambios han experimentado es una condición básica para administrarlos y protegerlos. OT-Asset-Registry aborda este problema mediante un inventario centralizado para activos eléctricos, de red y de control.

El proyecto se relaciona con la función **Identify – Asset Management (ID.AM)** del [NIST Cybersecurity Framework](https://www.nist.gov/cyberframework) y con [CIS Control 1: Inventory and Control of Enterprise Assets](https://www.cisecurity.org/controls/inventory-and-control-of-enterprise-assets). Su premisa es sencilla: no es posible administrar ni proteger de forma consistente aquello que no está identificado.

> **Alcance:** aplicación académica en desarrollo para un escenario industrial simulado. No debe considerarse, en su estado actual, un sistema certificado ni una solución lista para operar en una planta de producción.

## Funcionalidades implementadas

La aplicación web incluye las siguientes capacidades en el código disponible:

| Área | Capacidad | Disponibilidad |
|---|---|---|
| Inventario | Consulta del listado de activos | Implementada |
| Búsqueda | Búsqueda textual por etiqueta o nombre | Implementada |
| Filtros | Por tipo, zona actual, última zona conocida y estado, combinables con la búsqueda | Implementados |
| Detalle | Ficha de activo con su historial de movimientos | Implementada |
| Alta | Registro de un activo junto con su movimiento inicial `CHECK_IN` | Implementada |
| Reubicación | Movimiento entre zonas con origen calculado por el servidor | Implementada |
| Baja | Registro de `DECOMMISSION` con motivo obligatorio | Implementada; restringida al Administrador |
| Anomalías | Reporte de activos sin alta, con datos incompletos o dados de baja | Implementado |
| Catálogos | Administración de tipos de activo y zonas desde Django Admin | Implementada |
| Acceso | Inicio y cierre de sesión, grupos y permisos diferenciados | Implementado |
| Auditoría | Consulta del historial inmutable de movimientos | Implementada |

La interfaz de usuario está construida con plantillas HTML renderizadas en el servidor (server-side rendering). La aplicación no expone una API REST en la implementación actual.

### Navegación y ubicación

El inventario y el reporte muestran **25 activos por página**. Pulsa el encabezado de una columna para ordenar y vuelve a pulsarlo para invertir el sentido. En móvil utiliza el selector **Ordenar por** y aplica la consulta. Al cambiar el orden o los filtros vuelves a la primera página. Desde la ficha, el enlace de regreso recupera la vista, los filtros, el orden y la página.

**Zona actual** identifica dónde opera el equipo. **Última zona conocida** también permite localizar equipos retirados según su último registro de ubicación. Si una bomba se trasladó de A a B y se dio de baja, aparece al seleccionar B como última zona conocida y figura sin zona actual. Seleccionar A no la incluye.

### Temas de la interfaz

El selector de la cabecera ofrece **Industrial** (predeterminado), **Ciberseguridad** (oscuro) y **Alto contraste** (texto ampliado, fondo negro y controles amarillos). Se puede cambiar de tema sin recargar la página. La preferencia se guarda en el navegador del equipo y se comparte entre las cuentas que usen ese perfil. Django Admin conserva su interfaz propia.

Sin JavaScript se mantiene el tema Industrial y los filtros funcionan en el servidor. El navegador carga CSS, iconos y JavaScript locales. En desarrollo, `runserver` sirve estos archivos con `DEBUG=True`. Para despliegue se deben reunir con `python src/manage.py collectstatic --noinput` y servir el contenido de `staticfiles/` bajo `/static/`.

### Reporte de anomalías

Desde **Anomalías** (`/anomalias/`), Administrador y Operador pueden revisar tres grupos y abrir la ficha de cada activo.

- **Sin alta registrada** incluye activos sin un movimiento `CHECK_IN`, aunque tengan otros movimientos.
- **Datos incompletos** indica si falta la etiqueta, el nombre del activo o el nombre del tipo. Los espacios en blanco cuentan como datos ausentes. La descripción y las notas siguen siendo opcionales.
- **Dados de baja** reúne los activos cuyo último movimiento es `DECOMMISSION`.

Los grupos pueden coincidir. Por ejemplo, un activo sin etiqueta y sin movimientos figura en los dos primeros. El total lo cuenta una sola vez y la tabla muestra ambas categorías en una fila. Selecciona un contador para filtrar y combina la selección con una búsqueda por etiqueta, nombre, tipo o zona. Los contadores superiores conservan el total del reporte y el contador de la tabla indica las coincidencias. Puedes añadir la última zona conocida a la consulta. **Restablecer** elimina todos los filtros y recupera el orden inicial. La consulta conserva intacto el historial.

### Flujo de trabajo de un activo

1. Un usuario autorizado registra el activo y selecciona su zona inicial.
2. El sistema crea el activo y su movimiento `CHECK_IN` dentro de una misma transacción.
3. Cuando el activo cambia de ubicación, un usuario autorizado registra una reubicación `RELOCATION`.
4. El sistema obtiene la zona de origen del último movimiento; el usuario únicamente selecciona el destino.
5. Si el activo sale de operación, un Administrador registra `DECOMMISSION` e indica el motivo.
6. El estado y la ubicación actuales se determinan a partir del movimiento más reciente, sin duplicar esos datos en la tabla del activo.

## Modelo de dominio y trazabilidad

El dominio se organiza alrededor de cuatro entidades principales:

| Entidad | Responsabilidad |
|---|---|
| `AssetType` | Catálogo extensible de tipos de equipo |
| `Zone` | Catálogo de ubicaciones físicas o zonas industriales |
| `Asset` | Identidad y datos descriptivos del activo |
| `AssetMovement` | Registro histórico de altas, reubicaciones y bajas |

Los movimientos admiten tres tipos:

- `CHECK_IN`: incorpora un activo al inventario y establece su zona inicial.
- `RELOCATION`: registra el cambio desde una zona de origen hacia una zona destino.
- `DECOMMISSION`: registra la salida de operación; no tiene zona destino.

### Ledger append-only

`AssetMovement` funciona como un **ledger append-only** (registro de solo adición). Los movimientos existentes no se pueden editar ni eliminar desde el modelo, el ORM ni el panel de administración. Cada movimiento conserva el activo involucrado, el tipo de operación, las zonas correspondientes, el usuario que la ejecutó, una marca temporal generada por el servidor y una nota opcional.

La ubicación y el estado no se almacenan como atributos mutables de `Asset`: se derivan del último movimiento. Esto evita que el inventario y su historial mantengan versiones contradictorias de la situación de un equipo.

El modelo también aplica restricciones de integridad en base de datos para validar las combinaciones de zonas permitidas según el tipo de movimiento. Los activos y las zonas referenciados por el historial están protegidos contra eliminación mediante `on_delete=PROTECT`.

## Roles y permisos

El proyecto define dos grupos de autorización, creados mediante una migración de datos:

| Operación | Administrador | Operador |
|---|:---:|:---:|
| Consultar activos e historial | Sí | Sí |
| Consultar tipos de activo y zonas | Sí | Sí |
| Administrar tipos de activo y zonas | Sí | No |
| Registrar activos (`CHECK_IN`) | Sí | No |
| Reubicar activos (`RELOCATION`) | Sí | Sí |
| Dar de baja activos (`DECOMMISSION`) | Sí | No |
| Consultar reporte de anomalías | Sí | Sí |
| Editar datos descriptivos desde Django Admin | Según permisos asignados | No |

Las vistas y los servicios comprueban los permisos. Las consultas públicas de inventario requieren el argumento `user` y verifican `assets.view_asset` antes de consultar los activos. Para abrir o enviar un formulario de reubicación o baja se necesitan el permiso de lectura y el de la acción. Los servicios de escritura vuelven a verificar el permiso de la operación.

Si falta un permiso, la aplicación responde con HTTP 403 incluso cuando el activo solicitado no existe. Solo quien tiene los permisos de la vista puede recibir un 404 por un activo inexistente. Los visitantes sin sesión se redirigen al inicio de sesión.

El ledger es de solo lectura en Django Admin, incluso para el superusuario a través de la interfaz de administración del modelo.

## Arquitectura

La aplicación utiliza un **monolito modular por capas** (*layered modular monolith*), apropiado para el alcance del MVP. Las responsabilidades están separadas de la siguiente manera:

| Componente | Responsabilidad |
|---|---|
| URLConf | Enruta las solicitudes hacia las vistas |
| Vistas (`views.py`) | Gestionan HTTP, formularios, respuestas y mensajes |
| Servicios (`services.py`) | Aplican reglas de negocio, permisos y transacciones |
| Modelos (`models.py`) | Definen entidades, relaciones e invariantes de persistencia |
| Formularios (`forms.py`) | Validan y normalizan los datos de entrada |
| Plantillas | Renderizan la interfaz HTML del lado del servidor |
| Django Admin | Proporciona administración de catálogos y consulta controlada de registros |

La capa de servicios concentra las operaciones de negocio para que puedan probarse sin depender de una petición HTTP. Las transacciones atómicas garantizan que el alta del activo y su movimiento inicial se confirmen juntos o no se confirme ninguno.

En PostgreSQL, la reubicación y la baja utilizan bloqueo de fila (`SELECT ... FOR UPDATE`) para evitar que operaciones concurrentes sobre un mismo activo lean un estado anterior y generen movimientos incompatibles. SQLite se utiliza como base de datos de desarrollo; su comportamiento de bloqueo no equivale al de PostgreSQL.

## Tecnologías

| Tecnología | Uso |
|---|---|
| Python 3 | Lenguaje de programación |
| Django 5.2.18 | Framework web, ORM, autenticación, sesiones, formularios y administración |
| django-environ 0.14.0 | Lectura y conversión tipada de variables de entorno |
| SQLite | Base de datos predeterminada para desarrollo |
| PostgreSQL | Motor previsto para el entorno objetivo |
| Git / GitHub | Control de versiones y alojamiento del proyecto |
| WSL2 (Kali Linux) y Visual Studio Code | Entorno de desarrollo utilizado |

Las dependencias Python están fijadas en [`src/requirements.txt`](src/requirements.txt). La configuración de base de datos acepta `DATABASE_URL`; para utilizar PostgreSQL debe instalarse y configurarse el adaptador Python correspondiente, que no está incluido en el archivo de dependencias actual.

## Estructura del repositorio

```text
ot-asset-registry/
├── docs/
│   ├── 01-planeacion/          # Definición del problema y plan del proyecto
│   ├── 02-requerimientos/      # Requerimientos funcionales y no funcionales
│   ├── 03-diseno/              # Casos de uso, clases, modelo ER y arquitectura
│   │   └── img/                # Recursos gráficos de diseño
│   ├── 04-desarrollo/          # Espacio reservado para documentación de desarrollo
│   ├── 05-pruebas/             # Evidencia y resultados de pruebas
│   └── 06-entrega/             # Espacio reservado para documentación de entrega
├── src/
│   ├── assets/
│   │   ├── migrations/         # Migraciones del dominio y creación de roles
│   │   ├── templates/          # Plantillas HTML de la aplicación
│   │   ├── tests/              # Pruebas de modelos, roles, servicios y vistas
│   │   ├── admin.py            # Configuración de Django Admin
│   │   ├── forms.py            # Formularios y validación de entrada
│   │   ├── models.py           # Entidades y ledger de movimientos
│   │   ├── navigation.py       # Orden, paginación y enlaces de regreso
│   │   ├── services.py         # Reglas y operaciones de negocio
│   │   ├── urls.py             # Rutas de la aplicación
│   │   └── views.py            # Vistas HTTP
│   ├── config/
│   │   ├── settings.py         # Configuración del proyecto
│   │   ├── urls.py             # Rutas raíz y autenticación
│   │   ├── asgi.py
│   │   └── wsgi.py
│   ├── manage.py
│   └── requirements.txt
├── .env.example                # Plantilla de configuración sin secretos
├── .gitignore
└── README.md
```

## Requisitos previos

- Python 3.10 o superior compatible con Django 5.2.
- Git.
- `pip` y `venv` (incluidos habitualmente en las instalaciones de Python).
- SQLite, que utiliza la biblioteca estándar de Python para el entorno local.

Los comandos siguientes están escritos para Linux, WSL2 o macOS. En Windows se pueden adaptar los comandos de activación del entorno virtual.

## Instalación y ejecución

### 1. Clonar el repositorio

```bash
git clone https://github.com/BENMP0902/ot-asset-registry.git
cd ot-asset-registry
```

### 2. Crear y activar el entorno virtual

```bash
python3 -m venv .venv
source .venv/bin/activate
```

En PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Instalar dependencias

```bash
python -m pip install --upgrade pip
pip install -r src/requirements.txt
```

### 4. Configurar variables de entorno

Desde la raíz del repositorio:

```bash
cp .env.example .env
```

Genera una clave secreta propia:

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Edita `.env` y reemplaza `SECRET_KEY` por el valor generado. Para desarrollo local, `DEBUG=True` y `ALLOWED_HOSTS=127.0.0.1,localhost` son los valores de referencia de la plantilla.

### 5. Aplicar migraciones

```bash
python src/manage.py migrate
```

Las migraciones crean las tablas del sistema y los grupos `Administrador` y `Operador`, con sus permisos definidos.

### 6. Crear una cuenta administrativa

```bash
python src/manage.py createsuperuser
```

Inicia el servidor local:

```bash
python src/manage.py runserver
```

Abre la aplicación en [http://127.0.0.1:8000/](http://127.0.0.1:8000/). El panel de administración está disponible en [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/).

### 7. Preparar los datos iniciales

Desde Django Admin, registra los tipos de activo (`AssetType`) y las zonas (`Zone`) que utilizará el escenario. Después, asigna los usuarios a los grupos `Administrador` u `Operador` desde la sección de usuarios y grupos.

El alta operativa de activos debe realizarse desde la aplicación para que se genere, de forma atómica, el movimiento `CHECK_IN` correspondiente.

## Configuración

La aplicación lee `.env` desde la raíz del repositorio. Las variables reconocidas son:

| Variable | Propósito | Valor de desarrollo de referencia |
|---|---|---|
| `SECRET_KEY` | Clave criptográfica de Django | Obligatoria; genera una propia |
| `DEBUG` | Activa o desactiva el modo depuración | `True` |
| `ALLOWED_HOSTS` | Hosts permitidos, separados por comas | `127.0.0.1,localhost` |
| `DATABASE_URL` | URL de conexión de base de datos | Vacía para usar SQLite |

Ejemplo de configuración para PostgreSQL (requiere el adaptador correspondiente):

```dotenv
DATABASE_URL=postgres://usuario:password@localhost:5432/ot_asset_registry
```

**No publiques el archivo `.env`, claves secretas ni credenciales.** La plantilla `.env.example` contiene únicamente nombres de variables y valores ilustrativos.

Para cualquier despliegue real, configura `DEBUG=False`, una `SECRET_KEY` exclusiva, `ALLOWED_HOSTS` restrictivo, HTTPS y credenciales de base de datos protegidas. El servidor `runserver` es exclusivamente para desarrollo.

## Pruebas

El proyecto utiliza el framework de pruebas integrado de Django. Para ejecutar la suite:

```bash
python src/manage.py test assets
```

La [evidencia de SQLite](docs/05-pruebas/resultado-pruebas.txt) registra **106 pruebas ejecutadas correctamente**. La [bitácora de la etapa 3](docs/04-desarrollo/bitacora/2026-12-18-etapa-3.md) recoge la validación con PostgreSQL y Chromium y la comparación de rendimiento. Para repetir la medición opcional con 10.000 activos en la base de pruebas, ejecuta `python src/manage.py test assets.benchmarks`.

La suite cubre, entre otros aspectos:

- Integridad del ledger: inmutabilidad, restricciones de zonas y protección de registros relacionados.
- Reglas de negocio: alta atómica, reubicaciones, bajas con motivo y prevención de movimientos inválidos.
- Autorización: permisos de Administrador y Operador, usuarios inactivos y ledger de solo lectura.
- Vistas y seguridad HTTP: redirección al login, respuestas 403, protección CSRF y escape de contenido para prevenir XSS almacenado.
- Rendimiento de consultas: estado de activos obtenido con una consulta constante, evitando el patrón N+1 en el listado.

El resultado documentado corresponde a la evidencia almacenada en el repositorio; vuelve a ejecutar las pruebas en tu entorno para validar el estado de tu instalación.

## Seguridad y decisiones de diseño

El proyecto incorpora controles de seguridad en distintas capas:

- **Autenticación y sesiones:** utiliza el sistema de autenticación de Django.
- **Control de acceso basado en roles (RBAC):** separa las capacidades de Administrador y Operador mediante grupos y permisos.
- **Defensa en profundidad:** las vistas y los servicios verifican permisos; la capa de servicios constituye la frontera de autorización de las operaciones.
- **Protección CSRF:** los formularios POST están sujetos al middleware CSRF de Django.
- **Consultas parametrizadas:** el acceso a datos se realiza mediante el ORM de Django.
- **Contraseñas:** utiliza los validadores y mecanismos de hash configurados por Django.
- **Integridad transaccional:** el alta del activo y su `CHECK_IN` se ejecutan dentro de una transacción atómica.
- **Trazabilidad:** cada movimiento registra usuario y marca temporal del servidor.
- **Inmutabilidad:** los movimientos no admiten actualización ni eliminación mediante las operaciones normales del modelo y su manager.
- **Gestión de secretos:** la configuración sensible se obtiene de variables de entorno y `.env` no debe versionarse.
- **Concurrencia:** las operaciones que cambian el estado bloquean la fila del activo en bases de datos que soportan `SELECT FOR UPDATE`.

Estos controles reducen riesgos comunes, pero no sustituyen una revisión de seguridad, configuración de producción, monitoreo, copias de seguridad ni pruebas de penetración antes de un despliegue industrial.

## Estado del proyecto y alcance

**Estado: MVP académico en desarrollo.**

El repositorio contiene una aplicación Django funcional para el flujo central de inventario y movimientos, junto con documentación de planeación, requerimientos, diseño y [pruebas](#pruebas).

El alcance actual no debe confundirse con una plataforma OT integral. No se documentan como funcionalidades implementadas la integración con PLC/SCADA, descubrimiento automático de dispositivos, API pública, importación masiva, notificaciones, despliegue productivo automatizado ni alta disponibilidad. Estas capacidades requerirían diseño e implementación adicionales.

La configuración contempla SQLite como opción local y `DATABASE_URL` para parametrizar otro motor; el uso operativo de PostgreSQL requiere completar la instalación de su adaptador y validar el despliegue.

## Documentación

La documentación técnica y académica se organiza por fases del ciclo de vida del software:

| Fase | Contenido |
|---|---|
| [01 — Planeación](docs/01-planeacion/) | Definición del problema y plan del proyecto |
| [02 — Requerimientos](docs/02-requerimientos/) | Requerimientos funcionales y no funcionales |
| [03 — Diseño](docs/03-diseno/) | Casos de uso, diagrama de clases, modelo entidad-relación y arquitectura |
| [04 — Desarrollo](docs/04-desarrollo/) | Planes y bitácoras de implementación |
| [05 — Pruebas](docs/05-pruebas/) | Resultados de ejecución de pruebas |
| [06 — Entrega](docs/06-entrega/) | Espacio reservado para documentación de entrega |

## Autor

**Benjamín Martínez Pérez** — [@BENMP0902](https://github.com/BENMP0902)

Ingeniería en Software · Hybridge Education

---

Este proyecto tiene fines académicos y de aprendizaje en ingeniería de software, desarrollo web, modelado de dominio, control de acceso y trazabilidad de activos OT.
