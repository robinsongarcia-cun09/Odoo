# Arquitectura técnica vigente

## Dependencias y distribución

Odoo 19 Enterprise. `__manifest__.py`: base, mail, hr_maintenance, stock, purchase_stock, account_asset y cun_erp_provider_management. Versión de referencia 19.0.1.8.2. No duplicar servicios nativos.

```mermaid
flowchart LR
 UI[Panel OWL / formularios] --> A[cun.asset.assignment]
 A --> L[cun.asset.assignment.line]
 A --> C[cun.asset.location.config]
 A --> E[cun.asset.environment]
 L --> ST[stock.lot / stock.quant / stock.move]
 A --> P[stock.picking]
 L --> R[cun.asset.registry]
 R --> M[hr.employee / maintenance.equipment]
 R -. vínculo .-> AC[account.asset]
 A --> H[Actas QWeb / historial]
 H --> S[AWS S3 de Compras CUN]
 A --> MAIL[mail.mail / Chatter]
 I[carga histórica] --> R
```

| Modelo / archivo | Responsabilidad |
|---|---|
| `cun.asset.assignment` / `models/asset_assignment.py` | Expediente, receptor, estados, almacenes, validación de series, transferencias, decisiones de recepción, firmas, notificaciones y cierre. |
| `cun.asset.assignment.line` / `models/asset_assignment_line.py` | Serie por unidad, reserva lógica, estado de recepción, registro patrimonial, devoluciones vinculadas y relación con empleado/equipo. Extiende hr.employee y maintenance.equipment. |
| `cun.asset.assignment` / `models/asset_return_closure.py` | Extensión: estado visible de retorno, firma en cabecera, no devolución y paz y salvo. |
| `cun.asset.registry` / `models/asset_registry.py` | Identidad patrimonial, producto/serie, custodia, estado físico, ubicación, referencias históricas y vínculo contable. |
| `cun.asset.location.config` / `models/location_config.py` | Compañía/almacén únicos, ubicaciones técnicas de origen y custodia, `notification_user_ids` y correos calculados. |
| `cun.asset.environment` / `models/asset_environment.py` | Ubicación compartida, código, sede, ubicación interna, alias/compatibilidad. Los tipos, responsables de ambiente, reglas de detección y candidatos heredados no forman parte del flujo normal visible. |
| `cun.asset.initial.import` y `.line` / `models/initial_import.py` | Validar, previsualizar y confirmar importación histórica sin ajustar stock. |
| `cun.asset.acta.history` / `models/asset_acta_history.py` | Historial de documentos por expediente/serie. |
| `cun.asset.portal.invitation` / `models/asset_portal_invitation.py` | Token privado de firma individual y vigencia. |
| `cun.asset.dashboard` / `models/asset_dashboard.py` | `get_data()`: disponibilidad, expedientes pendientes, datos funcionales y enlaces autorizados. |
| Extensiones `stock.picking`, `stock.move`, `account.asset`, `product.*`, `mail.mail` | Vínculos nativos, protección de movimientos y trazabilidad de correo. |

Los asistentes `wizard/asset_receipt_wizard.py`, `asset_return_change_wizard.py`, `asset_return_receive_wizard.py`, `asset_signature_wizard.py`, `asset_nonreturn_wizard.py`, `asset_document_preview_wizard.py`, `asset_rejection_wizard.py` y `asset_account_link_wizard.py` concentran acciones específicas. Las vistas están en `views/`, reportes en `reports/`, plantillas en `data/`, JS/XML/CSS en `static/src/`. Migraciones existentes deben preservarse; no eliminar modelos técnicos o cambiar IDs externos por una limpieza de UI.

## Estados y consistencia

Estados técnicos activos: `draft`, `submitted`, `approved`, `preparing`, `awaiting_signature`, `assigned`, `return_requested`, `return_transfer`, `return_signature`. Pendientes: los de envío, aprobación/preparación, firma y devolución (sin borradores ni custodia estable). `return_parent_id` / `return_child_ids` relacionan la entrega original con operaciones de retorno; la devolución parcial no cierra otros bienes. `change_target_type` y `custody_change_from_id` enlazan sucesores de custodia. `receipt_status` de línea distingue `accepted`, `reject_pending`, `rejected`; el retorno de rechazados debe estar regularizado antes de liberar. Mantener el estado técnico y el estado mostrado separados (`return_flow_stage`, calculado no almacenado). Sin devoluciones abiertas, devuelve False para una asignación aún activa y la vista usa el estado técnico `assigned` (Bajo custodia); para `returned` devuelve `done`. Una devolución histórica cerrada no sustituye el estado actual.

Puntos de entrada para mantenimiento: `action_submit`, `action_prepare_delivery`, `action_confirm_delivery`, `action_open_receipt_wizard`, `action_prepare_receipt_rejection`, `action_confirm_receipt_rejection`, `action_open_return_wizard`, `action_receive_return`, `action_prepare_return`, `action_confirm_return`, `_finish_signature`, `action_prepare_custody_successor`. Cierre tecnológico: `action_open_nonreturn`, `_record_nonreturn`, `_clearance_blockers`, `action_issue_technology_clearance`.

