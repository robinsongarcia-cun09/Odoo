> **V14 vigente:** notificación automática a un único Gestor elegible, con Administrador como alternativa. Configuración V13 retirada de la interfaz; no se consulta en el flujo. Las instrucciones anteriores sobre parametrización de correo son históricas.

## V15 — permisos de decisión, eliminación y campos obligatorios (vigente)

- Gestor y Administrador pueden aprobar o rechazar una solicitud pendiente de otra persona, aunque hayan registrado el trámite. Se conserva la prohibición de decidir una solicitud cuyo beneficiario sea el propio usuario. Mis revisiones excluye solamente al beneficiario. El creador elegible puede recibir el único aviso si no hay otro destinatario válido; se prioriza otro destinatario y luego Gestor antes que Administrador.
- Administrador puede eliminar borradores y solicitudes pendientes de revisión de sus compañías habilitadas, incluso en selección múltiple. Gestor y Solicitante únicamente borradores autorizados. No se eliminan solicitudes aprobadas, rechazadas o en estado financiero histórico. La eliminación comprueba permisos y bloquea filas antes de validar estado; cancela avisos automáticos presupuestales aún en cola o fallidos de las solicitudes eliminadas. No recupera correos enviados. La eliminación física puede suprimir el chatter y los adjuntos asociados; rechazar es la alternativa para conservar historial.
- Asteriscos en los diez campos exigidos al enviar; leyenda discreta, sin alerta amarilla. Los borradores intencionales pueden quedar incompletos. La validación de servidor enumera los campos ausentes; las observaciones, jefe y correo del jefe son opcionales. Fecha y compañía vienen de Odoo.
- Sin nuevos modelos, roles, dependencias ni integraciones. Actualizar la copia efectiva en cun_addons-1 con -u cun_erp_budget_management; comprobar versión 19.0.1.14.0. No se eliminan datos al actualizar.
- Pruebas ORM incluidas, no ejecutadas en este entorno. Probar 00069 con Oscar Maestro si es Administrador y no es el solicitante: debe mostrar Aprobar y Rechazar; confirmar rechazo con motivo en modal y verificar chatter. Probar eliminación en otra solicitud pendiente de demostración. Verificar que el beneficiario no pueda decidir su propia solicitud.

Las secciones de versiones previas se conservan como histórico; ante discrepancias prevalece V15.


# Pruebas V12 (incluye regresiones anteriores)

Actualizar una copia local respaldada. Preparar empleados, catálogo y roles usando `codex_datos_demo.md`. Probar desde sesión del trabajador, no superusuario.

| Caso | Resultado esperado |
|---|---|
| Nuevo borrador de Tina | Documento, jefe, área y vicerrectoría correctos si la ficha y equivalencia están configuradas |
| Área sin equivalencia | Categoría seleccionable de compañía; subcategoría seleccionable tras elegir categoría; puede guardar, no enviar hasta completar datos |
| Volver a seleccionar solicitante tras completar equivalencia | Carga datos y permite volver a seleccionar clasificación |
| Seleccionar otro código activo | Se actualiza desglose en Detalle del trámite antes de envío |
| Enviar sin código | Error de validación |
| Código de otra compañía, archivado o periodo fuera de rango | Rechazado por servidor |
| Cambiar categoría | Se limpia subcategoría anterior |
| Enviar solicitud completa | Pendiente de revisión; código bloqueado |
| Revisor y Administrador | Cualquiera puede aprobar directamente, no cambiar código ni autoaprobar |
| Aprobar | Mismo código solicitado en `approved_code_id`; no cambia saldo |
| Solicitud V4 pendiente sin código | No se aprueba; rechazar con motivo y crear nueva |

Pruebas ORM: `tests/test_budget_request.py`. Ejecutar en una base de pruebas con Odoo 19 y `--test-enable --test-tags /cun_erp_budget_management --stop-after-init` al instalar/actualizar. No se ejecutaron en el entorno de empaquetado. Confirmar también los selectores y pestaña desde navegador; las pruebas ORM no sustituyen la validación de interfaz.

