# Actualización Portal de Proveedores CUN v172

## Versión

`19.0.8.19.32`

## 1. Cotizaciones como menú independiente

El acceso `Cotizaciones CUN` deja de aparecer como un enlace aislado y pasa a
ser un grupo de navegación independiente:

```text
Cotizaciones
└─ Cotizaciones CUN
```

Se conserva la ruta existente:

`/my/cotizaciones`

No se modifica la lógica de cotización.

## 2. Columnas del Portal de facturas

La tabla estándar de Odoo define:

- Factura #
- Fecha de factura
- Fecha de vencimiento
- Saldo por pagar
- Estado

El addon estándar `account_payment` agrega dos columnas sin encabezado:

- importe de la siguiente cuota (`next_amount_to_pay`);
- acción de pago.

En v172 se rotulan server-side como:

- `Cuota pendiente`
- `Acción`

La columna `Cantidad por pagar` se renombra visualmente a `Saldo por pagar`.

## 3. Significado de Cuota pendiente

`Cuota pendiente` NO es necesariamente el total de la factura.

Es el importe de la siguiente cuota que Odoo determina para pago.

Cuando la cuota ya superó su fecha de pago se muestra:

`Cuota vencida`

Ejemplo:

```text
Saldo por pagar: $ 41.073,73
Estado: En espera del pago
Cuota pendiente: $ 10.268,43
                 Cuota vencida
```

Esto significa que el saldo total aún pendiente es $ 41.073,73 y que dentro de
ese saldo existe una cuota de $ 10.268,43 cuya fecha de pago ya venció.

No se cambian cálculos contables ni estados; solo se hace explícita la
información estándar de Odoo.
