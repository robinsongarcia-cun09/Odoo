## 19.0.1.7.6
- Verificados campos de ayuda contextual y presencia de iconos de interrogación en las vistas de los asistentes. Prueba ORM incluida, no ejecutada.
- AST de 33 archivos Python, 23 XML parseados, 2 CSV consistentes y manifiesto con rutas existentes: correcto.
- `node tests/dashboard_logic_test.mjs`: correcto (5 grupos de comprobaciones).
- Regresión ORM actualizada: apertura por `res_id` con referencias persistidas, gestor y administrador, solicitante RR. HH. distinto del colaborador y comprobaciones de acceso. No ejecutada por falta de Odoo Enterprise; requiere prueba local.

## 19.0.1.7.5
- 33 Python analizados con AST, 23 XML parseados, 2 CSV consistentes y manifiesto comprobado.
- `node tests/dashboard_logic_test.mjs` correcto, incluida agrupación visual de devoluciones pendientes por asignación original.
- Pruebas ORM de recepción por equipo, condición y traslado añadidas: pendientes de ejecutar en Odoo 19 Enterprise. No se declara instalación real verificada.

## 19.0.1.7.4 — Sede de origen y selección de bienes (07/12/2026)

- Al cambiar la sede de origen en borrador se limpian los bienes anteriores y se actualizan la ubicación y los dominios de productos/series. No se reemplazan series automáticamente. La selección válida recibida desde el Panel se conserva.
- Se valida en servidor la pertenencia de las series al almacén; el solicitante puede retirar líneas únicamente de su borrador, sin permisos adicionales de Inventario. Se mantiene la ubicación compartida de destino independiente del origen.
- Sin cambios en estados, actas, devoluciones, inventario físico ni expedientes históricos. Pruebas ORM añadidas, pendientes de ejecución en Odoo Enterprise. Ver `docs/SEDE_ORIGEN_SOLICITUD_174.md`.

## 19.0.1.7.3 — Ubicaciones por sede y devoluciones vinculadas (07/12/2026)

- Filtra ubicaciones de configuración por raíz de existencias de la sede, limpia incompatibilidades y conserva la asignación entre sedes.
- Desactiva Almacén y Custodia como menús principales, sin borrar acciones; Registro patrimonial y Carga inicial quedan en Solicitudes. Solicitudes pendientes y panel conservan sus dominios.
- La devolución vuelve a la entrega original y aparece en su sección de devoluciones vinculadas, con referencia por línea y navegación bidireccional. El expediente técnico conserva su identificador, movimientos y acta. Se identifican las devoluciones en los listados y se evita confundirlas con nuevas asignaciones.
- Estado físico recibido visible en Datos de devolución, editable por Almacén; Preparar devolución solo aparece al elegir condición. Mensaje de servidor aclarado y barra de estados de devolución. No se alteran custodias existentes, firmas ni actas.
- Pruebas ORM actualizadas/no ejecutadas sin Odoo Enterprise. Consultar `docs/DEVOLUCIONES_VINCULADAS_173.md`.

## 19.0.1.7.0 — Solicitud unificada (07/12/2026)

- Botón de cabecera y confirmación «Solicitud»; elimina botones de cambio por fila. Motivo «Cambio de custodia» disponible en ambos tipos, con observaciones obligatorias y selección de uno o varios bienes.
- Ruta provisional explícita: devolución documentada y nueva asignación con acta de entrega. No hay todavía expediente directo con acta única de cambio de custodia. No se modifica automáticamente el custodio ni se simulan movimientos. La nueva asignación debe tramitarse tras cerrar la devolución.
- Se deshabilitan las operaciones antiguas de cambio directo sin acta, incluyendo RPC. Las propuestas anteriores permanecen; Almacén autorizado puede cancelarlas desde la cabecera si existen. Las custodias y actas históricas no se modifican.
- Conserva mejoras 1.6.9 de selectores y carga inicial. La recepción parcial/rechazo antes de firmar continúa pendiente. Sin cambios de ACL ni nuevos menús.
- Prueba local: abrir expediente asignado, comprobar botón único, elegir Cambio de custodia, seleccionar bienes y observaciones; verificar motivo en expediente de devolución y acta, custodia original hasta finalizar y demás líneas intactas. Pruebas ORM añadidas/no ejecutadas fuera de Odoo.

