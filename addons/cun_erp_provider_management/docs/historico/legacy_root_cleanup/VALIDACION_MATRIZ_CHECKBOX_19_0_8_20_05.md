# Versión candidata 19.0.8.20.05 — selección por casillas en matriz

## Alcance
Solo modalidad «Un proveedor ganador por producto». Modalidad de proveedor único intacta.
La matriz usa casillas temporales; ninguna selección cambia la adjudicación definitiva hasta pulsar «Escoger proveedores».

## Pruebas obligatorias en Odoo 19 local
1. Abrir requisición en Preparación de adjudicación, modalidad por producto, modal Comparación de ofertas.
2. Marcar una casilla para producto 1 y otra de distinto proveedor para producto 2. Comprobar que no hay cierre ni recarga del modal.
3. Marcar otro proveedor para producto 1: la marca anterior desaparece, producto 2 queda sin cambios.
4. Verificar las etiquetas inferiores con nombre de producto y proveedor, sin importes.
5. Pulsar Escoger proveedores antes de completar todas las líneas: debe bloquear e indicar faltantes.
6. Completar y pulsar Escoger proveedores. Regresa a requisición con proveedor, precio e IVA en cada línea.
7. No debe generarse OC ni aprobarse adjudicación automáticamente.
8. Cambiar a modalidad proveedor único: matriz sin casillas, botón Usar proveedor seleccionado.
9. Corregir oferta con Guardar correcciones y repetir selección; comprobar valores e impuestos mapeados.
10. Abrir requisición antigua: comprobar que no cambian sus OC, facturas y contratos.

## Limitación
No se ha ejecutado Odoo ni navegador real aquí. Requiere validar carga del asset OWL y permisos.
