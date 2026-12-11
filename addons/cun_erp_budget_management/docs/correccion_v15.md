# Corrección V15

## V15 — permisos de decisión, eliminación y campos obligatorios (vigente)

- Gestor y Administrador pueden aprobar o rechazar una solicitud pendiente de otra persona, aunque hayan registrado el trámite. Se conserva la prohibición de decidir una solicitud cuyo beneficiario sea el propio usuario. Mis revisiones excluye solamente al beneficiario. El creador elegible puede recibir el único aviso si no hay otro destinatario válido; se prioriza otro destinatario y luego Gestor antes que Administrador.
- Administrador puede eliminar borradores y solicitudes pendientes de revisión de sus compañías habilitadas, incluso en selección múltiple. Gestor y Solicitante únicamente borradores autorizados. No se eliminan solicitudes aprobadas, rechazadas o en estado financiero histórico. La eliminación comprueba permisos y bloquea filas antes de validar estado; cancela avisos automáticos presupuestales aún en cola o fallidos de las solicitudes eliminadas. No recupera correos enviados. La eliminación física puede suprimir el chatter y los adjuntos asociados; rechazar es la alternativa para conservar historial.
- Asteriscos en los diez campos exigidos al enviar; leyenda discreta, sin alerta amarilla. Los borradores intencionales pueden quedar incompletos. La validación de servidor enumera los campos ausentes; las observaciones, jefe y correo del jefe son opcionales. Fecha y compañía vienen de Odoo.
- Sin nuevos modelos, roles, dependencias ni integraciones. Actualizar la copia efectiva en cun_addons-1 con -u cun_erp_budget_management; comprobar versión 19.0.1.14.0. No se eliminan datos al actualizar.
- Pruebas ORM incluidas, no ejecutadas en este entorno. Probar 00069 con Oscar Maestro si es Administrador y no es el solicitante: debe mostrar Aprobar y Rechazar; confirmar rechazo con motivo en modal y verificar chatter. Probar eliminación en otra solicitud pendiente de demostración. Verificar que el beneficiario no pueda decidir su propia solicitud.

