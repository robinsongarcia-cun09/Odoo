# v19.0.8.20.35 – Corrección de vistas de búsqueda Odoo 19

## Error corregido
`RPC_ERROR` en la actualización del módulo: `account.move.cun.requisition.vendor.documents.search` no es válida.

## Causa
Odoo 19 no permite atributos `string` en la raíz `<search>` ni atributos `expand` y `string` en `<group>` de las vistas de búsqueda.

## Archivos ajustados
- `views/cun_requisition_vendor_documents_views.xml`: se eliminan atributos incompatibles de `<search>` y `<group>`, conservando campos, filtros y agrupaciones.
- `views/purchase_requisition_views.xml`: se elimina `string` en `<search>`.
- `views/res_bank_views.xml`: se elimina `string` en `<search>`.
- `__manifest__.py`: versión 19.0.8.20.35.

No se cambiaron modelos, métodos, permisos, flujos, secuencias ni registros existentes.

## Prueba manual
1. Hacer respaldo de la base Odoo 19.
2. Reemplazar la carpeta completa del módulo por la de este ZIP, sin dejar archivos viejos.
3. Reiniciar el servidor Odoo.
4. Actualizar `cun_erp_provider_management` desde Aplicaciones.
5. Abrir la requisición CUN > Facturas de proveedores: comprobar búsqueda por documento, proveedor y referencia.
6. Probar filtros Facturas y Notas crédito, así como Agrupar por proveedor y Agrupar por tipo.
7. Abrir Requisiciones de compras y Bancos Portal Financiero (si está disponible) para verificar las vistas.

Nota: la sintaxis XML y un control estático pueden validarse fuera de Odoo; la carga real de vistas debe confirmarse con el servidor y la base de datos del usuario.
