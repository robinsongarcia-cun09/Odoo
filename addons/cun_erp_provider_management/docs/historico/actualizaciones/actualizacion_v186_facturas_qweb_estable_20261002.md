# v186 — Facturas Portal con estructura QWeb estable

Versión: `19.0.8.19.46`

La causa de la desalineación era depender de JavaScript para inferir dónde
estaban las columnas añadidas por `account_payment`.

Ahora `thead` y `tbody` se definen juntos al final de la cadena QWeb.

No se alteran cálculos contables, pagos ni cuotas.
