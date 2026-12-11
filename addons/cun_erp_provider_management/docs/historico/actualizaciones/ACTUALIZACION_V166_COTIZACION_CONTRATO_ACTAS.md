# v166 - Cotización ampliada + Contrato de compra + Actas

Versión: `19.0.8.19.26`

## Cotización
- Lugar de entrega CUN: sede estándar HR, área del solicitante y dirección de entrega.
- Validez mínima de oferta y garantía mínima exigida.
- Proveedor registra validez ofrecida, término de pago estándar Odoo, plazo de entrega, transporte/cargue/descargue, garantía, cobertura, centro técnico, mantenimiento preventivo, distribuidor autorizado y tipo de garantía.
- Valor total en letras se calcula automáticamente.
- Todos los campos se incorporan al PDF oficial y al **Comparador Cotizador**.

## Orden de compra
- El plazo ofrecido por el ganador se aplica a `date_planned` de las líneas.
- El término de pago ofrecido se copia a la OC.
- El correo de la OC informa plazo y lugar de entrega.

## Contrato de compra estándar Odoo
- Se usa `purchase.requisition` / Contrato de compra estándar de Odoo.
- Desde la OC CUN aparece `Crear contrato de compra`.
- El sistema crea un acuerdo tipo Orden abierta, copia proveedor, moneda y líneas, lo confirma y lo vincula a la misma OC.
- Acta Inicial solo se habilita con un Contrato de compra confirmado.
- Acta Final continúa seleccionada por defecto en nuevas OC CUN.

## Enviar OC CUN
- Siempre adjunta el PDF estándar de la OC.
- Las Actas tienen flujo de firma/envío independiente.
- Si al enviar/re-enviar la OC existen Actas seleccionadas ya firmadas por ambas partes, se adjuntan como evidencia.

## PDF de Actas
- Texto fijo y dinámico se codifica mediante entidades HTML ASCII para evitar caracteres mojibake en wkhtmltopdf.
- Acta Inicial usa el número del Contrato de compra confirmado como referencia contractual.
