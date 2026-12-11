# CUN – Corrección de cancelación y estado comercial de facturas (19.0.8.20.131)

**Fecha:** 30/11/2026  
**Base:** 19.0.8.20.130  
**Ambiente de validación:** Odoo 19 Enterprise, `localhost:1869`.  
**Caso reportado:** OC P00092, factura borrador asociada, `RPC_ERROR` en `account.move.button_cancel`.

## Diagnóstico técnico verificado

En `models/cun_purchase_order.py`, `_cun_refresh_after_invoice_change()` invocaba dos métodos inexistentes en Odoo 19:

- `purchase.order.line._compute_qty_to_invoice()`
- `purchase.order._compute_invoice_status()`

El núcleo nativo de Odoo 19 implementa `_compute_qty_invoiced()` para **ambos** campos `qty_invoiced` y `qty_to_invoice`, y `_get_invoiced()` para `invoice_status`.

**Diferencia funcional:** Odoo 19 contempla facturas de proveedor en **borrador** dentro de `qty_invoiced`. El estado `invoice_status='invoiced'` puede resultar de un borrador, aunque todavía no exista asiento contable publicado. Esto es comportamiento del estándar, no prueba de que el documento esté contabilizado.

## Cambio aplicado

1. La rutina de cancelación/eliminación ejecuta los métodos nativos existentes de Odoo 19, sin SQL ni modificación del importe o estado de factura.
2. Nuevo campo exclusivamente informativo `purchase.order.cun_billing_state`:
   - `not_billed`: **Sin factura**.
   - `draft`: **Factura en borrador**.
   - `partial`: **Facturación parcial** (al menos una factura contabilizada, cantidad contratada todavía no cubierta).
   - `partial_draft`: **Facturación parcial y borrador**.
   - `invoiced`: **Totalmente facturado** (cantidad de cada línea cubierta por facturas **contabilizadas**, neta de notas de crédito vinculadas a líneas). Si una nota crédito contabilizada no tiene vínculo a líneas de OC, el campo permanece conservadoramente en parcial hasta verificarla.
   - `cancelled`: **Factura cancelada** (sin borradores ni facturas contabilizadas vigentes).
3. La etapa visible de la OC CUN usa `cun_billing_state` y no anuncia **Completado** con una factura en borrador; usa **Factura en borrador**. Se conserva el estado nativo de Odoo para calcular las cantidades a facturar y habilitar botones, evitando dobles facturas.
4. En la lista de OC de requisición se usa el estado comercial CUN, en vez de mostrar al usuario el `invoice_status` nativo que considera borradores.
5. La etiqueta técnica visible *Cun Supplier Eval Complete* cambia a **Evaluaciones CUN completas**. Se conservan nombres de campos y métodos Python en inglés.
6. En el tablero de requisición se diferencia **Facturas en borrador** de facturas contabilizadas; el estado de pago total requiere cobertura contabilizada completa.

## Cambios expresamente excluidos

- No modificar ni cancelar las encuestas CUN ya finalizadas por eliminar/cancelar una factura. La tercera encuesta **Evaluación Final – Compras** se conserva tal como se definió en el Word de gaps.
- No alterar contratos, Actas CUN, firmas, AWS S3, inventario, lotes/seriales, usuarios Portal ni `no_reset_password=True`.
- No modificar contabilidad nativa ni controlar permisos contables desde Compras. Cancelaciones de facturas contabilizadas o notas de crédito siguen el flujo y las reglas de Odoo.

## Pruebas aisladas realizadas

Se ejercitó el cálculo del nuevo indicador comercial con los siguientes estados: sin factura, borrador completo, publicada completa, publicada parcial, mezcla de publicada y borrador, cancelada, cancelada y reemplazada por borrador, reversión parcial y total mediante líneas de crédito. Las nueve comparaciones del resultado fueron correctas.

La rutina de cancelación se verificó contra los nombres de métodos de la rama oficial Odoo 19. También se comprobaron sintaxis de Python, parseo de XML e integridad del ZIP.

## QA manual obligatoria antes de Odoo.sh

1. Abrir **P00092** con factura **Borrador**: la etapa debe mostrar **Factura en borrador**, nunca **Completado**; en la lista de OC también.
2. Cancelar el borrador con **Cancelar**: no debe producir `AttributeError`; la OC debe mostrar **Factura cancelada** y el saldo pendiente de facturar según las cantidades recibidas.
3. Desde la misma OC, usar **Crear factura** nuevamente: debe generarse un solo borrador nuevo sin reutilizar la factura cancelada.
4. Verificar que la evaluación final CUN (85/100 del caso) conserve nota, responsable y fecha luego de la cancelación o eliminación de borrador.
5. Contabilizar un borrador: comprobar **Totalmente facturado** solamente cuando todas las líneas de la OC estén cubiertas por cantidades realmente contabilizadas; si es parcial, **Facturación parcial**.
6. Crear y validar nota crédito con devolución para comprobar que el estado no presente un total incorrecto.
7. Repetir con OC contractual para verificar Acta Inicial y Acta Final. **Nunca** modificar los hitos contractuales como consecuencia de este arreglo visual.
8. Abrir una OC estándar ajena a CUN: estado de facturación y acciones nativas intactas.

**Limitación:** estas pruebas de integración no pueden ejecutarse desde el entorno de generación del ZIP porque no hay conexión con el servidor local de Odoo ni su base PostgreSQL.

**Referencias del núcleo Odoo 19:** `addons/purchase/models/purchase_order.py` (`_get_invoiced`) y `purchase_order_line.py` (`_compute_qty_invoiced`).
