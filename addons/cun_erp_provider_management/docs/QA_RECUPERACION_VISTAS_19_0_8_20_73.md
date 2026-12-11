# Recuperación de vistas en Odoo 19 — CUN Provider Management 19.0.8.20.73

## Incidente abordado

Al actualizar desde la v19.0.8.20.71 a v19.0.8.20.72, Odoo falló con:

`action_cun_open_returnable_receipts no es una acción válida en purchase.order`

La v72 ya quitó el botón y su método Python, pero puede quedar temporalmente en `ir.ui.view` la vista heredada de la v71 durante la actualización. La importación de XML de v72 procesaba primero otra vista de `purchase.order`, lo que podía disparar la validación de la vista vieja y bloquear la instalación.

## Qué se corrigió

1. Mover al principio de la importación la vista `cun_stock_picking_central_signature_view`, limpiando primero el botón de reemplazo que quedó en el formulario de traslado en la versión 71.
2. Dentro de `views/cun_purchase_order_views.xml`, actualizar primero `purchase_order_form_cun_act_receive_gate`, que es donde la v71 insertaba **Devolver / reemplazar** y **Recibir reemplazo**, antes de actualizar `purchase_order_form_cun_requisition_traceability`.
3. No se vuelve a introducir ninguno de los métodos o botones de reemplazo.
4. No se modifica el flujo de facturación parcial proveniente de v72.
5. No se crean, modifican ni cancelan movimientos de inventario.

## IMPORTANTE: verificar qué carpeta está usando Odoo

El traceback indica que Odoo está leyendo desde:

`D:\ODOOENTREPITE19\server\cun_addons-1\cun_erp_provider_management\views\cun_purchase_order_views.xml`

Si actualizaste en `cun_addons` pero Odoo está usando `cun_addons-1`, cargará código antiguo. Extrae el ZIP con su carpeta raíz `cun_erp_provider_management` directamente en el **directorio activo** `cun_addons-1` (o corrige deliberadamente `addons_path` para que use solo una copia), conservando el backup de la base y del módulo.

En PowerShell, comprueba la versión cargada desde la carpeta activa:

```powershell
Select-String -Path 'D:\ODOOENTREPITE19\server\cun_addons-1\cun_erp_provider_management\__manifest__.py' -Pattern "19.0.8.20.73"
Select-String -Path 'D:\ODOOENTREPITE19\server\cun_addons-1\cun_erp_provider_management\views\cun_purchase_order_views.xml' -Pattern 'action_cun_open_returnable_receipts|action_cun_receive_replacement'
```

El primer comando debe encontrar la versión 73 y el segundo debe devolver **cero coincidencias**.

## Secuencia de prueba

1. Haz backup de la BD antes de actualizar.
2. Cierra el proceso local de Odoo 19.
3. Descomprime la versión 73 en el addon activo indicado en `addons_path`, evitando duplicados de la misma carpeta en el path.
4. Reinicia Odoo y actualiza `cun_erp_provider_management` desde Aplicaciones.
5. Abre la OC P00074 y comprueba que **no** aparecen los botones «Devolver / reemplazar» ni «Recibir reemplazo».
6. Usa **Recepción / Recibir** para los productos y **Devolver** dentro de la recepción nativa de Inventario.
7. Confirma que **Crear factura** sigue permitiendo facturar únicamente lo recibido/aceptado según las reglas CUN.
8. No valides entradas de reemplazo sobrantes creadas en pruebas previas.

Esta corrección es de orden de carga de vistas heredadas, no una migración de datos.
