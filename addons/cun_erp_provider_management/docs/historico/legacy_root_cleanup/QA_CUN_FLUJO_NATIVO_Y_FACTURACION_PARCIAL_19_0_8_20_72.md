# CUN Odoo 19 — Pruebas del flujo nativo y facturación parcial (19.0.8.20.72)

## Objetivo
Mantener exclusivamente los botones nativos de Inventario para recibir bienes y devolverlos, sin accesos CUN redundantes. Conservar el ajuste de la facturación parcial de bienes recibidos y de servicios con recibido firmado.

## Cambios frente a 19.0.8.20.71
- Retirado **Devolver / reemplazar** de la orden de compra.
- Retirado **Recibir reemplazo** de la orden y de la devolución validada.
- Eliminados los campos/métodos de CUN creados únicamente para esos atajos.
- Conservados **Recibir** (`action_view_picking`), la vista de **Recepción** (traslados) y el asistente de **Devolver** nativos de Odoo.
- Conservado **Crear factura** CUN por cantidades aceptadas pendientes, incluido el soporte para facturación parcial y servicios firmados.
- No se modifican automáticamente los traslados ya existentes al actualizar.

## Prueba 1 — Interfaz sin redundancias
1. Actualizar el módulo en una copia local de la base; refrescar el navegador.
2. Abrir la compra P00074.
3. Deben desaparecer **Devolver / reemplazar** y **Recibir reemplazo**. Deben mantenerse **Crear factura** y el botón inteligente **Recepción**.
4. **Recibir** se muestra cuando Odoo detecta una recepción pendiente y se cumplen las condiciones CUN ya existentes (OC enviada y actas completas); si no existe un WH/IN pendiente, el botón puede ocultarse como parte de la lógica estándar.
5. Dentro de una recepción validada, usar **Devolver** nativo de Inventario.

## Prueba 2 — Devolución y sustitución nativa
1. En una OC de prueba nueva, confirmar el pedido y validar WH/IN (1 unidad).
2. Desde el WH/IN validado, hacer **Devolver**.
3. Si se requiere recibir otra unidad en reemplazo, seleccionar **Devolver para cambio** (cuando Odoo lo ofrezca) al crear la devolución. Así Odoo crea el traslado de reemplazo.
4. Validar salida al proveedor; abrir el nuevo WH/IN desde **Recepción** y validarlo al recibir el bien.
5. Verificar la cantidad neta recibida. No debe generarse una segunda devolución.
6. Si se utilizó previamente **Devolver** sin cambio, Odoo no genera automáticamente un nuevo WH/IN de sustitución; esta revisión no lo crea ni modifica datos históricos.

## Prueba 3 — Facturación parcial
1. Crear una OC con 2 bienes y un servicio; fijar política del producto **Sobre cantidades recibidas**.
2. Validar recepción parcial solo de 1 bien.
3. Usar **Crear factura**. La factura borrador debe contener solamente la cantidad aceptada, sin el bien restante ni el servicio sin recibido firmado.
4. Validar una nueva recepción; crear otra factura por las cantidades nuevas (sin duplicar las ya facturadas).
5. Firmar el recibido CUN del servicio; comprobar que su cantidad facturable pueda incluirse en una factura posterior.
6. Si una unidad ya facturada fue devuelta, revisar su ajuste mediante nota de crédito de proveedor; no generar una factura negativa automáticamente.

## Prueba 4 — Integridad de datos
- Antes de instalar: copia de seguridad.
- Verificar que la misma P00074 conserva todas sus recepciones, devoluciones y facturas previas.
- En la captura previa P00074 mostraba 5 movimientos: revisar en Inventario si hay WH/IN pendientes creados al probar **Recibir reemplazo**. El módulo NO cancela ni elimina esos movimientos; se deben analizar uno por uno para evitar ingresos duplicados.

## Criterio de aceptación
- No existen los dos botones redundantes.
- El botón nativo **Recibir** funciona cuando corresponde según Odoo y los controles CUN.
- Las devoluciones se realizan desde el traslado estándar de Inventario.
- La factura parcial funciona sin facturar mercancía no recibida ni servicios sin firma.
- No se duplican ni se alteran movimientos históricos en la actualización.
