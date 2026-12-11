# Pruebas manuales CUN — versión 19.0.8.20.29

## Alcance

- La acción **Facturas de proveedores** de la requisición muestra facturas `in_invoice` y las notas crédito de proveedor `in_refund` que revierten esas facturas (`reversed_entry_id`).
- El listado incluye el tipo de documento, número, proveedor, factura revertida, referencia y monto firmado, con total neto.
- El contador de documentos originales de compra y el de notas crédito son distintos. El botón muestra la cantidad de facturas originales y avisa de la existencia de notas crédito.
- Una factura totalmente revertida mediante nota crédito contabilizada no debe contarse como pagada, aunque Odoo la señale como 'Pagado' debido a conciliación contable.
- La selección de proveedores, OC, flujo de aprobación, recepción firmada, generación de notas crédito y datos contables **no** se modifican.

## Caso A — Factura totalmente revertida

1. Abrir `CPE00077`, que tiene cuatro OC.
2. Pulsar **Facturas de proveedores**.
3. Comprobar que aparecen `FACTU/2026/10/0011` y `RFACTU/2026/10/0001`, si siguen siendo los documentos existentes.
4. La NC debe mostrar `Tipo = Nota de crédito de proveedor` y `Factura revertida = FACTU/2026/10/0011`.
5. Los importes de ambas entradas deben presentar signos opuestos y su suma debe dar 0.
6. El botón **Estado de pagos** no debe contar la factura totalmente revertida como una factura efectivamente pagada. Deberá indicar la compensación por nota crédito si no hay otras facturas activas.
7. La lista de facturas pagadas no debe incluir la factura totalmente revertida.

## Caso B — Nota crédito parcial

1. Crear en una copia de pruebas una factura y nota crédito por parte del importe.
2. La lista debe mostrar ambos documentos.
3. El estado del importe pendiente y el pago del saldo se siguen manejando con la contabilidad nativa. No debe marcarse una factura como totalmente revertida si queda importe sin compensar.

## Caso C — Factura sin notas crédito

1. Abrir una requisición con factura contabilizada y sin NC.
2. La lista debe contener solo la factura; el botón no debe mostrar una nota crédito inexistente.
3. Los conteos previos deben mantenerse.

## Verificación de UX

- Los tres botones siguen en la franja superior, **sin duplicación**.
- Los botones son ligeramente más pequeños, con título, contador y subtítulo legibles.
- La matriz de ofertas y las vistas de OC permanecen sin cambios.

## Restricciones de la validación

La prueba funcional en Odoo 19 local es necesaria: esta entrega no ha sido ejecutada contra la base real. La etiqueta nativa 'Pagado' de una factura reconciliada por NC no se altera en contabilidad; únicamente el indicador CUN diferencia la compensación por NC.
