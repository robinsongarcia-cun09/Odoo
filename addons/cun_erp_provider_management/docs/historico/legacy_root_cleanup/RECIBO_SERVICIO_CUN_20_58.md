# Cambio v19.0.8.20.58 — Recibir servicio (independiente de Inventario)

## Qué se agregó

- Se conserva **Recibir** nativo de Odoo para bienes y `stock.picking`. No se modifica su implementación.
- La Orden de compra CUN con líneas de tipo `service` muestra **Recibir servicio** junto a las acciones de recepción. No aparece en OC sin servicios.
- **Recibir servicio** crea una sola constancia permanente `cun.purchase.service.receipt` por OC (restricción de unicidad en PostgreSQL). El segundo acceso abre la misma.
- Se registran: OC, Requisición, proveedor, servicios, cantidades, observaciones, usuario, hora y firma del receptor.
- **Firmar y registrar recibido** conserva un **PDF adjunto** al registro de recibido y al chatter de la OC; después el documento queda inmutable.
- Al firmar se actualizan solamente las cantidades `qty_received` de servicios con recepción manual. No se crea `stock.picking` para servicios.
- La firma de Actas Inicial/Final contractuales **no** certifica por sí sola recepción de servicios; el botón CUN de facturar exige el recibido firmado si la OC tiene servicios.
- El botón nativo **Recibir** mantiene su lógica original para productos.

## Prueba local de regresión en Odoo 19

1. Respaldar la base local, sustituir el addon, reiniciar Odoo y actualizar módulo a `19.0.8.20.58`.
2. OC CUN confirmada y enviada con **solo bienes**: comprobar que **Recibir** funciona como antes y **Recibir servicio** no aparece.
3. OC CUN confirmada y enviada con **solo servicios**: comprobar que aparece **Recibir servicio**, abrirlo, ver servicios, dibujar firma, registrar y descargar el PDF.
4. Volver a pulsar **Recibir servicio**: tiene que abrir el **mismo** registro firmado, no crear otro; bloquear modificaciones y borrado.
5. Revisar mensaje en el chatter de la OC, datos de firmante y PDF adjunto.
6. OC mixta productos + servicios: ambos botones; **Recibir** funciona con `stock.picking` nativo y **Recibir servicio** con la constancia separada. No registrar servicio sin firma.
7. Verificar que **Crear factura** de CUN rechaza servicios sin recibido firmado y que luego de la firma, si también se han cumplido las condiciones de Inventario/Actas, permite continuar según las políticas de facturación de Odoo.
8. Verificar que firma de Acta Inicial/Final no modifica `qty_received` de servicios manuales antes del nuevo recibido (en nuevas pruebas).
9. Probar sin PDFs generados (wkhtmltopdf no disponible): debe informar error y revertir la firma para evitar constancias sin PDF.

## Límites

- Un recibido **completo** de servicios por OC, sin recibos parciales; así se solicitó.
- La firma es la del **responsable interno** CUN. No se solicita firma de proveedor en este paso.
- Un único recibido **de servicio** no reemplaza las recepciones nativas de productos; en órdenes mixtas pueden coexistir ambos documentos.
- El cambio se ha verificado de manera estática (Python/XML/estructura), no instalado en la base local del usuario.
