# Recepción y devolución desde la entrega original — 19.0.1.7.5

## Operación de Almacén
1. Abra la asignación original (por ejemplo CUN-ASIG-00016), no cree otra solicitud. El botón Solicitud permite seleccionar bienes y motivo, igual que antes.
2. Pulse **Recibir devolución** en la cabecera si hay una sola operación pendiente de recepción. Si hay varias, entre a Devoluciones y pulse Recibir devolución en la fila correspondiente.
3. Revise el equipo junto al colaborador. El estado inicial es Bueno; cambie a Regular o Dañado y escriba la novedad cuando corresponda. Confirme explícitamente haber recibido los equipos y comprobado sus series. Pulse Confirmar devolución.
4. El servidor ejecuta los pasos técnicos de la devolución y verifica el retorno de todas las unidades. Si hay una reserva incompleta, diferencia de series o ubicación, la operación no se cierra; Almacén revisa Inventario (botón Traslados de Inventario). No se simulan existencias. Para movimientos antiguos ya validados se verifica el traslado existente; para entrega sin traslado se verifica la ubicación. Para carga histórica sin traslado no se fabrica un movimiento; se conserva su conciliación independiente.
5. En la pestaña Devoluciones de la entrega original: Ver acta, Firmar recibido (CUN) y Firmar devolución. El colaborador firma con su usuario o presencialmente bajo supervisión según las reglas existentes; firma externa individual mediante enlace existente. Uso compartido conserva firma del solicitante y responsable de Almacén. Se conservan las identidades de operaciones anteriores.
6. Ambas firmas y el PDF definitivo en S3 cierran la devolución. Los bienes sanos y conciliados pueden volver a solicitarse; los dañados quedan bloqueados. El estado físico y la novedad son independientes por bien. Las actas se consultan desde Actas e historial y Custodia CUN en la ficha del colaborador (solo roles autorizados).

## Implementación y compatibilidad
- Se conserva `return_parent_id`, `return_case_id`, los expedientes internos, S3 y la separación técnica por operación. El usuario no necesita entrar al formulario completo de otro consecutivo; los registros internos quedan como evidencia. Los enlaces de correo nuevos y el panel apuntan a la entrega original. Los enlaces antiguos pueden seguir apuntando al registro técnico; su acción Volver a la asignación original sigue disponible.
- El listado de pendientes muestra asignaciones originales con operaciones pendientes. El KPI mantiene el número de operaciones filtradas; varias devoluciones de una misma asignación aparecen en una sola fila. No hay nuevos menús.
- Se agregan dos campos por línea de devolución (`return_received_condition`, `return_received_note`) protegidos en servidor y un asistente transitorio de inspección de acceso exclusivo de gestor. El campo general `return_condition` conserva la peor condición por compatibilidad; cada registro patrimonial usa la condición individual y, para devoluciones históricas, el estado anterior general. No se modifica el contenido S3 ya firmado. Los estados, roles y firmas se validan como antes. La transferencia se valida con `stock.picking.button_validate` y se exige que termine `done`; no se ignoran asistentes nativos que indiquen que la operación no concluyó.
- Las devoluciones individuales y compartidas, los cambios de custodia y las devoluciones parciales conservan su formalización previa. En cambio de custodia se sigue creando la nueva asignación vinculada después de cerrar la devolución; no se implementa acta única en esta versión.

## Pruebas locales pendientes
| Caso | Resultado esperado |
|---|---|
| CUN-ASIG-00016 con devolución interna CUN-ASIG-00017 | Recibir devolución desde la cabecera, no crear una nueva operación. |
| Devolver un equipo bueno | Confirmar sin novedad; traslado completo, dos firmas, acta, equipo disponible si está conciliado. |
| Regular o dañado sin novedad | Bloqueado hasta escribir novedad. |
| Dos equipos: uno bueno y otro dañado | El sano puede liberarse tras firmas; el dañado permanece no disponible; ambos estados se reflejan en acta. |
| Devolución parcial | Equipos no seleccionados conservan custodia; acta original inalterada. |
| Retorno con reserva incompleta o distinta serie | Error claro y sin cierre de devolución; revisar traslado. |
| Compartido sin movimiento | Verificación física y acta; no crea picking. |
| Solicitante | No puede registrar recepción de Almacén, pero puede revisar y firmar si está autorizado. |
| Varias devoluciones de una asignación | KPI conserva cantidad de operaciones; listado abre una sola asignación original. |
| Empleado | Custodia CUN muestra asignaciones originales con historia, novedades y actas. |
| Cambio de custodia | Mantiene la devolución formalizada y la nueva asignación vinculada. |

## Validación
Sintaxis Python, XML, CSV, manifiesto y pruebas independientes JS del panel ejecutadas. Pruebas ORM añadidas para retorno nativo con daño y retorno compartido de estados mixtos; no se han ejecutado sin una instancia Odoo Enterprise. No se han modificado bases de datos, registros existentes, S3 ni servidores de correo durante la construcción del ZIP.
