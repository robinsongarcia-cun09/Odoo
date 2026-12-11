# CUN · Ajustes de gaps de Compras — 19.0.8.20.128

**Fuente funcional:** `Ajuste de gaps proveedores.docx` (27-11-2026).
**Alcance:** órdenes de compra derivadas de requisiciones CUN. No modificar ni ampliar el acceso de usuarios Portal, los registros de proveedores ni la configuración `no_reset_password=True`.

## 1. Encuestas CUN

- La columna **No aplica** se retira de las interfaces de preguntas y respuestas. Todos los ítems de las nuevas respuestas requieren nota entre 1 y 5. Los valores históricos N/A se conservan en las encuestas ya finalizadas (auditoría inmutable).
- Al pulsar **Crear factura**, primero se genera el borrador nativo de Odoo. Luego, si está activada y pendiente la tercera encuesta (**Evaluación Final – Compras**, evento `invoice_created`) y el comprador es su evaluador, se abre el modal. Guardarla devuelve a la acción nativa de facturas sin generar una segunda factura.
- Si el borrador o la factura se cancela o elimina **después de diligenciar la tercera encuesta**, esta NO se anula ni se reactiva. Se conserva nota, fecha y responsable. La anulación por devolución **total** de mercancía permanece como una situación separada, según el ciclo CUN ya implementado.
- El comprador puede responder encuestas pendientes desde **Evaluaciones CUN** si cerró el modal accidentalmente. Las demás evaluaciones y sus bloqueos conservan su comportamiento.
- Etiquetas principales de evaluación en español; ayuda contextual breve, sin panel azul.

## 2. Seriales en Inventario

- Restaurar `stock.move.lot_ids` en la tabla **Operaciones** con el widget nativo Odoo de etiquetas para mostrar varios seriales ordenados de manera legible.
- Se conserva el cálculo `cun_serial_status` para resaltar serial obligatorio y se mantiene el bloqueo de validación cuando faltan series; no se obliga a capturar un serial en un producto sin seguimiento.
- La captura, numeración de lotes/series, transferencias y devoluciones siguen siendo nativas de Inventario.

## 3. Estado de facturas y servicios

- En la cancelación o eliminación de la factura se vuelven a evaluar `qty_invoiced`, `qty_to_invoice` y el estado **invoice_status** de la OC CUN mediante cómputos nativos Odoo; se conserva el documento cancelado en la auditoría.
- Cuando existe una factura vigente relacionada con un recibido ya firmado, el paso operativo CUN pasa a **Factura pendiente**, en vez de anunciar que esa parte debe recibirse de nuevo.
- **Recibir servicio** no se ofrece ni se ejecuta si existe alguna factura vigente sobre esa OC, para impedir duplicidades.
- Si se cancela/elimina la última factura y hay una cantidad de servicios aún **no aceptada**, se habilita su recepción normal.
- Si se cancela/elimina la última factura y el servicio ya estaba **completamente aceptado**, se habilita una nueva **confirmación documental firmada**: no suma cantidades nuevas y no altera actas contractuales previas; usa el mismo sistema PDF y S3 de la constancia existente. Se registra como `operation=revalidate`, nunca como nueva aceptación cuantitativa.
- Si hay facturas contabilizadas, sus anulaciones y notas de crédito se hacen con las herramientas nativas de Contabilidad; este cambio no revierte pagos ni crea créditos automáticamente.

## QA manual obligatoria en localhost:1869

1. OC con contrato: verificar envío, Acta Inicial, recepción, Acta Final y facturación. La nueva ventana de evaluación debe abrirse después de crear el borrador y NO eliminar dicho borrador.
2. Cancelar borrador y volver a facturar: estado **Facturación** ya no debe quedar **Totalmente facturado**, y la encuesta finalizada de Compras debe conservar fecha y nota originales. No crear un segundo `cun.supplier.evaluation` para la misma fase de OC.
3. Eliminar borrador: mismo comportamiento, con saldo facturable y trazabilidad intactos.
4. Servicio 1/1 firmado + factura borrador: **Recibir servicio** inactivo. Cancelar factura: **Recibir servicio** abre confirmación documental nueva; guardar produce PDF en S3; `qty_received` sigue en 1/1.
5. Servicio parcialmente recibido + factura vigente: no duplicar cantidad recibida; tras cancelar la factura permite recibir solo cantidad pendiente.
6. Bien serializado: 5 seriales deben verse como etiquetas y el campo debe expandirse; sin serial debe resaltarse e impedir validación.
7. Devolución total: prevalece la regla previa de reinicio de evaluaciones por **devolución**, no por cancelación de factura.
8. OC ajena a CUN: sin cambios de comportamiento.

**Restricción de entrega:** comprobación de sintaxis Python/XML no sustituye estas pruebas integradas, ni valida calidad de conexión AWS S3 o la contabilización efectiva.
