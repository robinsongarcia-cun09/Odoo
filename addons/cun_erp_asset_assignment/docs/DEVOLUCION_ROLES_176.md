# Corrección de recepción de devolución — 19.0.1.7.6

## Causa
En 1.7.5 se abría un asistente nuevo con `default_assignment_id`; el `assignment_line_id` obligatorio de sus líneas era readonly y oculto sin `force_save`. El cliente podía omitirlo al guardar. El error de campo requerido no depende del perfil de seguridad.

## Solución
`action_receive_return` comprueba el rol y la operación; `_open_for_case` crea el asistente y sus líneas con el usuario real, sin sudo, y se abre por `res_id`. Se refuerza la vista con `force_save`. La confirmación mantiene las comprobaciones de propiedad, estado, conjunto exacto de líneas, bloqueo de registros y validación nativa de Inventario. No se cambia el modelo de negocio ni se relaja el campo obligatorio.

## Roles
| Acción | Solicitante original RR. HH. | Gestor Almacén | Administrador CUN |
|---|---|---|---|
| Solicitar devolución o cambio de custodia | Sí, propias | Sí | Sí |
| Recibir físicamente y confirmar | No | Sí | Sí |
| Consultar actas y novedades | Propias | Sí | Sí |
| Firmar por Almacén | No | Según autorización | Según autorización |

El trabajador individual conserva su identidad como receptor/firmante; RR. HH. no firma en su nombre. En uso compartido el solicitante firma como receptor y un responsable autorizado distinto firma por Almacén. El gestor puede capturar presencialmente la firma individual conforme a las reglas vigentes. No se otorgan permisos de Inventario al solicitante ni se cambian grupos, ACL o reglas multicompañía.

## Prueba local
1. Actualice sin desinstalar; cierre el modal anterior. Abra CUN-ASIG-00016 y pulse Recibir devolución; use la devolución existente, no cree otra.
2. Administrador y gestor: verificar que se muestran equipos y series; confirmar estado Bueno y recepción física. Regular/Dañado exige novedad.
3. RR. HH. distinto del colaborador: iniciar devolución desde Solicitud, seleccionar bienes y confirmar; verificar operación vinculada. No debe tener Recibir devolución ni poder invocarlo por RPC.
4. Confirmar firmas, disponibilidad y acta conforme al flujo anterior. Verificar que los no seleccionados no pierdan su custodia. No abrir solicitudes ajenas con rol solicitante.

## Alcance
No se modifican registros persistentes durante la construcción del ZIP. No hay migración de datos, nuevos menús ni modificación de actas. Pruebas ORM nuevas/actualizadas no ejecutadas en ausencia de Odoo Enterprise.

## Ayuda contextual CUN
Los campos Motivo, Observaciones, Seleccionar todos, destino, estado recibido, novedad y recepción física incluyen `help` nativo. La explicación de las listas se presenta con icono de interrogación y tooltip, sin párrafos largos. Confirmar solo después de la entrega física; Regular o Dañado exige novedad. El botón Solicitud se muestra cuando el usuario es el solicitante original o pertenece a los roles operativos y hay bienes elegibles.
