# Actualización Portal de Proveedores CUN v171

## Versión

`19.0.8.19.31`

## Cambios

### Actas

Se elimina `Actas contractuales` del grupo Facturación. El único acceso queda en:

`Mi cuenta > Actas`

### Cotizaciones

Se agrega `Cotizaciones CUN` como acceso permanente del sidebar:

`/my/cotizaciones`

### Sus facturas / Nuestras facturas

Odoo 19 usa la misma ruta y diferencia los dos tipos mediante `filterby`:

- `/my/invoices?filterby=invoices`
- `/my/invoices?filterby=bills`

El marcado activo del sidebar ahora compara ruta y `filterby`, evitando que
ambos menús aparezcan seleccionados al mismo tiempo.

### Próxima cuota

`account_payment` agrega dos columnas posteriores a Estado sin encabezado:
importe de próxima cuota y acción de pago.

El Portal CUN las rotula como:

- `Próxima cuota`
- `Acción`

Si aparece por ejemplo `$ 10.268,43` en rojo con `Vencida`, significa que esa
es la próxima cuota pendiente y que su fecha de pago ya pasó. No implica por sí
solo que toda la factura esté vencida.
