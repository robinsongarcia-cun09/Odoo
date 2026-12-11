# Validación candidata — 19.0.8.20.17

## Alcance
- Reporte **Acta de recibido CUN (firmada)** en el menú Imprimir de la recepción nativa `stock.picking`, con marca CUN, firma del responsable, productos y cantidades.
- Estado calculado del envío OC de la requisición: sin OC / listas / parcialmente enviadas / enviadas.
- Contadores de OC enviadas, facturas registradas y facturas pagadas. Estado de facturación separado de estado de compras.
- Indicadores con colores tipo badge en la lista de requisiciones. El resto de Odoo sigue nativo.

## Pruebas obligatorias en copia de la base
1. Actualizar módulo y abrir `CPE00077` (la misma requisición de las capturas).
2. Verificar conteo de OC activas y OC enviadas desde el evento real `cun_po_sent_at`.
3. Con cuatro OC, enviar solo dos; se espera "OC parcialmente enviadas" y contador 2.
4. Enviar las otras dos; se espera "OC enviadas" y contador 4.
5. Crear/contabilizar una factura desde una OC, comprobar contador/estado; registrar pago y validar contador pagadas sin confundir OC enviadas con pagadas.
6. Abrir una recepción de compras CUN. Sin firma, validar debe bloquear; firmar, validar y abrir **Imprimir → Acta de recibido CUN (firmada)**.
7. Verificar el logotipo CUN, recepción, OC, proveedor, productos, cantidades, usuario, fecha, observaciones y firma real en PDF.
8. Verificar que el reporte no cree otra transferencia y que las actas de firma de sede sigan independientes.
9. Revisar con usuario de compras sin permisos contables que no obtenga acceso indebido a facturas.

## Límites
No se ha ejecutado la actualización ni el renderizado QWeb contra la base Odoo 19 del usuario. La impresión y las vistas deben validarse antes de producción. El reporte se ofrece desde Imprimir; no reemplaza el albarán estándar.
