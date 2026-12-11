> **V14 vigente:** notificación automática a un único Gestor elegible, con Administrador como alternativa. Configuración V13 retirada de la interfaz; no se consulta en el flujo. Las instrucciones anteriores sobre parametrización de correo son históricas.

## V15 — permisos de decisión, eliminación y campos obligatorios (vigente)

- Gestor y Administrador pueden aprobar o rechazar una solicitud pendiente de otra persona, aunque hayan registrado el trámite. Se conserva la prohibición de decidir una solicitud cuyo beneficiario sea el propio usuario. Mis revisiones excluye solamente al beneficiario. El creador elegible puede recibir el único aviso si no hay otro destinatario válido; se prioriza otro destinatario y luego Gestor antes que Administrador.
- Administrador puede eliminar borradores y solicitudes pendientes de revisión de sus compañías habilitadas, incluso en selección múltiple. Gestor y Solicitante únicamente borradores autorizados. No se eliminan solicitudes aprobadas, rechazadas o en estado financiero histórico. La eliminación comprueba permisos y bloquea filas antes de validar estado; cancela avisos automáticos presupuestales aún en cola o fallidos de las solicitudes eliminadas. No recupera correos enviados. La eliminación física puede suprimir el chatter y los adjuntos asociados; rechazar es la alternativa para conservar historial.
- Asteriscos en los diez campos exigidos al enviar; leyenda discreta, sin alerta amarilla. Los borradores intencionales pueden quedar incompletos. La validación de servidor enumera los campos ausentes; las observaciones, jefe y correo del jefe son opcionales. Fecha y compañía vienen de Odoo.
- Sin nuevos modelos, roles, dependencias ni integraciones. Actualizar la copia efectiva en cun_addons-1 con -u cun_erp_budget_management; comprobar versión 19.0.1.14.0. No se eliminan datos al actualizar.
- Pruebas ORM incluidas, no ejecutadas en este entorno. Probar 00069 con Oscar Maestro si es Administrador y no es el solicitante: debe mostrar Aprobar y Rechazar; confirmar rechazo con motivo en modal y verificar chatter. Probar eliminación en otra solicitud pendiente de demostración. Verificar que el beneficiario no pueda decidir su propia solicitud.

Las secciones de versiones previas se conservan como histórico; ante discrepancias prevalece V15.


# Arquitectura V12

```mermaid
flowchart TD
    H[Empleado y organigrama nativos] --> R[Solicitud del trabajador]
    O[Clasificación presupuestal] --> R
    C[Catálogo central de códigos] --> R
    R --> D[Detalle de solo lectura]
    R --> J[Revisores y administradores por rol]
    J --> A[Mismo código confirmado: una aprobación]
    J --> N[Rechazo con motivo]
    A -. Reutilización futura no implementada .-> X[Otros formularios]
```

- `cun.erp.budget.request`: solicitud; `source_id` lo selecciona el solicitante en borrador; `approved_code_id` computado y almacenado solo si aprobada de tipo código. `can_assign_code` se mantiene como identificador técnico y ahora significa permiso de seleccionar en borrador. Se preservan campos históricos y radicados.
- `cun.erp.budget.code`: catálogo por compañía, código y periodo. La ficha es referencia viva, no instantánea. Asignado/disponible no son reglas de autorización.
- `cun.erp.budget.org`: niveles vice/area/category/subcategory; equivalencia de área con departamento nativo. La categoría puede seleccionarse provisionalmente sin área; subcategoría siempre validada. Servidor comprueba la jerarquía al enviar.
- `cun.erp.budget.route`: finalidad; `cun.erp.budget.request.line`: histórico de solo lectura.

ACL y reglas por compañía/propietario/revisor/administrador conservadas. Solo usuario autorizado en borrador cambia el código; quien decide no lo sustituye. No autoaprobación. No se permiten cambios directos de estado e identidad. Validaciones de código en creación, edición, envío y aprobación. Lectura elevada de RRHH limitada al empleado del solicitante elegido autorizado y sus responsables. Dependencias `mail`, `hr`, `web`.

Futuro: usar `approved_code_id` de una solicitud aprobada como referencia autorizada, no basta con seleccionar un registro de catálogo. Diseñar reglas de acceso y vigencia al integrar otros formularios. Sin módulos adicionales ni vínculos externos ahora.

