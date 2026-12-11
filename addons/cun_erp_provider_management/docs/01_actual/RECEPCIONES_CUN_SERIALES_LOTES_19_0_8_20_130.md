# Recepciones CUN: visualización de seriales y lotes (19.0.8.20.130)

## Incidencia
En WH/IN/00067, el operador registró `CUN-LOT-ASUS-B1-545645` en **Operaciones > Detalles**. La tabla principal continuaba vacía porque el campo Odoo `stock.move.lot_ids` depende de lotes ya vinculados por `lot_id`; durante la recepción se permite el valor pendiente `stock.move.line.lot_name`. La configuración anterior dejó `cun_serial_status` como otra columna, aunque estaba marcado `invisible`, y no representó `REQUERIDO` en la misma celda.

## Corrección
* La columna visible **Números de serie / lote** usa `cun_serial_display`, calculado desde líneas nativas de movimiento (`lot_id.name` o `lot_name` con cantidad positiva). Seriales/lotes distintos se muestran ordenados en etiquetas usando `web.TagsList`, componente nativo de Odoo.
* En la misma celda se muestra **REQUERIDO** rojo si falta cubrir una cantidad recibida de un producto con seguimiento por número de serie o lote. Se oculta al completar todos los números.
* Se evita la columna extra de estado usando `column_invisible="True"`. La columna nativa `lot_ids` se mantiene para transferencias fuera del flujo de requisición CUN.
* Para los seriales se exige uno distinto por unidad; para lotes se admite una cantidad mayor por lote. Se conserva el bloqueo en `button_validate` y `_action_done`, el wizard de Detalles y la firma CUN.
* No se cambian proveedores, S3, actas, contratos, facturación, ni `no_reset_password`.

## QA local obligatoria
1. En WH/IN/00067, con lote válido y cantidad 1, guardar Detalles: visualizar **CUN-LOT-ASUS-B1-545645** como etiqueta sin texto OK ni columna de estado.
2. Borrar el lote/serial en Detalles con cantidad positiva: debe verse **REQUERIDO** rojo en la misma columna y bloquear Validar.
3. Dos unidades serializadas: registrar una; debe verse **REQUERIDO** y una etiqueta. Registrar segunda; debe desaparecer REQUERIDO y verse dos etiquetas individuales.
4. Producto por lote con cantidad 2 y lote asignado a las 2 unidades: una etiqueta, sin REQUERIDO.
5. Producto sin seguimiento: sin REQUERIDO. Transferencia no CUN: mantener visual Odoo.
6. Verificar la firma, devoluciones y recepciones parciales antes de desplegar en Odoo.sh.

**Estado:** validaciones estáticas; pendiente ejecución transaccional y visual contra Odoo 19 Enterprise.