## 19.0.1.6.7 — Actas del solicitante

- 31 Python compilados; 21 XML parseados; 2 CSV leídos; manifiesto y referencias de datos comprobados.
- 8 comprobaciones aisladas de la lógica de autorización/evidencia para entrega y devolución superadas; pruebas independientes Node del panel superadas.
- Dos nuevas pruebas ORM de regresión, incluida firma final real del solicitante en el asistente de entrega y devolución con movimientos nativos (QWeb/S3 simulados), y rechazo de acceso a expediente ajeno. No ejecutadas sin Odoo Enterprise.
- Sin cambios de seguridad CSV/XML, controladores HTTP, reportes, correo, activos estáticos ni migraciones. Documentos Word anteriores conservados.
- Pendiente: actualización real de Odoo, ruta HTTP, render QWeb, S3 y SMTP con solicitante de permisos mínimos.

## 19.0.1.6.6 — Envío inmediato

- 31 Python compilados, 21 XML parseados, 2 CSV leídos; manifiesto y referencias de datos comprobados.
- Pruebas Node del panel superadas. Comprobación aislada del método de selección de correos (excluye otros expedientes, enviados, errores y registros sin evento); tres rutas de envío verificadas por AST.
- Se añadieron dos pruebas ORM de regresión; pendientes de ejecutar con Odoo Enterprise. No se envió correo real. Documentos Word existentes conservados.

# Validación estática v19.0.1.3.3

Realizado el 2026-11-13 con el addon en el contenedor de construcción.

- 14 archivos Python analizados por AST/compilación.
- 11 archivos XML parseados correctamente.
- 68 identificadores técnicos declarados en XML; las referencias de menú a acciones locales están presentes.
- Revisión de existencia de campos usados en vistas propias de `cun.asset.assignment`, `cun.asset.assignment.line`, `cun.asset.initial.import`, `cun.asset.initial.import.line` y otros modelos CUN: **sin faltantes detectados**.
- 23 métodos de pruebas funcionales definidos (no ejecutados, requieren Odoo 19).
- Manifiesto con versión `19.0.1.3.2`, logo y documento técnico dentro del addon.
- Documento técnico Word renderizado y revisado en dos páginas.
- Verificación de integridad del ZIP.

**No se ejecutaron el cargador/registro real de Odoo, vistas completas, pruebas transaccionales en PostgreSQL, la generación QWeb, la conexión S3 ni firmas en la instancia localhost del usuario.** No se garantiza actualización sin errores hasta completar la prueba local y revisar logs.

### Cambios de 19.0.1.3.2
Nueva vista transitoria de rechazo, modelo ORM y ACL. Requiere actualizar módulo desde Aplicaciones. Las comprobaciones estáticas **no** equivalen a ejecución de Odoo, por lo que se incluye prueba manual de regresión.

## 19.0.1.3.3 — Control de UX
- Revisión de XML de asistentes y formularios sin alertas decorativas.
- Estilos CSS aislados a los asistentes CUN registrados en `web.assets_backend`.
- Prueba de regresión de XML añadida.
- Verificar visualmente en Odoo local la maquetación definitiva.

## Validación de la corrección 19.0.1.3.4
- Confirmado en el modelo oficial `addons/stock/models/stock_move.py` de Odoo 19: `name` no es un campo; se mantienen `product_id`, `product_uom_qty`, `product_uom`, `location_id` y `location_dest_id`.
- Se eliminó `name` únicamente del diccionario de creación de `stock.move` en `models/asset_assignment.py`.
- Se agregó `test_preparing_delivery_creates_native_odoo19_stock_move` como regresión para ejecutar en el entorno real.
- No se han ejecutado pruebas ORM en el servidor Windows del usuario; se requiere validación manual posterior a la actualización.