- Verificar compañía, sede, ubicación, disponibilidad y producto/serie exactos en servidor, incluso si la UI ya filtra. Bloqueos transaccionales y validación de reservas evitan doble compromiso/firmas. No confiar en valores RPC de campos técnicos. En borrador se pueden retirar líneas autorizadas; no cambiar sede ni series arbitrariamente después del envío.
- Stock disponible se obtiene de quants/series nativos; sin ambiente individual se conserva la ubicación técnica de custodia. En ambos tipos, si se elige ambiente, el destino físico es su ubicación interna y sede, guardadas en `custody_location_id` y `destination_warehouse_id`. El registro patrimonial conserva `environment_id` sin sustituir al empleado individual; el panel muestra ubicación de quant y ambiente autorizado. Dominio del catálogo: dominio `usage=internal` y `child_of warehouse.view_location_id`, compañía compatible; onchange y validación de servidor verifican esa jerarquía. El origen de bienes disponibles conserva sus restricciones sobre `lot_stock_id`. En retorno buscar origen real de una unidad interna inequívoca, libre de reserva ajena y propietario tercero. Reutilizar movimientos existentes, no duplicarlos. Una operación técnica con orígenes físicos mixtos se bloquea: conciliar o separar devoluciones. Si no hay serie real no inventar existencias. Custodias históricas sin movimiento anterior requieren conciliación nativa.
- El asistente de recepción de devolución se crea con sus líneas y `assignment_line_id` en servidor y se abre por `res_id`; no depender de que el navegador guarde campos readonly. `force_save` preserva referencias necesarias. Exigir verificación física y estado por equipo.

## Seguridad y panel

Grupos: `group_cun_asset_user`, `group_cun_asset_manager`, `group_cun_asset_admin`, bajo privilegio del módulo; herencia progresiva. `security/cun_asset_groups.xml`, `ir.model.access.csv`, `cun_asset_rules.xml` son fuentes de verdad. Reglas de compañía y solicitudes propias/receptor autorizado. No otorgar acceso general a `stock.picking` para poder firmar o ver PDF. Comprobar acceso al expediente y fase primero, elevar internamente solo lecturas/acciones técnicas acotadas; conservar identidad real del firmante y revalidar cada método público.

Dashboard OWL (`static/src/dashboard/asset_dashboard.*`) usa `SelectMenu` nativo con buscador, filtros dependientes, orden, paginación, ficha por serie. Indicadores: Disponibles, Asignados, Solicitudes pendientes. Los borradores comprometen stock; no cuentan como pendientes. El contador de pendientes usa expedientes legibles y no depende de los quants; las devoluciones enlazan a su asignación original. El ID/referencia de solicitud solo se devuelve si el usuario tiene permiso real. Botón Ver producto exclusivamente administrador CUN. Existen límites de consulta (12.000 quants visibles, 12.000 registros asignados, 16.000 líneas activas); evaluar rendimiento y exactitud antes de ampliar la carga masiva. No afirmar que el panel cubre todo un inventario de más de esos límites.

## Actas, firma y correo

- QWeb: `reports/cun_asset_acta.xml`, `reports/cun_asset_clearance.xml`. Widget `cun_asset_pdf`, visor binario bajo `/cun/activos/acta/<assignment_id>/<phase>/<kind>`; autenticar, validar acceso y fase. El mismo asistente acepta la fase clearance y carga /cun/activos/paz-y-salvo/<assignment_id> con los controles de acceso y huella existentes. Nunca usar act_url para documentos del módulo. Carga diferida del PDF; límite interno de 12 MB para actas. Preliminar no es documento definitivo.
- `CunS3Service` y `CunS3Error` de `cun_erp_provider_management.services`: `build_cun_object_key`, `upload_bytes`, `download_bytes` y contrato de descarga del servicio. Mantener claves/bucket/SHA-256, evitar PII en ruta. Actas oficiales solo tras ambas firmas; si S3 falla no formalizar cierre. No reemplazar documento definitivo. El paz y salvo se archiva con su propia clave/huella y ruta autenticada `/cun/activos/paz-y-salvo/<assignment_id>`.
- Firma externa individual: `controllers/portal_signature.py`, URL `/cun/activos/firmar/<token>` con acciones `recepcion`, `pdf`, `confirmar`. Token aleatorio, hash SHA-256, siete días, un uso, fase y receptor esperados; verificar estado, revisión y CSRF. Reenvío revoca anterior. HTTPS accesible y dbfilter correcto; localhost es solo prueba local. Empleado sin cuenta o archivado puede firmar mediante correo personal/alternativo válido; no reactivar usuario. El enlace es confidencial y no equivale a firma digital certificada. Compartido nuevo usa solicitante autenticado, no enlace de empleado.
- Correo: `data/cun_asset_mail_templates.xml`, layout nativo `mail.mail_notification_light`, compañía, logo/colores/remitente nativos, SMTP existente. `_queue_notification` y `_send_asset_mails_after_commit` generan `mail.mail` vinculado y ejecutan `send_after_commit()` para intento inmediato tras confirmar transacción. Eventos: solicitud, rechazo, acta pendiente, entrega, devolución solicitada/completada, recepción rechazada/cancelada; invitaciones y copias finales. No enviar si la operación se revierte. Estado SMTP en Chatter mediante extensión `mail.mail`; enviado no confirma lectura. Fallo posterior no revierte custodia; permite reintento. No disparar pendientes antiguos masivamente.
- Copia definitiva por correo: descargar mismo PDF S3, comprobar hash, adjunto técnico temporal, deduplicar direcciones; para empleados archivados evitar correo laboral. Mantener adjunto si falla SMTP y limpiar tras procesamiento según lógica existente. Marcador nativo `ir.attachment.description`, no reintroducir columna personalizada antigua.

## Contabilidad

La custodia no exige compra/factura histórica ni capitalización. Registro patrimonial puede vincular activo contable existente o abrir formulario nativo, sujeto a `account.group_account_user` y compañía. Odoo Contabilidad decide valor, método, calendario y asientos; devolución o cambio de custodia no calcula depreciación, no genera asientos ni baja contable automática.
