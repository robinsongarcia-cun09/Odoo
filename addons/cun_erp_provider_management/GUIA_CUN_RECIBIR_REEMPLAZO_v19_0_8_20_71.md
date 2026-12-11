# Guía de validación — Recibir reemplazo después de una devolución

**Odoo:** 19 Enterprise, ambiente local (`localhost:1869`)
**Módulo:** `cun_erp_provider_management`
**Nueva versión:** `19.0.8.20.71` (sobre `19.0.8.20.70`)
**Ejemplo de prueba:** Orden de compra `P00074`, requisición `RQ00091`.

## Problema observado

La orden P00074 mostraba dos transferencias de Inventario en estado **Hecho**:

- `WH/IN/...` — recepción original de una silla.
- `WH/OUT/...` — devolución de esa silla al proveedor.

Como ambas estaban terminadas y la devolución se realizó sin elegir **Devolver para cambio**, faltaba una tercera operación de **Recepción de reemplazo** (`WH/IN/...`, inicialmente pendiente). La cantidad recibida de la silla era **0,00** tras devolverla.

## Solución implementada

1. **Recibir reemplazo** aparece en la orden CUN cuando existe una devolución validada al proveedor de un producto previamente recibido. También aparece al abrir ese traslado de devolución en Inventario.
2. Si ya existe un reemplazo pendiente (porque se usó **Devolver para cambio**), el botón **abre el traslado existente**, sin crear otro.
3. Si el reemplazo no fue creado al devolver, el botón utiliza el método **nativo de Odoo 19** `stock.return.picking._create_exchange(return_picking)` para generar **solo la nueva recepción**, relacionada con el `WH/OUT` ya hecho. **No genera otra devolución**.
4. La nueva recepción **no se valida automáticamente**. El responsable de Almacén registra/valida las cantidades recibidas cuando llega físicamente el bien.
5. Se contabilizan los reemplazos ya generados (pendientes y hechos) para **no duplicar cantidades**. Se impide crear un reemplazo automático si la devolución no ajustó la cantidad recibida de la OC (movimiento sin `to_refund`).
6. Las actas, firmas y comprobaciones CUN anteriores se mantienen. Las facturas y notas de crédito siguen con el comportamiento nativo de Contabilidad.

## Prueba obligatoria 1: P00074 con devolución ya validada

1. **Antes de actualizar:** respalde tu base de datos local. Confirma en `P00074` que tienes dos traslados `Hecho`, uno `WH/IN/...` y otro `WH/OUT/...` de devolución, y que **Recibido = 0,00** para la silla.
2. Actualiza el addon a `19.0.8.20.71` con la opción **Actualizar** de Aplicaciones o ejecutando la actualización del módulo desde `odoo-bin` con el entorno y base correspondientes.
3. Abre `Compras > Órdenes > P00074`. Si el usuario cuenta con permisos de Compras y la OC está lista (enviada y con actas completas), debe verse el botón **Recibir reemplazo** junto a **Devolver / reemplazar**.
4. Pulsa **Recibir reemplazo** **una sola vez**. Debe abrirse un **traslado nativo de Inventario WH/IN/...** de proveedor a almacén, todavía no validado, con la silla por reemplazar.
5. Vuelve a `P00074` y abre el botón inteligente de **Recepción**. Ahora deben existir **tres traslados asociados** (salvo rutas de almacén de varias etapas). El nuevo **WH/IN** debe aparecer en pendiente.
6. En el **nuevo WH/IN**, cuando realmente recibas la silla, indica la cantidad que llegó y pulsa el botón nativo **Validar**. Completa los datos obligatorios (número de serie/lote/firma de recepción central, si aplica).
7. Vuelve a `P00074`: para este caso completo de una silla, debe quedar **Recibido = 1,00** y conservarse el historial de recepción inicial, devolución y reemplazo.
8. Si el producto se factura por cantidades recibidas y aún no está facturado, **Crear factura** debe permitir la cantidad de silla facturable; el servicio de cableado sigue condicionado a su recibido firmado.

**Criterio de aceptación:** tres operaciones (entrada original, salida devolución, entrada reemplazo) y recepción neta final correcta, sin doble salida ni dos recepciones de cambio.

## Prueba 2: no duplicar al hacer clic dos veces

1. Con el nuevo `WH/IN` todavía pendiente, vuelve a la OC y pulsa **Recibir reemplazo**.
2. Debe abrir exactamente **el mismo** traslado pendiente, sin generar otro.
3. Tras validar completamente el reemplazo, pulsar el botón debe mostrar el traslado ya creado, no una segunda entrada.

## Prueba 3: devolución con cambio nativo desde el inicio

1. Haz una recepción de prueba para otra OC CUN de Inventario.
2. Abre la recepción validada, pulsa **Devolver** y elige la opción nativa **Devolver para cambio / Return for Exchange**.
3. Odoo crea tanto la devolución como la nueva recepción de reemplazo. Valida la devolución; deja pendiente la nueva entrada.
4. Desde la OC, **Recibir reemplazo** solo debe **abrir la entrada existente**.

## Prueba 4: devolución parcial y múltiples productos

1. Ordena y recibe varias unidades de dos bienes.
2. Devuelve solo una parte, actualizando cantidades de la OC.
3. Pulsa **Recibir reemplazo** en la devolución correspondiente; debe crear únicamente las cantidades efectivamente devueltas que no tengan recepción de cambio previa.
4. Recibe parcialmente el reemplazo y valida dejando la operación pendiente/backorder según la configuración nativa. Verifica que el mismo botón no genere una segunda entrada para las unidades ya programadas.
5. Si hay varias devoluciones independientes, el botón de la OC puede mostrar la lista de devoluciones; abre la devolución concreta y pulsa **Recibir reemplazo** en su formulario.

## Prueba 5: control de devoluciones que no actualizan la OC

Si en la devolución se desactivó la opción de **actualizar cantidades recibidas** (campo técnico `to_refund`), la entrada podría contabilizarse dos veces a nivel de cantidades de compra. Este ajuste **no crea automáticamente el reemplazo** de esa salida: solicita revisar el procedimiento original en Inventario antes de seguir.

## Precauciones

- No alterar manualmente inventario, stock.move ni purchase.order.line para «forzar» la cantidad recibida.
- No contabilizar facturas o notas de crédito ficticias para esta prueba.
- Revisar los permisos y la configuración de **tipo de devolución** del almacén: una devolución a proveedor debe permitir crear su recepción de cambio de tipo **Entrada**, desde ubicación Proveedores a Interna/Tránsito.
- Si el producto lleva lote/serie, verificar su trazabilidad en el WH/IN al validar, como exige el Inventario estándar.
- **Validación estática no equivale a prueba funcional.** Este ZIP se verificó fuera de Odoo; es indispensable probarlo sobre la base local del usuario.
