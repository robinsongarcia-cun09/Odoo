# Responsables de almacén — 19.0.1.5.1

Fecha: 03/12/2026. Odoo 19 Enterprise. Base: 19.0.1.5.0.

## Actualización 19.0.1.5.1 — Responsables de almacén por sede (03/12/2026)

- **Ruta:** Asignación de Activos CUN → Configuración → Responsables de almacén. Exclusiva del Administrador de activos CUN; no se requiere un nuevo rol.
- Seleccionar o crear la configuración de la compañía y sede/almacén, elegir uno o varios gestores o administradores CUN activos, internos y autorizados para esa compañía. Guardar. El campo **Correos de destino** muestra el nombre y el correo actual de cada responsable; se obtiene de `res.users` / `res.partner`, no se copia ni se escribe una dirección manual.
- Solo se notifica a responsables explícitos, sin copia automática al administrador y sin búsqueda de gestores de respaldo. Se elimina la duplicación por correo (sin distinguir mayúsculas). Las plantillas de Almacén no pueden añadir CC ni contactos de destino adicionales mediante sus campos de destinatarios.
- Sin un responsable válido (configuración ausente, archivada, vacía, o todos los responsables pierden elegibilidad), **Enviar a almacén** se bloquea y la solicitud permanece en Borrador; **Solicitar devolución** también se bloquea y el expediente permanece Bajo custodia. Con al menos uno válido se notifica a los elegibles. No se cambia el tratamiento de fallos SMTP: se usa cola y chatter, no confirmación de entrega.
- Se conservan los parámetros técnicos en una segunda pestaña; Solicitante y Gestor retienen lectura técnica interna, sin lectura de los campos de destinatarios ni permisos de modificación. La configuración automática de ubicaciones sigue funcionando, pero no reactiva una configuración archivada.
- Se conserva la relación Many2many existente `cun_asset_config_mail_user_rel`; no se cargan destinatarios por defecto. Revisar todas las sedes antes de habilitar el flujo tras actualizar. No se alteran actas, firmas, S3, inventario, compras ni depreciación.

Detalle técnico y validación: `docs/RESPONSABLES_ALMACEN_151.md`.

## Contrato técnico

- Modelo existente `cun.asset.location.config`: clave única compañía/almacén; `notification_user_ids` mantiene la misma tabla relacional. Nuevo `notification_email_summary` calculado, no almacenado, protegido por grupo. No añade columna de correo ni credenciales.
- `_notification_address`: una dirección con formato básico válido; `_is_notification_user_eligible`: activo, interno, compañía permitida, rol Gestor (incluye Administrador por herencia) y correo válido. Se valida al guardar la selección y nuevamente al ejecutar el evento. Si algún usuario pierde elegibilidad, deja de ser destinatario; la vista muestra su condición. La comprobación de formato no garantiza que exista el buzón.
- `_warehouse_notification_users` consulta solo configuración activa de la compañía y almacén; `_require_warehouse_notification_users` bloquea antes de las escrituras de estado de `action_submit` y `action_request_return`.
- `_queue_notification` conserva plantillas nativas, deduplicación por correo, cola y auditoría; en estos dos eventos fuerza `email_to`, vacía `email_cc` y `recipient_ids` para no incorporar destinatarios de plantilla. Otros eventos no cambian.
- ACL de gestor de ubicación pasa de CRUD a lectura; los dos campos de destinatarios tienen `groups` de Administrador CUN y los botones de configuración requieren rol y acceso de escritura. Regla global de compañías sin cambios. La ubicación técnica se sigue resolviendo con `_ensure_for_warehouse` sin reactivar configuraciones archivadas.
- Sin migración destructiva; no se modifican los movimientos ni la documentación firmada existente.

## Matriz de pruebas en Odoo local

| ID | Escenario | Resultado esperado |
|---|---|---|
| 151-01 | Administrador CUN abre Configuración | Lista de almacenes, responsables y correos; pestañas Correos de Almacén y Parámetros técnicos |
| 151-02 | Gestor y Solicitante abren módulo o consultan campos protegidos por RPC | Menú no visible; lectura de destinatarios y cambios de configuración denegados |
| 151-03 | Seleccionar dos gestores activos con correo distinto y enviar | Dos correos en cola únicamente a los seleccionados; estado Pendiente de entrega |
| 151-04 | Administrador no seleccionado y otro gestor no seleccionado | No reciben correo de Almacén |
| 151-05 | Agregar explícitamente al administrador | Recibe correo junto a los seleccionados |
| 151-06 | Sede distinta o compañía distinta | No se usan responsables de otra sede/compañía; selección de usuario ajeno se rechaza |
| 151-07 | Sede sin registro, con registro vacío o archivado | Error claro; permanece Borrador; ningún correo de evento |
| 151-08 | Todos los responsables pierden rol, correo, compañía o se archivan | Bloqueo; si queda uno válido, solo ese recibe |
| 151-09 | Dos usuarios válidos comparten dirección | Un correo por dirección, ignorando mayúsculas |
| 151-10 | Devolución sin responsable válido | Permanece Bajo custodia; no crea movimiento ni correo de evento; configurar y reintentar |
| 151-11 | Cambiar correo del usuario | Vista y próximo envío muestran dirección actual, sin modificar la configuración |
| 151-12 | Falla SMTP tras encolado | Chatter refleja excepción posterior, no se confunde con recepción |
| 151-13 | Custodia histórica o entrega pendiente tras actualización | Continúa operación existente; no se reinicia ni se altera el acta o traslado |
| 151-14 | Configuración archivada y preparación técnica de una entrega ya enviada | Sigue archivada; no se crea un duplicado ni se reactiva el correo |

Pruebas automatizadas incorporadas a `tests/test_asset_assignment.py`. Ejecutar en base aislada usando `--test-enable --test-tags /cun_erp_asset_assignment --stop-after-init` con el addon actualizado (`-u cun_erp_asset_assignment`) y el archivo de configuración de la instancia. Evitar correo real durante la suite: los casos nuevos interceptan `mail.template.send_mail` cuando verifican la selección. El entorno de edición no cuenta con Odoo Enterprise ni SMTP CUN; los resultados funcionales de la matriz permanecen pendientes.
