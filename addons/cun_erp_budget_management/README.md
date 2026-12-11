# Gestión Presupuestal CUN — V15

Odoo 19 Enterprise · `19.0.1.14.0` · único addon `cun_erp_budget_management`.

## V15 — permisos de decisión, eliminación y campos obligatorios (vigente)

- Gestor y Administrador pueden aprobar o rechazar una solicitud pendiente de otra persona, aunque hayan registrado el trámite. Se conserva la prohibición de decidir una solicitud cuyo beneficiario sea el propio usuario. Mis revisiones excluye solamente al beneficiario. El creador elegible puede recibir el único aviso si no hay otro destinatario válido; se prioriza otro destinatario y luego Gestor antes que Administrador.
- Administrador puede eliminar borradores y solicitudes pendientes de revisión de sus compañías habilitadas, incluso en selección múltiple. Gestor y Solicitante únicamente borradores autorizados. No se eliminan solicitudes aprobadas, rechazadas o en estado financiero histórico. La eliminación comprueba permisos y bloquea filas antes de validar estado; cancela avisos automáticos presupuestales aún en cola o fallidos de las solicitudes eliminadas. No recupera correos enviados. La eliminación física puede suprimir el chatter y los adjuntos asociados; rechazar es la alternativa para conservar historial.
- Asteriscos en los diez campos exigidos al enviar; leyenda discreta, sin alerta amarilla. Los borradores intencionales pueden quedar incompletos. La validación de servidor enumera los campos ausentes; las observaciones, jefe y correo del jefe son opcionales. Fecha y compañía vienen de Odoo.
- Sin nuevos modelos, roles, dependencias ni integraciones. Actualizar la copia efectiva en cun_addons-1 con -u cun_erp_budget_management; comprobar versión 19.0.1.14.0. No se eliminan datos al actualizar.
- Pruebas ORM incluidas, no ejecutadas en este entorno. Probar 00069 con Oscar Maestro si es Administrador y no es el solicitante: debe mostrar Aprobar y Rechazar; confirmar rechazo con motivo en modal y verificar chatter. Probar eliminación en otra solicitud pendiente de demostración. Verificar que el beneficiario no pueda decidir su propia solicitud.

## V14 — aprobación única y correo sin parametrización adicional (histórico; reglas de decisión y eliminación actualizadas en V15)

- Tres niveles existentes: Solicitante, Gestor (antes Revisor), Administrador. Los XML IDs y asignaciones no cambian. Gestor o Administrador aprueban/rechazan directamente, excepto solicitudes propias o registradas por ellos.
- Enviar elige un Gestor activo con email no reservado, de la compañía y distinto del solicitante y creador; si no existe, un Administrador elegible. Entre iguales, menor ID. Como máximo un correo explícito por etapa; no se notifica a grupos, jefes ni seguidores. Si no hay email válido, se registra nota y sigue el flujo si hay aprobador elegible. La decisión notifica solamente al solicitante si su correo es válido.
- El menú de configuración de notificaciones V13 queda oculto; su modelo y registros son históricos y no se consultan en el flujo. No hay nuevo rol ni destinatario a configurar.
- Los errores de preparación de correo se aíslan con savepoint; la solicitud o decisión permanece guardada y el chatter registra el problema. No se promete entrega SMTP. Reintento no duplica avisos activos/enviados de la misma etapa. Las transiciones quedan en notas internas sin envío adicional.
- Detener Odoo, respaldar BD/filestore y actualizar con `-u cun_erp_budget_management --stop-after-init` usando el intérprete, archivo de configuración y BD reales. El traceback del 4 de diciembre de 2026 indica que la copia activa está en `cun_addons-1`; reemplazar esa copia, no otra. La actualización es obligatoria para sincronizar los modelos y vistas anteriores, incluido el asistente de rechazo.
- Migración cancela avisos automáticos pendientes/fallidos de solicitudes aún en revisión; conserva historial, códigos y roles. No hay reenvío automático. Ver `docs/correccion_v14.md`. Pruebas ORM/SMTP en servidor local pendientes.

## V13 — control de notificaciones (histórico, sustituido por V14)

