# CUN · Recepciones y devoluciones cuantitativas de servicios — v19.0.8.20.95

## Propósito

Ampliar el flujo de compras CUN para **registrar servicios ejecutados por cantidades parciales y revertir servicios previamente aceptados**, conservando el historial firmado, la OC adjudicada y la política de facturación y actas. No se sustituye Inventario de Odoo ni se crean traslados de stock para servicios.

## Arquitectura de datos

- `purchase.order` / `purchase.order.line`: fuente comercial y cantidades nativas.
- `cun.purchase.service.movement`: cada recepción o devolución firmada, inmutable.
- `cun.purchase.service.movement.line`: cantidad de cada línea de servicio, con descripción y unidad congeladas.
- `cun.service.movement.wizard` y sus líneas: asistente transitorio para registrar cantidades, motivo y firma.
- `cun.purchase.service.receipt` (legado): **no se borra**; sus recibidos firmados se consideran línea base y siguen disponibles en PDF. No se crean nuevos recibidos de formato antiguo.
- `CunS3Service`: PDF de los movimientos nuevos guardado con clave corporativa en S3 bajo `recibos_servicio_cun` y accesible desde ruta autenticada `/cun/compras/servicio/<id>/pdf`.

## Reglas

1. Solo OC vinculadas a una **requisición CUN**, confirmadas y enviadas al proveedor. El usuario requiere grupo Compras.
2. Si la OC requiere contrato, el **Acta Inicial** debe estar firmada antes de registrar servicios.
3. Recibir: cantidad positiva, hasta el saldo pendiente de cada servicio de la OC.
4. Devolver: cantidad positiva, hasta lo previamente aceptado; motivo y firma obligatorios. Es un **reverso documental de aceptación**, no una salida WH/OUT.
5. Si el Acta Final contractual ya registra la firma CUN (`pending_provider` o `signed`), una devolución nueva no puede invalidarla silenciosamente: debe tramitarse la novedad contractual.
6. La cantidad aceptada neta es la suma de recibidos firmados **menos** devoluciones firmadas, más los recibidos de servicio legados ya firmados. No puede ser negativa ni exceder lo contratado.
7. Para servicios con `qty_received_method='manual'`, se sincroniza `purchase.order.line.qty_received` por el inverso nativo Odoo 19. No se cambia `product_qty`, `price_unit`, impuestos ni recepciones de bienes.
8. El saldo facturable de CUN se limita a cantidad neta aceptada menos cantidad ya facturada. Si una devolución afecta una factura contabilizada, **se requiere gestionar la nota de crédito del proveedor**; nunca se modifica automáticamente el documento contable.
9. Las OC contractuales siguen exigiendo Acta Final firmada por CUN y proveedor antes de facturar. Las OC sin contrato permiten facturación parcial por lo aceptado.
10. Todo movimiento tiene PDF y firma; no se permite editar ni borrar después de firmar. El historial aparece en la pestaña **Servicios CUN** de la OC.
11. Una OC cancelada que ya tenga movimientos de servicio firmados no puede reabrirse como si no hubiera tenido ejecución.
12. Los módulos nativos `stock.picking`, `stock.move`, `account.move` no se heredan ni modifican aquí.

## Ejemplo

OC CUN: 3 horas de servicio, COP 100.000/hora antes de impuestos.

| Operación | Movimiento | Neto aceptado | Pendiente | Nueva cantidad facturable (sin facturas previas) |
|---|---:|---:|---:|---:|
| Inicial | — | 0 | 3 | 0 |
| Recibir | +2 | 2 | 1 | 2 |
| Devolver | −1 | 1 | 2 | 1 |
| Recibir | +2 | 3 | 0 | 3 |

En la OC el precio total original de tres horas no se altera. La diferencia y el facturable se recalculan según las cantidades netas firmadas.

## Casos de aceptación funcional

- Servicio únicamente, sin contrato: recibe 2/3; se refleja 2 recibidas, 1 pendiente; permite factura por 2.
- Servicio únicamente, con contrato: recibe 2/3; el Acta Final sigue pendiente y bloquea la factura. Al completar 3/3 y firmar Acta Final ambas partes, factura lo aceptado.
- Mixto bien + servicio: 1 bien recibido por `stock.picking` y 2/3 servicios firmados por CUN; la cantidad y el importe de cada tipo son independientes.
- Devolución de servicio aceptado: devuelve 1 de 2; neto = 1 y pendiente = 2. Se puede volver a recibir hasta 2.
- Devolución total: devuelve lo aceptado; neto = 0, no facturable.
- Devolución de servicio ya facturado: se muestra advertencia en chatter; emitir nota de crédito según Contabilidad.
- Devolución de más cantidad que lo aceptado o recepción superior a lo pendiente: error claro, sin crear documento.
- Doble clic / dos sesiones: el servidor serializa los registros por OC y revalida cantidades antes de crear el movimiento.
- Acta Final con firma CUN ya registrada: devolución bloqueada, exige trámite contractual.
- Recibido legado firmado: sigue visible y computa su cantidad; no se replica al actualizar.
- PDF S3: consulta modal y descarga solo por personal autenticado autorizado; comprobar que no se expone URL pública del bucket.
- OC nativa no CUN: no cambia botones, movimientos ni facturas.

## Instalación

1. Respaldo completo de PostgreSQL, filestore y módulo.
2. Reemplazar el addon en el `addons_path` activo del servidor Odoo 19; comprobar carpeta exacta en la configuración, pues existen `cun_addons` y `cun_addons-1`.
3. Reiniciar Odoo y actualizar `cun_erp_provider_management`.
4. Validar que AWS S3 CUN esté configurado y con conexión funcional.
5. Ejecutar casos de aceptación anteriores antes de subir la versión a Odoo.sh.

## Limitaciones

Este paquete fue validado estáticamente; no se realizó una instalación real ni se ejecutaron envíos PDF/S3 reales en el Odoo 19 del usuario. No se cambia la contabilización de facturas ni se genera automáticamente una nota de crédito por devoluciones posteriores a la facturación. Las actas históricas mantienen su valor documental.