## V6 — cambios
Un `res.groups.privilege` con los grupos originales user, reviewer y manager (jerarquía implícita). El grupo finance anterior es un identificador de compatibilidad sin rol activo. Migración post-upgrade de usuarios explícitos: antiguos financieros sin administración quedan revisores, no se elevan permisos. Regla de administrador permite gestionar solicitudes de compañías habilitadas; la bandeja review es compartida por Revisores y Administradores de la compañía; se registra review_user_id y se excluye al solicitante y creador. Desde V11, Revisor y Administrador aprueban directamente en review, nunca si son el solicitante o creador. Desde V8 delegación en borrador disponible a los tres roles; identidad recalculada por servidor con acceso HR limitado al solicitante autorizado.

`last_notice_stage`, `last_notice_message_ids` relacionan avisos de la etapa actual con `mail.message`; `notification_summary` consulta únicamente `mail.mail` enlazados. `message_post(outgoing_email_to=..., notify_skip_followers=True, force_send=False, mail_auto_delete=False)` crea correo y notificación nativos, independientemente de preferencias de bandeja. El cron nativo procesa la cola. Recuperación bloquea la fila de solicitud antes de comprobar duplicados. Historial de mensajes permanece en chatter al cambiar de etapa. No se añade modelo de mensajería ni SMTP personalizado.

## V7 — Visibilidad de navegación
`ir.ui.menu.group_ids` y `ir.actions.act_window.group_ids` se fijan con reemplazo exacto por grupo. No se retira la lectura de `cun.erp.budget.code`, necesaria para el Many2one. ACL y reglas de registro siguen siendo los controles efectivos. Enlaces de nuevas notificaciones de decisión usan `action_budget_new`.

## V8 — arquitectura de guardado y delegación
- `_check_requester_selection` valida rol del actor, compañía y elegibilidad del seleccionado. `_requester_values` usa sudo exclusivamente para la lectura de RRHH del seleccionado y organigrama correspondiente. `_onchange_requester_id` modifica el pseudorregistro, no persiste. `create` y `write` verifican y recalculan en servidor; no hay método de refresco manual.
- Las reglas de solicitudes incorporan `create_uid` OR `requester_id`, siempre dentro de compañías habilitadas. Los permisos para editar borrador incluyen al creador y beneficiario. `_can_decide` y destinatarios de revisión excluyen al creador y beneficiario.
- `static/src/js/budget_request_form.js` registra una vista derivada del `FormController` nativo, seleccionada por `js_class` solo en este formulario. Intercepta guardados por visibilidad, salida y Nuevo exclusivamente para registros nuevos. Los caminos explícitos de guardado y envío permanecen nativos. Guardado vacío rechazado en ORM antes de `next_by_code`.

## V9 — Seguridad de eliminación
`cun.erp.budget.request.unlink()` mantiene `check_access('unlink')` y `_may_edit_draft()`; elimina únicamente la restricción de tipo y campos históricos. Las líneas históricas se mantienen de solo lectura y se eliminan por la FK `request_id` con `ondelete='cascade'` cuando se elimina el borrador padre. No se utiliza sudo para la eliminación funcional. Sin migración de datos ni cambios de ACL.

## V11 — decisión única
`action_approve` y `action_reject` bloquean la fila, validan estado review, compañía, rol y conflicto de interés, y cierran la solicitud en una sola decisión. Se elimina `action_review` y la remisión financiera. El grupo heredado y el estado técnico finance se conservan solo para compatibilidad. Migración post-upgrade usa `_migrate_legacy_finance` para retornar pendientes antiguos a review; mantiene histórico y cancela únicamente avisos registrados no enviados. No genera autorización ni correo automático.

## V12 — asistente de rechazo
- `cun.erp.budget.reject.wizard` (`TransientModel`), vista modal `target: new`, ACL de Revisor (heredada por Administrador). El botón `action_reject` solo abre el asistente.
- `action_confirm_rejection` llama a `_reject_with_reason` sin `sudo()`. Verificación de permisos, bloqueo de fila, nueva comprobación del estado y motivo no vacío. Escritura atómica de `decision_note`, estado, actor y fecha; nota en chatter y notificación existente al solicitante.
- `decision_note` se conserva en el modelo persistente, no en el asistente temporal. No admite escritura directa; se consulta en Trazabilidad. Cancelar no modifica el registro.

## V13 — separación de rol y correo
`cun.erp.budget.notification.config`: un registro por compañía, ACL de Administrador y regla de compañía. `enabled` desactivado por defecto; `recipient_id` único. `_role_recipients` solo determina elegibilidad de aprobación; `_stage_recipients` limita notificación a un usuario configurado y elegible. `budget_email_address` bloquea dominios reservados sin consultar DNS. Migración cancela correos automáticos del modelo en cola o fallidos; conserva enviados e histórico; no reenvía.
