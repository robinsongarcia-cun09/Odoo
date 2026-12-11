# v179 — Portal para proveedor nativo de Odoo

Versión: `19.0.8.19.39`

## Regla

El proveedor operativo es el nativo de Odoo:

`res.partner` activo con `supplier_rank > 0`.

El flag de expediente `cun_is_approved_provider` se conserva únicamente para
saber si el proveedor pasó por el onboarding CUN. Ya no controla:

- selección para cotización;
- acceso al Portal de Proveedores CUN;
- acceso a Cotizaciones CUN por usuario Portal;
- preparación de RFQ/OC.

## Acceso Portal

Un proveedor nativo NO recibe automáticamente un usuario Portal.

Si ya tiene un usuario Portal, verá la experiencia de Proveedores CUN.

Si no tiene usuario Portal, puede seguir participando en compras y usar el
enlace seguro de cotización enviado por CUN.

Las solicitudes de cambio CUN permanecen disponibles solo cuando existe un
expediente CUN aprobado, porque ese modelo conserva la trazabilidad de los
cambios.
