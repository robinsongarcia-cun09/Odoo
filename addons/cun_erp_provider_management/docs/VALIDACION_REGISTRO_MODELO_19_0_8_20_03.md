# Corrección de registro de modelo 19.0.8.20.03

## Causa observada
Odoo no encuentra el XML ID `model_cun_requisition_price_comparison_product_choice` al cargar `security/ir.model.access.csv`.

## Corrección
Se separó `cun.requisition.price.comparison.product.choice` a `wizard/cun_requisition_price_comparison_product_choice.py` y se importó explícitamente desde `wizard/__init__.py`. No se cambiaron campos, permisos, lógica de selección ni vistas.

## Validaciones requeridas
1. Respaldar la base de prueba.
2. Detener Odoo y verificar que `addons_path` no contiene dos copias del mismo módulo bajo diferentes rutas.
3. Reemplazar el módulo en la ruta efectivamente usada y reiniciar Odoo.
4. Actualizar Aplicaciones y ejecutar actualización del módulo.
5. Verificar que la tabla de navegación de productos abre y muestra ofertas.
6. Adjudicar dos productos a distintos proveedores y comprobar conservación de precios e IVA.

Si persiste el mismo error, revisar la ruta física del `__file__` del paquete durante la carga, porque podría estar arrancando una copia diferente.
