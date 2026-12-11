# Flujo funcional V13

## V15 — permisos de decisión, eliminación y campos obligatorios (vigente)

- Gestor y Administrador pueden aprobar o rechazar una solicitud pendiente de otra persona, aunque hayan registrado el trámite. Se conserva la prohibición de decidir una solicitud cuyo beneficiario sea el propio usuario. Mis revisiones excluye solamente al beneficiario. El creador elegible puede recibir el único aviso si no hay otro destinatario válido; se prioriza otro destinatario y luego Gestor antes que Administrador.
- Administrador puede eliminar borradores y solicitudes pendientes de revisión de sus compañías habilitadas, incluso en selección múltiple. Gestor y Solicitante únicamente borradores autorizados. No se eliminan solicitudes aprobadas, rechazadas o en estado financiero histórico. La eliminación comprueba permisos y bloquea filas antes de validar estado; cancela avisos automáticos presupuestales aún en cola o fallidos de las solicitudes eliminadas. No recupera correos enviados. La eliminación física puede suprimir el chatter y los adjuntos asociados; rechazar es la alternativa para conservar historial.
- Asteriscos en los diez campos exigidos al enviar; leyenda discreta, sin alerta amarilla. Los borradores intencionales pueden quedar incompletos. La validación de servidor enumera los campos ausentes; las observaciones, jefe y correo del jefe son opcionales. Fecha y compañía vienen de Odoo.
- Sin nuevos modelos, roles, dependencias ni integraciones. Actualizar la copia efectiva en cun_addons-1 con -u cun_erp_budget_management; comprobar versión 19.0.1.14.0. No se eliminan datos al actualizar.
- Pruebas ORM incluidas, no ejecutadas en este entorno. Probar 00069 con Oscar Maestro si es Administrador y no es el solicitante: debe mostrar Aprobar y Rechazar; confirmar rechazo con motivo en modal y verificar chatter. Probar eliminación en otra solicitud pendiente de demostración. Verificar que el beneficiario no pueda decidir su propia solicitud.

Las secciones de versiones previas se conservan como histórico; ante discrepancias prevalece V15.


1. Entrar como trabajador, crear solicitud. Identidad, documento, correo, jefe, área y vicerrectoría se obtienen del empleado vinculado.
2. Seleccionar finalidad, categoría, subcategoría y código presupuestal solicitado (activo, compañía, mes de solicitud o siguiente). El catálogo no se modifica desde la solicitud.
3. En Detalle del trámite consultar el desglose: código, periodo, cuenta, actividad, regional, sede, localidad, tipo, proyecto, concepto, detalle y valores de referencia. Añadir observaciones. No se pide monto ni moneda de operación.
4. Enviar a la bandeja de Revisores y Administradores presupuestales de la compañía. El código seleccionado queda de solo lectura.
5. Un Revisor o Administrador habilitado aprueba directamente el mismo código o pulsa Rechazar. En la ventana modal, ingresa el motivo obligatorio y pulsa Confirmar rechazo; Cancelar deja la solicitud pendiente. Una única decisión final. El motivo se consulta en Trazabilidad, chatter y correo al solicitante.
6. Aprobada: aparece código confirmado y autorización. Su futura reutilización por otros formularios queda pendiente; no se implementan vínculos.

Categoría editable en borrador aun sin área configurada; en ese caso se muestran las categorías activas de la compañía. Subcategoría depende de categoría. Para enviar deben coincidir con área/vicerrectoría reales, documento válido. V8 elimina la actualización manual: los datos se obtienen al abrir el formulario virtual y cambiar el solicitante; se guardan como parte de la solicitud. No hay aviso amarillo, las ayudas se consultan con los signos de interrogación de Odoo.

## Menús y notificaciones vigentes
- Abrir Mis solicitudes, luego Nuevo. Desde V8 cualquier solicitante habilitado puede crear para otro usuario interno activo con rol presupuestal en la misma compañía. El empleado seleccionado determina documento y organigrama.
- Desde V14, un Gestor con correo válido recibe el aviso de revisión; en su defecto un Administrador elegible de la compañía (menor ID entre iguales); los Revisores y Administradores activos conservan la bandeja compartida; Mis revisiones filtra estado review, excluyendo solicitante y creador. Revisado por identifica al responsable efectivo. No hay segunda etapa ni filtro financiero. La aprobación/rechazo notifica al solicitante.
- Chatter registra el correo con destinatario; estado de envío visible también en Trazabilidad. Reintentar solo en ausencia de correo o error, sin duplicar envíos que siguen en cola o enviados. Envío real depende de SMTP. No altera código ni monto.

## V7 — Menús por rol
Solicitante: Mis solicitudes. Revisor: añade Tablero de solicitudes, Mis revisiones y Códigos presupuestales de solo lectura. Administrador: añade Configuración y gestión de catálogo. El solicitante mantiene selección y ficha del código dentro de la solicitud. No se modifica el flujo ni los registros.

## V8 — comportamiento vigente
Al pulsar Nuevo se abre un formulario virtual sin consumir radicado. Cambiar solicitante completa los datos automáticamente y limpia categoría/subcategoría. Guardar o Enviar crea el registro; salir sin guardar no lo crea (si hubo cambios, confirma descarte). Guardar requiere algún dato sustantivo del trámite. Se mantienen los borradores anteriores. Mis solicitudes muestra tanto las propias como las creadas para otro trabajador. Trazabilidad identifica al creador. El jefe es un dato informativo; notificaciones y revisión se determinan por rol. Ni el solicitante ni el creador pueden revisar o aprobar.

## V9 — Eliminar solicitudes en borrador
Desde Mis solicitudes o el tablero, seleccionar los borradores que se desean eliminar y utilizar Acciones → Eliminar. Creador, solicitante y administrador pueden eliminar borradores accesibles; se incluyen los tipos antiguos. No se permite eliminar solicitudes enviadas o decididas. Una selección mixta se rechaza por completo. Los códigos presupuestales del catálogo permanecen intactos.

## V11 — actualización de solicitudes anteriores
Las solicitudes en el antiguo trámite financiero regresan a Pendiente de revisión, sin aprobación automática ni correo automático. Se conserva el radicado, el código y el historial; el revisor previo queda en una nota. Las solicitudes ya decididas no cambian.

## V13 — Notificaciones
Administrador: Configuración > Notificaciones. Crear un registro por compañía, seleccionar un Revisor o Administrador, verificar su correo y activar el envío. Sin responsable válido, no se envía correo, pero la revisión sigue disponible en Odoo. No se envían correos a dominios reservados de ejemplo.
