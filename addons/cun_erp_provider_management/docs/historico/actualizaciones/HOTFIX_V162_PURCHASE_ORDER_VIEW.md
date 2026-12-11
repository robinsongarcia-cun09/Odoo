# v162 - Hotfix vista Orden de compra

Versión: `19.0.8.19.22`

## Error corregido

La actualización de v161 fallaba con:

`El elemento <xpath expr="//header/button[@name='action_create_invoice']"> no se puede localizar en la vista principal`

La vista heredada del módulo usa como padre:

`purchase.purchase_order_form`

En Odoo 19, el botón `action_create_invoice` no pertenece al header de esa
vista formulario. El botón con ese nombre existe en la vista lista de órdenes
de compra, por lo que ese xpath no puede validarse contra el formulario.

## Corrección

Se elimina únicamente ese xpath inválido.

No se pierde el control CUN de facturación porque el módulo mantiene:

- `action_cun_create_vendor_bill` como botón controlado de Crear factura.
- Validación backend de Actas CUN requeridas.
- Bloqueo hasta que todas las actas seleccionadas estén firmadas por ambas
  partes.

No se modificaron las demás reglas introducidas en v161.
