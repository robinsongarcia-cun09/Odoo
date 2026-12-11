# Actualización Portal de Proveedores CUN v172

## Versión

`19.0.8.19.32`

## Menú Cotización

Cotizaciones deja de ser un acceso aislado y pasa a ser un menú independiente:

- Inicio
- Mi cuenta
- Cotización
  - Cotizaciones CUN
- Facturación

## Columnas de facturas

El módulo estándar `account_payment` agrega dos columnas después de `Estado`
sin títulos.

La primera usa:

- `next_amount_to_pay`
- `next_due_date`
- `installment_state`

Por lo tanto representa una **cuota pendiente**, que puede estar próxima o
vencida.

El Portal CUN la muestra como:

`Cuota pendiente`

y debajo del valor:

- `Vence: DD/MM/AAAA`, o
- `Vencida`

La segunda columna se rotula:

`Pago`

También se mantiene visible la referencia `FACTU/...` al hacer scroll
horizontal para no perder el contexto de la fila.
