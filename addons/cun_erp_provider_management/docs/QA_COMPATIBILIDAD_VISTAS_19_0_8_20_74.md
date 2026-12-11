# CUN Provider Management — recuperación de actualización 19.0.8.20.74

## Causa real del RPC_ERROR

Al intentar actualizar desde las versiones 19.0.8.20.70/71 a la 72/73 se quitaron
campos y métodos Python de botones personalizados antes de que Odoo reemplazara
las vistas anteriores guardadas en `ir.ui.view`. Odoo valida las vistas existentes
*durante* la actualización y encuentra campos ausentes, aunque el nuevo archivo XML
ya esté limpio. Primero falló `action_cun_open_returnable_receipts` y luego
`cun_has_done_stock_receipts`. El problema no se resuelve solo reordenando XML.

## Corrección 74

- Añade `models/cun_legacy_view_compat.py`, importado desde `models/__init__.py`.
- Restaura como compatibilidad 3 campos computados que siempre devuelven `False`:
  `cun_has_done_stock_receipts`, `cun_has_cun_supplier_returns`,
  `cun_is_supplier_return_for_cun`. Esto mantiene ocultos los botones viejos.
- Conserva nombres de 3 métodos de acciones legadas para la validación de vistas;
  si se invocan directamente solo muestran un mensaje. NO crean ni modifican inventario.
- Los XML entregados NO contienen botones "Devolver / reemplazar" o "Recibir reemplazo".
- Se conservan `Recibir` nativo y la facturación parcial CUN ya implementada.
- No se manipulan datos, pagos, órdenes, facturas ni traslados de Inventario.

## Instalación (Windows — Odoo 19 local)

1. **Antes de instalar:** copia de seguridad de la base y del directorio del módulo.
2. Detener Odoo. Verificar que `addons_path` no apunte a dos copias distintas del
   mismo addon. En los errores recientes la carga se hace desde:
   `D:\ODOOENTREPITE19\server\cun_addons-1\cun_erp_provider_management`.
3. Extraer el ZIP sobrescribiendo la carpeta activa completa. No dejar una segunda
   carpeta `cun_erp_provider_management` anidada.
4. Comprobar en PowerShell:

   ```powershell
   $mod = 'D:\ODOOENTREPITE19\server\cun_addons-1\cun_erp_provider_management'
   Select-String "$mod\__manifest__.py" -Pattern '19.0.8.20.74'
   Test-Path "$mod\models\cun_legacy_view_compat.py"
   Select-String "$mod\models\__init__.py" -Pattern 'cun_legacy_view_compat'
   Select-String "$mod\views\cun_purchase_order_views.xml" -Pattern 'action_cun_open_returnable_receipts|action_cun_receive_replacement'
   ```
   Las tres primeras verificaciones deben ser correctas; la última NO debe encontrar resultados.
5. Arrancar Odoo y actualizar el módulo desde Aplicaciones.
6. Abrir P00074: no deben verse los botones redundantes. `Recibir` nativo solo
   aparece cuando hay una recepción apropiada en Inventario. `Crear factura`
   conserva la facturación parcial.
7. Antes de validar otro WH/IN, comprobar los traslados creados por las versiones
   anteriores: una orden puede conservar recepciones de reemplazo pendientes.

## Pruebas de aceptación

- La actualización se completa sin errores de vista por miembros legados.
- No reaparecen los botones "Devolver / reemplazar" o "Recibir reemplazo".
- Se puede abrir Recepción y devolver desde el asistente nativo de Odoo.
- La factura parcial no se rompe y no factura bienes que siguen sin recibirse.
- No se modifican ni duplican traslados como efecto de instalar el módulo.

## Si aún falla

Copiar el NUEVO `ParseError` completo, en especial el XMLID, nombre de la vista,
la línea y el campo/método señalado. No borrar `ir.ui.view` ni aplicar SQL a la
base de producción para forzar la actualización.