## Revisión estática 19.0.1.3.7 (18/11/2026)
- Etiquetas explícitas `<label for="acceptance">` y `<label for="witnessed_presence">` asociadas a los campos booleanos del asistente.
- El formulario contiene pasos 1/2/3, mantiene `pdf_viewer`, conserva `widget="signature"` y un solo botón de confirmación.
- `requires_witness` es calculado por usuario y rol; el servidor mantiene las verificaciones previas de aceptación, testigo y firma válida.
- Sintaxis Python/XML e integridad ZIP comprobadas; ejecución en Odoo 19 local pendiente.


## Validación estática 19.0.1.3.12 (18/11/2026)

- `ir.ui.menu` de Odoo 19 define `group_ids`; el XML de menú ya no utiliza el campo inválido `groups_id`.
- La actualización deja el menú raíz restringido al grupo Solicitante; Gestor y Administrador lo heredan a través de `implied_ids`.
- Regresión Odoo incluida en `tests/test_asset_assignment.py` con `root.group_ids` y comprobación del XML.
- Todos los archivos Python compilados y XML parseados sin error.
- **No ejecutada** la actualización del registro Odoo 19 ni la prueba funcional de roles en el servidor del usuario.

## 19.0.1.3.13 — Alcance de verificación

- Inspección de referencias a seis plantillas `mail.template` y eventos en métodos de negocio.
- Comprobación de destinatarios dinámicos vía `res.users.group_ids`, empresa, estado activo y correo válido.
- Revisión estática de XML, Python, botones sin numeración y ZIP.
- Pruebas en `tests/test_asset_assignment.py` incorporadas, **no ejecutadas** sin servidor Odoo 19.
- Entrega real de correos requiere validación SMTP y cron de cola en entorno de pruebas.


## Versión 19.0.1.3.14 — Trazabilidad en chatter

- Código fuente analizado por `ast.parse` (sin dependencias externas simuladas).
- XML verificados por parser `lxml.etree`.
- Referencia nueva `models/mail_mail.py` incluida en `models/__init__.py`.
- No se añadió modelo de auditoría paralelo ni SQL para insertar mensajes.
- Documento técnico `.docx` renderizado y comprobado visualmente.
- No se ejecutaron Odoo ni el cron SMTP; se requiere prueba funcional local.

## Validación 19.0.1.4.0 — Panel de activos

- Parser Python: 20 archivos `*.py` sin errores sintácticos.
- Parser XML: 16 archivos `*.xml` válidos, incluido template Owl.
- `node --check` de `static/src/dashboard/asset_dashboard.js`: correcto.
- Entradas de `__manifest__.py` y referencias de recursos estáticos: presentes.
- Acción cliente y menú `Panel de activos`: referencias definidas en `cun_asset_menus.xml`.
- Restricción al enviar nuevas solicitudes: `tracking == 'serial'`, cantidad 1 por línea, reserva nativa para serial real.
- Documento Word actualizado y renderizado visualmente (12 páginas).
- **Pendiente de validación en Odoo real**: compilación de web.assets_backend, acceso por roles, rendimiento con inventario real, selección de lotes en transferencia y flujo completo de firmas/S3.

## Validación de la corrección 19.0.1.4.1

- Eliminados constructores globales JavaScript de expresiones de plantilla XML Owl, incluida la llamada problemática `String(c.id)`.
- Añadido `companyOptions` en el componente JavaScript para convertir IDs de compañía a valores de texto.
- Acción cliente configurada en menú raíz y primer submenú de la aplicación.
- `node --check` de JavaScript y validación de XML/Python.
- Pruebas de regresión incluidas en `tests/test_asset_assignment.py` (requieren ejecución bajo Odoo).
- No ejecutadas pruebas de navegador ni la actualización en servidor Odoo 19 del usuario.