- Los permisos de revisión no son una lista de correo. Configuración > Notificaciones: crear un registro por compañía, seleccionar un único Revisor o Administrador activo con correo real, habilitar y guardar. Solo Administrador presupuestal puede configurarlo.
- Sin configuración habilitada o destinatario válido/elegible, la solicitud pasa a Pendiente de revisión sin correo de revisión. No hay fallback masivo. La bandeja de todos los revisores autorizados y la aprobación única siguen funcionando. El solicitante y creador no reciben el aviso de revisión.
- Cada evento genera como máximo un destinatario explícito. Aprobación/rechazo notifica únicamente al solicitante. Se bloquean dominios de ejemplo/reservados; no se comprueba la existencia del buzón. Chatter y Trazabilidad conservados. Reintento no duplica correos en cola o enviados a la misma dirección.
- Actualizar con servidor y cron detenidos; migración cancela avisos presupuestales automáticos anteriores en cola o fallidos (asunto CUN Presupuesto |, modelo de solicitudes), sin eliminar histórico, tocar otros módulos o reenviar. No se asignan roles ni destinatarios automáticamente. Configuración inicial desactivada/ausente. Los correos ya entregados al SMTP no se pueden recuperar.
- Después de configurar, probar con una sola solicitud y verificar cola y chatter. No reintentar masivamente. Ver `docs/incidente_correo_v13.md`.

## V12 — rechazo mediante ventana modal (vigente)

- Rechazar abre un asistente nativo de Odoo; solicita un motivo obligatorio. Confirmar rechazo guarda el motivo y la decisión en una sola transacción; Cancelar no modifica la solicitud ni los correos.
- El motivo queda en `decision_note`, de solo lectura en Trazabilidad, y en el chatter y correo al solicitante. Se registra usuario y fecha de decisión. El asistente no crea otro addon ni otro radicado.
- Solo Revisores y Administradores elegibles pueden confirmar. Se revalida acceso, compañía, estado y exclusión de solicitante/creador bajo bloqueo de fila. Una ventana antigua no permite rechazar una solicitud ya decidida.
- Actualizar el addon (no solo reiniciar) para registrar modelo transitorio, ACL y vista. Se conserva la migración V11 para solicitudes en etapa financiera al actualizar desde V10. Sin cambios en roles, datos previos, SMTP ni catálogo. Pruebas estáticas ejecutadas; ORM y navegador pendientes.

## V11 — aprobación en un único paso (vigente)

- Borrador → Pendiente de revisión → Aprobada o Rechazada. Cualquier Revisor o Administrador elegible de la compañía decide directamente. No hay segunda etapa financiera ni botón de remisión.
- Se conserva el código seleccionado; la aprobación genera autorización, `approved_code_id`, `review_user_id`, `decision_user_id` y fecha. Se requiere motivo para rechazar. No autoaprobación del solicitante ni del creador; no se solicita dinero ni se reserva saldo.
- Envío notifica a un Gestor o Administrador elegido automáticamente desde V14; decisión notifica al solicitante. Los correos de revisión pendientes/fallidos se cancelan al decidir; se conserva su historial.
- Migración: solicitudes antiguas en `finance` vuelven a `review`, conservando radicado, datos y código. Se registra el revisor anterior en una nota de chatter, se cancelan avisos pendientes/fallidos de la etapa retirada y no se envían correos automáticamente durante la migración. Usar Notificar / reintentar si se necesita avisar. Las aprobadas y rechazadas permanecen intactas. El valor técnico `finance` queda solo por compatibilidad de actualización.
- Actualizar con respaldo y Odoo detenido: `python odoo-bin -c odoo.conf -d NOMBRE_BD -u cun_erp_budget_management --stop-after-init`. Usar la configuración y el intérprete reales. No renombrar `reviewer_id` ni crear columnas manualmente. Luego iniciar Odoo normalmente. Pruebas ORM y navegador pendientes en ambiente local.

Los apartados de versiones anteriores son históricos y no definen el flujo actual.

