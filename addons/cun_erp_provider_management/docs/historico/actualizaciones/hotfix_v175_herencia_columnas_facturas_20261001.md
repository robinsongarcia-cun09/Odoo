# Hotfix v175 — herencia de columnas del Portal de facturas

## Versión

`19.0.8.19.35`

## Error

La actualización fallaba con:

```text
El elemento
<xpath expr="//th[@name='status']/following-sibling::th[1]">
no se puede localizar en la vista principal
```

## Causa

La vista CUN heredaba:

```xml
inherit_id="account.portal_my_invoices"
```

La plantilla base `account.portal_my_invoices` termina sus encabezados en:

```text
Factura #
Fecha de factura
Fecha de vencimiento
Cantidad/Saldo por pagar
Estado
```

Las dos columnas adicionales del Portal:

- cuota pendiente;
- acción de pago;

NO pertenecen a esa plantilla base.

Son insertadas posteriormente por:

```xml
account_payment.portal_my_invoices_payment
```

Por tanto, intentar localizar `following-sibling::th[1]` desde una vista que
hereda directamente `account.portal_my_invoices` falla durante la validación
XML.

## Corrección

La vista CUN ahora hereda:

```xml
inherit_id="account_payment.portal_my_invoices_payment"
```

De esta manera las columnas insertadas por `account_payment` ya forman parte
de la arquitectura padre antes de aplicar los XPath CUN.

No se modifican importes, estados ni cálculos contables.

Solo se presentan encabezados claros:

- Saldo por pagar
- Estado
- Cuota pendiente
- Acción