## Validación v19.0.1.4.2 (2026-11-20)

- Compilación de 20 Python completada (sin ejecutar entorno Odoo).
- 16 XML parseados con lxml; campos referenciados en formulario de solicitud y líneas comparados con declaraciones ORM, sin faltantes.
- JavaScript del dashboard validado con `node --check`.
- 37 entradas ACL con IDs únicos; nuevas entradas de solo lectura para lotes/series, almacenes y ubicaciones para el grupo CUN.
- Documento técnico Word actualizado y renderizado para inspección.
- Confirmado uso de `stock.move.lot_ids` como campo nativo Odoo 19 consultando el código oficial.
- Prueba funcional **pendiente**: actualizar módulo en base local, crear solicitud desde una serie del dashboard, comprobar que se mantengan ubicación y serie y verificar reserva real del traslado.
- No se realizaron cambios sobre PostgreSQL, ni instalaciones de Odoo, ni generación de existencias/series.

## Validación 19.0.1.4.3 — Firma pública
- Compilación sintáctica Python: correcta.
- XML bien formado: correcto.
- JavaScript del portal: comprobado con Node (si disponible).
- Estructura ZIP y documentación: verificadas.
- Sin validación funcional contra Odoo 19 real, SMTP ni S3 por ausencia de acceso al servidor local. **No interpretar las comprobaciones estáticas como prueba de integración exitosa.**

## 19.0.1.4.4 — Hotfix de arranque

- Se elimina la columna personalizada `ir.attachment.cun_asset_mail_copy`.
- Se usa `ir.attachment.description` (campo nativo) y se comprueba el modelo y el registro del adjunto antes de liberarlo.
- Debe actualizarse el módulo desde consola cuando la UI presenta HTTP 500 por esquema desincronizado. **No se ha ejecutado la migración en la base local del usuario.**
- Se añadió prueba de regresión para verificar que esta extensión no declare un campo persistente global de adjuntos.

## Verificación realizada para 19.0.1.4.6 (20/11/2026)

- `ast.parse` sin errores sobre los 25 archivos Python.
- XML analizado correctamente con `lxml` para los 17 archivos del addon.
- `node --check` sin errores sobre el JavaScript del dashboard.
- Validación de la vista de solicitudes: una sola pestaña `Actas e historial`, sin los dos smartbuttons de PDF, con `Traslados de Inventario` y el botón por línea `Ver acta`.
- Validación de la plantilla Owl: sin botón global de creación, sin filtro Condición física, sin columnas Estado/condición ni Motivos, tres indicadores y un solo botón Cerrar.
- CSV de seguridad: 42 entradas, sin IDs duplicados.
- Documento técnico Word renderizado y última página revisada visualmente.
- **No** equivale a la ejecución de las pruebas `odoo.tests.TransactionCase`, ni a una actualización real en `localhost:1869`. Se debe validar la vista SQL de actas, el botón del picking y las reglas de seguridad en la base de pruebas.

## Verificación estática 19.0.1.4.7 (23/11/2026)

- `ast.parse` de 25 archivos Python: correcto.
- Análisis XML con `lxml` de 17 archivos: correcto.
- `node --check` de 2 JavaScript: correcto.
- Vista especializada de **Equipos entregados a colaboradores** y acción asociada: referencia XML presente, etiqueta **Colaborador que recibió**.
- Lista general de solicitudes: **Colaborador que recibirá el activo**, y títulos **Compañía**, **Estado**, **Fecha de solicitud**, **Fecha de entrega**.
- Eliminada la palabra «trabajador» de las vistas XML y de los modelos de correo propios del addon.
- Word de continuidad actualizado, renderizado y comprobado visualmente (16 páginas).
- **Pendiente:** actualizar el módulo sobre la base local del usuario, confirmar el acceso a las vistas y ejecutar pruebas `odoo.tests`.
- **Sin cambios en PostgreSQL**, códigos de serie, transferencias, reglas de negocio, S3 ni firma del portal.