## V10 — revisión por rol presupuestal (histórico)
- El jefe directo y su correo permanecen como información del empleado, sin autoridad ni obligación de recibir correo por esa relación. No requiere rol de Revisor ni correo para enviar la solicitud.
- Al enviar, todos los Revisores y Administradores presupuestales internos activos habilitados en la compañía, salvo solicitante y creador, integran la bandeja de revisión y reciben correo si tienen dirección configurada. El administrador hereda Revisor. Basta que uno revise; se conserva la etapa financiera, exclusiva del Administrador. No se exige que sean personas diferentes entre ambas etapas, pero nunca pueden decidir el creador o solicitante.
- Mis revisiones filtra pendientes de revisión por rol, excluyendo trámites propios o registrados por el usuario. Revisor ve sus trámites, los pendientes compartidos y los que revisó; Administrador conserva el tablero de compañías autorizadas. Campo Revisado por conserva el actor efectivo; no se infiere retroactivamente.
- Si no hay revisores elegibles, se impide enviar con mensaje claro. Si falta correo de un destinatario elegible, se registra aviso en chatter; no se bloquea la revisión interna.
- Actualización V9 a V10: respaldo, detener Odoo, sustituir addon, actualizar, reiniciar. Migración cancela únicamente correos en cola o fallidos de revisión actual con destinatarios ya no elegibles; no elimina el histórico ni reenvía automáticamente. Abrir CUN-PRE-2026-00064 y pulsar Notificar / reintentar correo. Se notificará a los roles actuales sin duplicar mensajes ya enviados o en cola para la misma dirección. Correos ya enviados no se pueden recuperar.
- Pruebas ORM incluidas; ejecutar en una base de pruebas y comprobar SMTP mediante capturador de correo. Sin cambio de roles, sin integraciones adicionales.

Los apartados V9–V6 siguientes son historial de cambios; sus reglas antiguas de revisión por jefe quedan sustituidas por V10.

## V9 — eliminación de borradores
- El creador, solicitante o administrador presupuestal puede eliminar borradores accesibles dentro de las compañías autorizadas, incluso si son de versiones anteriores y contienen montos, tipo anterior o imputaciones. No se eliminan los códigos del catálogo. Las líneas dependientes se eliminan por cascada al eliminar su solicitud.
- Se permite eliminar varios borradores desde la lista nativa. Si se selecciona alguna solicitud no borrador, se rechaza toda la operación. Las solicitudes enviadas, en trámite, aprobadas o rechazadas no se eliminan.
- No se ejecuta limpieza automática ni se reasignan roles. Actualizar V8 a V9 y seleccionar explícitamente los borradores a eliminar.
- Pruebas de regresión ORM incluidas; ejecución en Odoo local pendiente.

## V8 — delegación y guardado de nuevas solicitudes
- Selección de otro solicitante por cualquier rol presupuestal, no solo administrador. Se limita a usuarios internos activos con rol presupuestal en la compañía. El documento y demás datos se leen exclusivamente del empleado vinculado. No se conceden permisos generales de RRHH. La selección implica autorización institucional para consultar estos datos dentro del trámite; validar política de privacidad antes de producción.
- `default_get` y `onchange` rellenan el formulario virtual; `create` y `write` recalculan identidad al crear o cambiar solicitante y no aceptan cambios directos de identidad. No existe botón ni método de actualización manual. El envío valida los datos guardados; para corregir una ficha de un borrador previo, corregir Empleados y volver a seleccionar al solicitante. Los registros enviados mantienen su identidad histórica.
- Mis solicitudes incluye las registradas por el usuario (`create_uid`) y las que lo tienen como solicitante. Ambos pueden editar el borrador; después de enviar, el solicitante y código se bloquean. El responsable es el jefe del solicitante elegido. En aprobación financiera se excluyen tanto solicitante como creador; si el creador es el jefe asignado, puede revisar, pero no aprobar en la etapa final. Debe existir otro administrador elegible para esta etapa.
- Formulario nuevo virtual: sin radicado hasta guardar o enviar. La vista específica `cun_budget_request_form` evita guardado automático de registros nuevos al salir, cambiar de pestaña o pulsar Nuevo nuevamente; pide confirmar descarte si hubo cambios. Mantiene los botones nativos Guardar/Descartar y Enviar solicitud. No parchea otras vistas ni archivos de Odoo. Los registros ya guardados conservan comportamiento nativo de edición.
- El servidor rechaza creación con solo valores por defecto, antes de consumir secuencia: requiere al menos finalidad, código, categoría u observaciones no vacías. Los borradores guardados intencionalmente pueden estar incompletos.
- Actualizar desde V7 con respaldo, reiniciar Odoo y actualizar addon; recargar navegador para cargar los assets. No se eliminan borradores existentes automáticamente. Pruebas UI/ORM reales pendientes.

