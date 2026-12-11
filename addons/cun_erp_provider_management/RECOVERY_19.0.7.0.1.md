# Recovery 19.0.7.0.1

## Incidente

La versión 19.0.7.0.0 impedía cargar el registry de Odoo 19 por un import
incompatible dentro del módulo de migración.

## Corrección

- Se elimina el import incompatible desde `odoo.modules.module`.
- Se utiliza `odoo.tools.file_path`, disponible en Odoo 19.
- La resolución del XSD ocurre únicamente cuando se valida un XML.
- Si el XSD falta o no puede abrirse, se devuelve `ValidationError` en la
  operación de migración; el registry de Odoo no debe caer por eso.
- No hay cambios funcionales adicionales de migración.
- No se requiere SQL manual para recuperar Odoo.

## Recuperación

1. Detener Odoo.
2. Reemplazar completamente la carpeta del módulo por esta versión.
3. Eliminar `__pycache__` del módulo si existe.
4. Ejecutar actualización del módulo con `--stop-after-init`.
5. Iniciar Odoo normalmente.
