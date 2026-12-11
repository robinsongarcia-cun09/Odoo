# Versión 19.0.1.5.2 — Correos institucionales, rendimiento y solicitudes pendientes

**Fecha:** 3 de diciembre de 2026. **Base:** 19.0.1.5.1. **Plataforma:** Odoo 19 Enterprise. **Estado:** candidata a validación local.

## 1. Decisiones funcionales aprobadas

- Reutilizar identidad gráfica y correo nativos de Odoo; no crear menú, campos ni parámetros adicionales de SMTP, logo, colores o remitente.
- Conservar responsables por sede, autorización exclusiva de administrador y bloqueo de envío sin destinatario válido.
- Abrir la ficha del colaborador desde el campo relacional, bajo permisos nativos de Empleados.
- Sustituir «En revisión» por «Solicitudes pendientes» y ajustar filtros. Reparación/daño permanece como condición física y filtro.
- Reducir trabajo antes de abrir modales; conservar la revisión, firmas, S3, integridad SHA-256, reglas de compañía y trazabilidad.

## 2. Correo institucional: implementación

Las siete plantillas originales (`data/cun_asset_mail_templates.xml`) conservan sus XML IDs y usan `mail.mail_notification_light`. Este diseño nativo de Odoo 19 incorpora el logo de la compañía (cuando no es el logo de ejemplo), su nombre, datos de contacto y pie. Los botones y encabezados usan `res.company.email_secondary_color` y `email_primary_color`, con los valores de reserva del propio diseño nativo. Los correos de envío a almacén y devolución incluyen tabla de bienes. Las dos modalidades del correo portal (invitación de firma y copia de acta definitiva) reciben el mismo diseño nativo mediante `mail.template.send_mail`, aun cuando el contenido dinámico se construye en Python.

El remitente de plantilla se obtiene de `object.company_id.partner_id.email_formatted`. Si no está informado, Odoo aplica su lógica nativa de correo saliente. No se garantiza una dirección institucional si la compañía/servidor nativo no tiene una dirección autorizada; la infraestructura SMTP de Odoo puede reescribir el From. Los destinatarios siguen siendo los del flujo existente: responsables configurados para almacén, solicitante para avisos internos y colaborador para invitaciones/copia final. No se agrega al administrador automáticamente.

### Migración

`migrations/19.0.1.5.2/pre-migrate.py` libera el indicador `noupdate` de los siete XML IDs de correo del módulo para que se apliquen los nuevos cuerpos en una base instalada. El archivo XML pasa a `noupdate="0"`. Los cambios manuales anteriores en esos siete diseños se reemplazan al actualizar (hacer copia de seguridad si existen); ninguna plantilla ajena ni servidor SMTP se modifica. No reenviar correos antiguos de manera automática. Las plantillas conservan la cola nativa y los marcadores de auditoría.

### Dependencias nativas comprobadas en el código fuente Odoo 19

- Layout: https://github.com/odoo/odoo/blob/19.0/addons/mail/data/mail_templates_email_layouts.xml
- API de `mail.template`: https://github.com/odoo/odoo/blob/19.0/addons/mail/models/mail_template.py
- Compañía: https://github.com/odoo/odoo/blob/19.0/odoo/addons/base/models/res_company.py

El logo del correo utiliza la URL nativa `/logo.png?company=<id>` y debe ser accesible por el cliente de correo (dominio/base URL alcanzable y carga de imágenes remotas habilitada). En localhost solo se comprueba el diseño desde el navegador de pruebas; un receptor externo no puede descargar recursos de localhost.

## 3. Modales y rendimiento

Antes, la vista solicitaba `preview_pdf`, campo calculado que renderizaba QWeb o descargaba S3 y convertía el PDF a Base64 durante la lectura del formulario. Ahora la vista solicita `preview_url` (Char), y el widget OWL `cun_asset_pdf` muestra el documento dentro del modal mediante una petición HTTP independiente. No se requiere abrir pestaña ni crear adjuntos de actas preliminares. Los campos binarios anteriores se conservan para compatibilidad, pero no se incluyen en las vistas nuevas.

```mermaid
flowchart TD
    A[Abrir modal de firma o consulta] --> B[Leer URL ligera]
    B --> C[Mostrar formulario]
    C --> D[Solicitar PDF por HTTP con sesión]
    D --> E{Permisos y estado válidos}
    E -->|No| F[Rechazar acceso]
    E -->|Sí| G[Render QWeb o descarga S3]
    G --> H[PDF binario dentro del modal]
    H --> I[Confirmación de lectura y firma]
```

La ruta `/cun/activos/acta/<assignment_id>/<phase>/<kind>` exige sesión de usuario CUN, lectura efectiva del expediente, fase y tipo válidos. Reutiliza `_acta_pdf_bytes_for_inline_view`, incluyendo verificación de traslado y SHA-256 para documentos definitivos. Respuestas privadas sin caché persistente, mismo origen, sin referencias externas ni token. El PDF se carga de nuevo cuando se abre la vista: no se introduce caché de documentos firmados/preliminares para evitar contenido desactualizado o persistencia de datos personales. La aceptación de lectura, firma y testigo siguen siendo obligatorias según la lógica anterior; abrir el visor no demuestra por sí mismo la lectura humana. Los tiempos reales de PDF y S3 aún dependen de Odoo, red y AWS. El visor usa soporte PDF del navegador; comprobar Chrome/Edge institucionales.