## V7 — visibilidad por rol
- Solicitante: exclusivamente Mis solicitudes; puede consultar y elegir códigos dentro del formulario, sin menú del catálogo.
- Revisor: Mis solicitudes, Tablero de solicitudes, Mis revisiones y Códigos presupuestales (lectura). Solo solicitudes propias o asignadas según reglas de registros existentes.
- Administrador: mismos menús, más Configuración; conserva gestión del catálogo y aprobación financiera.
- Los grupos exactos de menús y acciones se reemplazan durante la actualización, sin reasignar usuarios. El permiso de lectura del catálogo se mantiene para el selector y desglose. Los grupos de menú/acción son visibilidad, no seguridad de datos; ACL y reglas siguen vigentes.
- Nuevos correos de decisión enlazan a Mis solicitudes para que el solicitante pueda abrirlos. Correos históricos no se reescriben.
- Actualizar V6 sin desinstalar, cerrar sesión y volver a entrar. Si aparecen menús superiores, revisar que el usuario no tenga Revisor/Administrador efectivos (incluyendo grupos implicados).

## Alcance y novedades anteriores (V6)
El solicitante selecciona un código, consulta el desglose y pide autorización para utilizar ese mismo código. No hay solicitud de dinero ni movimiento contable. Sin vínculos a otros módulos CUN. Se conservan modelos, radicados, campos históricos e identificadores XML esenciales de V5.

- Entrada por **Mis solicitudes** (lista, filtro propio); Tablero de solicitudes muestra registros accesibles; Mis revisiones abre la lista con el filtro de revisión asignada. No se crea un borrador al abrir el menú. El botón Nuevo inicia el formulario.
- Un privilegio de Odoo 19 con tres niveles: Solicitante → Revisor → Administrador. El administrador gestiona catálogo y aprobación financiera; también puede actuar como revisor si está asignado. Sin aprobación final por el solicitante ni por el creador. Cualquier solicitante habilitado puede seleccionar otro usuario interno activo de la compañía con rol presupuestal en borrador; nombre, documento, correo, jefe y área se calculan del empleado del seleccionado. Cambiar solicitante limpia categoría y subcategoría para volver a elegirlas. `create_uid` identifica quién registró el trámite.
- Correo nativo dirigido explícitamente al jefe asignado al enviar, a los administradores presupuestales activos de la compañía distintos del solicitante al pasar a financiera, y al solicitante al aprobar/rechazar. El chatter conserva el mensaje, destinatario y notificación nativa; Trazabilidad muestra el estado de `mail.mail` de la etapa actual. Estado enviado significa aceptado por SMTP, no garantiza entrega final.
- Botón Notificar / reintentar correo en solicitudes no borrador: recupera notificaciones ausentes (incluidas V5), reencola fallidas, no duplica correos en cola o enviados para la misma dirección y etapa. No modifica el estado ni el código. Si cambia el destinatario por corrección de email, registra el nuevo destinatario. No reenvía mensajes anteriores automáticamente al actualizar.

## Actualizar desde V5
1. Respaldo de BD y filestore. Detener servidor y sustituir carpeta en `D:\ODOOENTREPITE19\server\cun_addons`.
2. Reiniciar y actualizar desde Aplicaciones o `odoo-bin -c <config> -d <BD> -u cun_erp_budget_management --stop-after-init` con el Python habitual del servidor. No desinstalar.
3. La migración conserva los tres grupos principales, elimina el privilegio individual de cada rol y deja el antiguo XML ID financiero sin permisos efectivos ni selector. Los usuarios que solo tenían el rol financiero pasan a Revisor por mínimo privilegio; asignar Administrador explícitamente a quienes deban aprobar en financiera. Usuarios que ya eran administradores mantienen ese rol. Revisar las asignaciones tras actualizar; no se modifican grupos de otros módulos.
4. Confirmar el correo real del usuario líder asignado, no solo su rol. Las direcciones `example.com`, `example.test`, `example.invalid` no son buzones de prueba reales; usar Mailpit/MailHog o un buzón controlado y SMTP configurado. En modo desarrollador revisar Ajustes > Técnico > Correo electrónico > Correos electrónicos y Servidores de correo saliente. Comprobar cron de cola de correo, `web.base.url`, red y remitente permitido. No se configura SMTP ni credenciales desde este módulo.
5. Abrir la solicitud V5 pendiente (p. ej. CUN-PRE-2026-00064), comprobar responsable y pulsar Notificar / reintentar correo. Revisar chatter y Trazabilidad. Iniciar sesión con el usuario realmente asignado como jefe y abrir Mis revisiones. Tener el rol Revisor no convierte a todos los revisores en destinatarios de todas las solicitudes.

## Documentación
`docs/funcional.md`, `docs/architecture.md`, `docs/pruebas.md`, `docs/codex_datos_demo.md`, `docs/formulario_original.html` (referencia). No se cambia la integración de soportes: referencias de demo, S3 pendiente. Validación estática; pruebas de instalación, ORM y SMTP requieren instancia local.
