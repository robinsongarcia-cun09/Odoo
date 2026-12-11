# v178 — Proveedores nativos de Odoo en cotización

Versión: `19.0.8.19.38`

Los proveedores existentes de una Requisición CUN se seleccionan directamente
del maestro estándar `res.partner` con `supplier_rank > 0`.

El Gestor de Proveedores CUN queda para el alta/aprobación de proveedores
nuevos. Cuando un candidato nuevo gana y es aprobado, termina vinculado al
maestro nativo y el flujo continúa con RFQ/OC estándar.

Se bloquea como candidato nuevo cualquier NIT que ya exista como proveedor
nativo de Odoo.
