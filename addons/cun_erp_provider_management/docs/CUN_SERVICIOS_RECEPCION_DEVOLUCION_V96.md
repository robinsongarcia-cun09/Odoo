# CUN · Recepciones y devoluciones de servicios — corrección v19.0.8.20.96

## Incidencia
En una OC vinculada a requisición CUN, al pulsar **Firmar y registrar** desde el asistente de recibido/devolución de servicios aparecía el error:

> No tienes permiso para modificar registros "Movimiento firmado de recibido o devolución de servicio CUN" (`cun.purchase.service.movement`).

## Causa verificada
El control de acceso del modelo mantiene la escritura deshabilitada (`perm_write=0`) para que los documentos firmados no puedan editarse. Sin embargo, justo después de crear un movimiento, el propio método `create()` intentaba escribir dos datos técnicos en ese registro: el consecutivo `CUN-SRV-...` y la clave del PDF en S3. Estas dos escrituras técnicas se ejecutaban con el usuario normal, por lo que eran rechazadas por la ACL.

## Corrección
- Se mantiene la ACL de escritura cerrada al usuario.
- Solo **dentro del método `create()`**, después de comprobar permisos de Compras y validar las cantidades, se ejecutan las dos escrituras internas con superclase y entorno de sistema (`super(CunPurchaseServiceMovement, movement.sudo()).write(...)`). No se habilita la edición de registros firmados ni se crea una acción pública de actualización.
- Las validaciones de compañía, OC, cantidades, devolución, firma, PDF y almacenamiento S3 siguen activas.

## Simplificación del asistente
Se elimina el aviso grande y se muestran menos columnas al usuario. El flujo visible queda:
1. Identificar la OC y la operación (Recibir o Devolver).
2. Indicar **Cantidad a registrar** por servicio; se muestra la cantidad **Disponible**.
3. Escribir observaciones, obligatorias solo para devolución.
4. Confirmar el nombre y los datos opcionales del firmante; dibujar la firma.
5. Pulsar **Firmar recepción** o **Firmar devolución**.

La cantidad contratada y aceptada sigue registrada internamente en el asistente para validación, aunque se oculta de la tabla. No se modifica la OC comercial original.

## Verificación funcional en Odoo 19
1. Respaldar base, filestore y addon. Actualizar `cun_erp_provider_management` a v19.0.8.20.96.
2. Abrir P00085 (o nueva OC CUN confirmada y enviada). Pulsar **Recibir servicio**.
3. Introducir una cantidad menor que la disponible. Firmar. **Esperado:** no aparece el error de acceso; se crea un movimiento `CUN-SRV-...`, se guarda su PDF en S3 y se actualiza la cantidad recibida.
4. Repetir para la cantidad restante; verificar saldo neto.
5. Pulsar **Devolver servicio**; indicar cantidad, motivo y firma. **Esperado:** se descuenta correctamente lo aceptado, se conserva el histórico y se genera su PDF.
6. Intentar recibir más de lo disponible o devolver más de lo aceptado. **Esperado:** error de cantidad claro, sin movimiento creado.
7. Comprobar con un usuario de Compras que no puede editar ni borrar un movimiento ya firmado. Comprobar que una OC nativa sin requisición CUN no muestra estas acciones.
8. Para OC con contrato, confirmar que no se omiten los requisitos de Acta Inicial y Acta Final.

## Alcance y seguridad
Cambio exclusivo al modelo de movimientos de servicio, a su asistente visual y al manifiesto. Se mantienen intactos `stock.picking`, las devoluciones nativas de Inventario, las facturas y la firma contractual.

**Límite de verificación:** se validó sintaxis y estructura del paquete, no la instalación real sobre PostgreSQL/Odoo ni el acceso real al bucket S3.