Los campos de opciones de almacén, producto y serie se calculan solo en borrador. La selección de series usa un recordset con prefetch de nombres. El panel OWL se monta antes de consultar datos y reutiliza resultados derivados (filtros, ordenación, resumen, KPI y sedes) por revisión de datos/filtros; cambiar página o abrir ficha no recalcula toda la colección. La disponibilidad sigue verificándose al enviar y preparar; no se modifica ningún quant. También se excluyen series deterioradas o en reparación de selección y entrega nueva; no se bloquea la devolución por esta condición.

## 4. Solicitudes pendientes y filtros

Estados: `submitted`, `approved`, `preparing`, `awaiting_signature`, `return_requested`, `return_transfer`, `return_signature`. Borrador, asignado, devuelto, rechazado y cancelado no cuentan; el borrador sí compromete la serie. El contador consulta expedientes con las reglas de acceso del usuario, no depende del número de quants ni de líneas. El gestor ve las solicitudes de compañías autorizadas, el solicitante solo las propias. El clic abre la lista de los IDs filtrados y conserva el dominio de estados pendientes. También se reactiva el menú Solicitudes → Solicitudes pendientes y se agregan filtros nativos de entrega/devolución pendientes.

El filtro sede emplea ID de almacén (no el nombre), compatible con sedes homónimas y multicompañía. Cambiar compañía/sede limpia filtros dependientes. «Limpiar filtros» vuelve a la compañía activa. Los selectores muestran el valor real seleccionado; disponibilidad y botón «Solo disponibles» no se contradicen. Los filtros generales del KPI incluyen sede, compañía, búsqueda por referencia de solicitud/colaborador/bien, categoría y ubicación. Los filtros patrimoniales de estado y disponibilidad se aplican a bienes vinculados; si no existen quants, una solicitud sigue apareciendo en el KPI con filtros generales, no con filtros patrimoniales incompatibles. El resumen por sede selecciona una serie disponible de los resultados filtrados de la compañía y almacén exactos.

El inventario mantiene el límite anterior de visualización de quants; el número de expedientes pendientes sin filtro patrimonial se consulta independientemente de dicho límite. Los cálculos son una fotografía al cargar el panel; reabrir o actualizar la página para reflejar cambios de otros usuarios.

## 5. Navegación y seguridad

En el formulario se retira únicamente `no_open` de `employee_id` y se conserva `no_create`. La ficha nativa disponible depende de los permisos HR del usuario (pública/privada). No se amplían ACL de empleados ni se elevan privilegios para abrir la ficha. La configuración por almacén de 19.0.1.5.1 se conserva.

## 6. Validación manual requerida en Odoo local

| Caso | Acción | Resultado esperado |
|---|---|---|
| 01 | Actualizar 19.0.1.5.1 sin desinstalar | Versión 19.0.1.5.2; datos y responsables conservados |
| 02 | Enviar solicitud con dos responsables y admin no seleccionado | Dos destinatarios únicos, sin copia al administrador |
| 03 | Enviar devolución sin responsables | Bloqueo y estado sin modificar |
| 04 | Ver correo recibido y revisar cola | Logo real, colores de correo nativos, nombre, bienes, remitente autorizado |
| 05 | Cambiar colores en configuración nativa de compañía, crear notificación nueva | Nuevos correos reflejan identidad modificada |
| 06 | Firma externa y copia firmada | Mismo diseño; enlace seguro válido; PDF final exacto |
| 07 | Abrir firma de entrega/devolución (herramientas de red) | Formulario sin Base64, petición PDF separada, firma requiere aceptación |
| 08 | Consultar acta definitiva y revisar SHA-256 | S3 íntegro; sin nueva pestaña ni copia preliminar |
| 09 | Consultar ruta PDF sin permiso o con fase inválida | Acceso denegado; no se entrega contenido |
| 10 | Abrir colaborador desde expediente con solicitante y gestor | Ficha nativa permitida por permisos, sin acceso adicional a datos privados |
| 11 | Una solicitud con varias líneas y otra sin quant | Se cuentan expedientes una sola vez; clic y lista coinciden |
| 12 | Filtrar sede, compañía, búsqueda, estado y disponibilidad | Resultados coherentes; reset y paginación correctos |
| 13 | Probar serie deteriorada, disponible en Inventario | No se ofrece ni se permite nueva asignación; devolución sí procede |
| 14 | Comparar tiempos antes/después en pestaña Network | Medir por separado RPC del modal, HTTP PDF y render del panel |
| 15 | Confirmar dos firmas, finalización y devolución | Movimientos nativos, actas y S3 conservados |

Pruebas automatizadas Odoo actualizadas en `tests/test_asset_assignment.py`. Pruebas de lógica del panel sin Odoo: `node tests/dashboard_logic_test.mjs`. La instalación Enterprise, ejecución de la suite ORM, navegación real, SMTP y mediciones de rendimiento quedan pendientes del ambiente local.
