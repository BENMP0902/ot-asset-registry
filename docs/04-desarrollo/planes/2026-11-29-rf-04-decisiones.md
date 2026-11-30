Decisiones de Ben sobre RF-04 (redactadas con apoyo del mentor)

Alcance: Camino A. Este ciclo cubre solo RF-04: filtros por tipo y zona actual, más avisos por filtros inválidos. Paginación, filtro de última zona conocida y autorización en las lecturas existentes van al backlog como ciclos propios.

Criterios de aceptación: aprobados y ajustados al alcance v3. Viven solo en docs/02-requerimientos/01-requerimientos-rf-rnf.md. Porqué: un requerimiento sin criterios no se puede verificar, y una sola fuente de verdad evita versiones contradictorias.
Filtros inválidos: se ignoran, con respuesta 200 y un aviso de texto fijo que nombra solo el campo. Nunca se renderiza form.errors ni se repite el valor recibido. Un id inexistente da el mismo aviso que cualquier otro valor inválido. Porqué: el operador debe saber por qué ve resultados sin filtrar, y repetir la entrada cruda es un vector de XSS reflejado (CWE-79). Se usa 200 y no 400 porque los filtros GET son navegación de interfaz: un 400 a un enlace guardado degrada la experiencia sin aportar seguridad.
Autorización en assets_with_state y anomaly_report: fuera de este ciclo (backlog). search_assets sí verifica view_asset. Porqué: cambiar esas firmas toca otras vistas y rompe la atomicidad del cambio.
Paginación: backlog, como RNF de rendimiento (CWE-400). Porqué: interactúa con los filtros (query string, tamaño de página, páginas fuera de rango) y merece su propio plan.
Parámetros GET en español: q, estado, tipo, zona. Porqué: estado ya existe, cambiarlo rompe enlaces guardados, y la query string es interfaz visible (RNF-07). Los identificadores de Python siguen en inglés.
Última zona conocida para activos dados de baja: backlog, como posible requerimiento nuevo con parámetro propio. CA-3 (un activo dado de baja nunca aparece al filtrar por zona) no cambia. Porqué: tiene otra semántica y necesita sus propios criterios.
Opciones de los selects de tipo y zona: todo el catálogo, ordenado por código o nombre. Porqué: restringirlas haría que un valor válido pero sin activos se tratara como inválido y disparara un aviso falso. Además, "0 activos" es información útil para auditoría, y así se evitan consultas de agregación.
Combinaciones válidas sin resultados (p. ej. zona=X&estado=baja): lista vacía sin aviso. Porqué: es una consulta válida cuya respuesta es "ninguno". Los avisos son solo para entrada inválida.
Pruebas de vista, solo para responsabilidades HTTP:
Se conservan los valores inválidos, que un filtro inválido no anule a los válidos, la conservación de la selección (verificada con response.context["form"]), el número constante de consultas, el escapado del nombre de zona en el select y que el operador pueda filtrar.
Se conserva un solo smoke test de cableado (filtro por zona vía GET).
Se agrega una prueba de que el aviso aparece sin repetir el valor recibido.
Se eliminan las pruebas de vista que duplican la semántica del servicio (por tipo vía GET y filtros combinados).

Porqué: la semántica ya está probada en la capa de servicios, y duplicarla solo duplica el mantenimiento.

Entero fuera de rango: 99999999999999999999 en las pruebas de valores inválidos de tipo y zona. Si da 500 en SQLite, se acota con validación de rango en el formulario y se reporta. Porqué: la prueba es la verificación, y la contingencia es estrecha y queda probada.
Fases y commits:
Fase 1, refactor sin cambio de comportamiento observable. Primero, pruebas de caracterización que pasan con el código actual. Después, se mueven q y estado a search_assets y AssetFilterForm. La plantilla y las pruebas existentes no se tocan. El aviso de filtro inválido NO entra en esta fase, porque cambiaría el comportamiento actual de estado.
Fase 2, funcionalidad: tipo, zona (zona actual, con alias() sin modificar assets_with_state()) y los avisos.
Commits, todos hechos por Ben y nunca en rojo: fase 1 = test: (caracterización, en verde) + refactor:; fase 2 = feat:, con pruebas e implementación juntas.

Porqué: separar refactor y funcionalidad permite saber cuál de los dos rompió algo, y un commit en rojo rompe git bisect y cualquier CI futuro.

Se conserva del plan v2: pruebas de caracterización, alias(), avisos de texto fijo sin form.errors, y la prueba de 64 bits con contingencia.