## V6 — aceptación adicional
| Caso | Resultado esperado |
|---|---|
| Actualizar V5 con usuarios asignados | Un selector con tres niveles; financiero sin admin queda revisor; revisar roles |
| Abrir Mis solicitudes | Lista propia, no crea registros |
| Abrir Mis revisiones | Lista filtrada a review, excluyendo solicitante y creador |
| Solicitante cambia solicitante (V8) | Documento, área, jefe y correo del seleccionado; clasificación se recalcula |
| Solicitante intenta cambiar identidad por RPC | AccessError |
| Enviar con SMTP de captura local | Correo al único responsable configurado de la compañía, asunto con radicado, enlace, estado y destinatario en chatter |
| Preferencia de bandeja de Odoo | Se genera igualmente correo por dirección explícita |
| SMTP no disponible | Estado excepción, solicitud permanece en etapa; retry reencola |
| Reintentar correo ya en cola/enviado | No se duplica |
| V5 pendiente sin correo | Notificar / reintentar genera primera notificación sin cambio de estado |
| Aprobar/rechazar | Correo al solicitante y trazabilidad, mismo código sin montos |
| Usuario con rol revisor que no es jefe | Puede revisar si pertenece a la compañía y no es solicitante ni creador; solo recibe correo si fue configurado |

Pruebas ORM V6 añadidas a `tests/test_budget_request.py` (sin envío SMTP real). Ejecutar después de actualizar en una copia local. La interfaz y entrega SMTP deben comprobarse con Mailpit o buzón controlado, no con dominios reservados. No enviar a destinatarios reales durante pruebas automatizadas.

## V7 — aceptación
- Iniciar sesión como Solicitante puro: solo Mis solicitudes, incluyendo en modo desarrollador. Crear y seleccionar código; verificar ficha.
- Revisor: cuatro menús operativos; sin Configuración. Catálogo de solo lectura; tablero limitado por reglas existentes.
- Administrador: todos los menús y configuración.
- Tras actualizar V6, comprobar grupos exactos de menú y acción; no modificar asignaciones de usuarios.
- Abrir enlace de nueva notificación de aprobación/rechazo como solicitante.
- Prueba ORM `test_v7_menu_visibility_by_role` incluida; pendiente de ejecución en Odoo local.

## V8 — aceptación obligatoria en navegador
1. Como solicitante puro, anotar cantidad de solicitudes y último radicado. Pulsar Nuevo, sin tocar nada regresar a la lista; no debe cambiar cantidad ni secuencia. Repetir al cambiar pestaña del navegador, recargar y abrir Nuevo nuevamente.
2. Cambiar solicitante a otro usuario elegible. Verificar documento, correo, jefe, vicerrectoría y área sin guardar; elegir categoría y subcategoría del nuevo solicitante. Salir y confirmar descarte; no debe aparecer otro radicado. Cancelar descarte debe permitir continuar.
3. Guardar explícitamente un formulario con finalidad o código; debe generarse un solo borrador. Intentar guardar solo valores por defecto: error, no radicado. Enviar una solicitud completa nueva: se guarda una vez, pasa a review y notifica al único responsable configurado.
4. Creador y beneficiario deben ver el trámite en Mis solicitudes; tercero sin rol de revisión no puede verlo. Trazabilidad muestra Registrado por. No hay botón Actualizar datos del solicitante. No se puede cambiar solicitante tras enviar.
5. Repetir con otro formulario nativo de Odoo: no debe alterarse su comportamiento de guardado. Probar menús V7 por rol y revisar que no se modificaron solicitudes existentes.
6. Probar aprobación directa por revisor o administrador distinto del creador/beneficiario.

Pruebas ORM agregadas: `test_v8_delegation_by_ordinary_requester`, `test_v8_open_form_and_onchange_without_create`, `test_v8_reject_default_only_creation`, `test_v8_creator_cannot_give_final_approval`. No ejecutadas en servidor Odoo.