## Verificación 19.0.1.4.9 — Serie autocompletada

Revisar compilación Python, parseo XML de vistas y dashboard, sintaxis de JavaScript, referencias de campos y métodos, integridad ZIP y pruebas de regresión de creación/cambio de producto. La prueba funcional en `entrepite19_pruebas` queda pendiente: el contenedor de generación no contiene el servidor ni la base de Odoo del usuario. No declarar ejecución de TransactionCase hasta correrla en Odoo.


## 19.0.1.5.1 — 03/12/2026

- Compilación de 26 archivos Python, parseo de 18 XML y consistencia de 2 CSV: correctos.
- Manifiesto y rutas de recursos: correctos.
- Inspección estática de ACL de gestor, seguridad por campo, pestañas y orden de validación antes del cambio de estado: correcta.
- Pruebas ORM añadidas/adaptadas, pendientes de ejecución en Odoo 19 Enterprise local. No se ejecutó SMTP, PostgreSQL, S3 ni flujos de inventario.

## 19.0.1.5.2 — 03/12/2026

- Python: 27 archivos analizados con AST, sin errores de sintaxis.
- XML: 19 archivos analizados con lxml, sin errores de estructura XML.
- CSV: 2 archivos comprobados, columnas consistentes.
- JavaScript: 3 archivos con `node --check` en modo módulo; 1 archivo de prueba independiente ejecutado.
- `node tests/dashboard_logic_test.mjs`: correcto (más de 15 aserciones de KPI, filtros, caché, sedes y selección de series).
- Manifest: versión 19.0.1.5.2; todos los archivos de datos/assets declarados presentes.
- Word: 20 páginas renderizadas; comparación de páginas históricas sin cambios visuales fuera de la versión y pie; apéndice nuevo revisado.
- Comparación contra ZIP 19.0.1.5.1: ningún archivo original eliminado; cinco archivos nuevos (migración, widget JS/XML, prueba Node, documento MD). Los cambios de seguridad/roles preexistentes se conservan.
- No se dispone del runtime Odoo Enterprise en el entorno de edición. La suite `TransactionCase`, render QWeb real de correos, navegador OWL/PDF, SMTP, S3 y tiempos de respuesta no se han ejecutado. La versión es candidata, no certificada para producción.

## 19.0.1.6.4 — Consulta de solicitudes desde la ficha del bien (07/12/2026)

- Mostrar «Ver solicitud» y su consecutivo en la ficha del bien cuando hay un expediente activo vinculado y legible, incluidos los borradores.
- Resolver los expedientes legibles por búsqueda ORM sin sudo, respetando reglas de acceso y compañías. Un tercero no recibe ID, nombre ni enlace de una solicitud ajena.
- Conservar compromiso de la serie, KPI de pendientes (sin borradores), permisos de Ver producto y flujo existente. Sin cambios de esquema ni migración de datos.
- Pruebas de navegación Node superadas; pruebas ORM de regresión incorporadas, pendientes en Odoo local.

Validación local: abrir un borrador propio desde Panel → Consultar → Ver solicitud; repetir como otro solicitante, gestor y administrador. Comprobar que no se habilita Crear solicitud para una serie comprometida y que los borradores no cuentan como solicitudes pendientes.


## 19.0.1.7.7
- AST Python: 33 archivos; XML: 23 archivos; CSV: 2 archivos con estructura válida.
- `node tests/dashboard_logic_test.mjs`: superado.
- Pruebas ORM de origen real, sede receptora alternativa, retorno sin duplicar movimiento, serie ausente, protección RPC y ausencia de cuadros azules: añadidas, no ejecutadas sin Odoo Enterprise.
- Sin modificaciones a base de datos, archivos Word ni PDF definitivos.