## V9 — Regresión de eliminación
| Caso | Resultado esperado |
|---|---|
| Eliminar varios borradores propios, incluidos antiguos con importes e imputaciones | Se eliminan solicitudes y líneas dependientes, no el catálogo |
| Eliminar borrador delegado como creador o solicitante | Permitido |
| Eliminar borrador ajeno como administrador de la compañía | Permitido |
| Eliminar borrador ajeno como solicitante sin acceso | Denegado |
| Selección mixta con una solicitud no borrador | Rechazo completo, sin eliminar ningún registro |
| Eliminar solicitudes en revisión, financiera, aprobadas o rechazadas | Denegado incluso para administrador |

Pruebas ORM `test_v9_*` incluidas; ejecutar en Odoo 19 local. No se ha limpiado la base de datos automáticamente.

## V10 — regresión de revisión por rol
- Jefe sin rol presupuestal de revisión: no recibe correo ni puede revisar; no bloquea el envío. Revisor de otra área pero misma compañía: ve pendiente y puede revisar; solo recibe correo si fue configurado.
- Administrador: puede aprobar directamente; solo recibe correo si fue configurado. Solicitante y creador quedan excluidos.
- Usuario de otra compañía sin acceso a la compañía de la solicitud: no recibe ni puede revisar.
- Solicitud 00064 pendiente: no crear otra; actualizar, comprobar que el correo histórico se conserva y pulsar Notificar / reintentar. Verificar destinatarios actuales, cancelación de correos obsoletos no enviados y ausencia de duplicados.
- Confirmar Revisado por, usuario y fecha de decisión y estado Aprobada tras una sola acción. Verificar que el código no cambia.

## V11 — regresión de aprobación única
- Revisor sin rol administrador aprueba desde review; se asigna autorización y código confirmado, sin modificar catálogo. Repetir con administrador elegible.
- Rechazo exige motivo; genera notificación al solicitante y no autorización.
- Segundo intento de aprobación se deniega y conserva autorización original; solicitante/creador quedan excluidos.
- Barra de estados sin financiera y filtro Mis revisiones sin solicitudes ya decididas; sin botón de remisión ni filtro financiero.
- Migración de finance a review: preservar radicado, código, histórico y nota del revisor anterior; cancelar avisos pendientes/fallidos de la etapa retirada, no enviar automáticamente ni modificar aprobadas/rechazadas. Reaprobar por un revisor elegible con una única acción.
- Ejecutar pruebas ORM del módulo y verificar interfaz y SMTP local. No ejecutadas en entorno de empaquetado.

## V12 — aceptación del modal de rechazo
| Caso | Resultado esperado |
|---|---|
| Revisor elegible pulsa Rechazar | Se abre modal; estado permanece Pendiente de revisión |
| Cancelar o cerrar | No cambia motivo, estado ni correos |
| Confirmar con motivo vacío o espacios | Rechazo no ejecutado |
| Confirmar con motivo válido | Estado Rechazada, motivo, actor y fecha persistidos; nota en chatter y correo al solicitante |
| Solicitante o creador intenta decidir | Acceso denegado |
| Otro usuario decide mientras modal sigue abierto | Confirmación antigua denegada |
| Consultar Trazabilidad | Motivo de solo lectura |

Pruebas ORM V12 incluidas; pendientes de ejecutar en Odoo. Verificar modal y refresco del formulario en navegador.

## V13 — regresiones de correo
- Con 20+ revisores, configurar uno: un correo, un mensaje asociado, resto puede revisar.
- Sin configuración, deshabilitada, destinatario inactivo/sin rol/otra compañía o solicitante/creador: cero correos, no se bloquea la revisión si hay aprobadores elegibles.
- Direcciones .invalid, .test, .local, example.com y listas múltiples: no enviar. Verificar aprobación y rechazo también.
- Reintentar con misma dirección en cola/enviada: no duplicar. Cambiar responsable: cancelar aviso anterior pendiente y reintentar explícitamente.
- Migrar V12: cancelar avisos automáticos pendientes/fallidos del módulo; preservar enviados y avisos de otros módulos. No iniciar envíos durante actualización.
- Ejecutar pruebas ORM incluidas con base de pruebas y SMTP de captura; pruebas de integración pendientes.
