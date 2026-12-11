# Hotfix CUN — validador de proveedores (Partner sin definir)

**Versión:** 19.0.8.20.121  
**Base:** 19.0.8.20.120  
**Componente:** `models/cun_erp_provider_migration.py`

## Incidencia reproducida

Al pulsar **Validar / Simular** sobre `cun.erp.provider.migration.batch`, la validación fallaba con:

```
NameError: name 'Partner' is not defined
```

El error ocurría en `_validate_provider()` al buscar un correo ya existente con `Partner.search()`. La variable `Partner` estaba definida en otros métodos, pero no dentro del alcance de este.

## Corrección

Se añade `Partner = self.env["res.partner"].sudo().with_context(active_test=False)` antes de la verificación de unicidad del correo. No cambia la búsqueda de proveedores ni sus reglas de identificación, NIT, ciudad, Portal, archivos, permisos o importación.

## Verificación

- Comprobación sintáctica de todos los archivos Python del ZIP.
- Comprobación de análisis XML y referencias del manifiesto.
- Comprobación estática de que el alias `Partner` se define dentro de `_validate_provider()` antes de ejecutar `Partner.search()`.

## Prueba funcional pendiente (Odoo 19)

1. Actualizar el módulo en el entorno local.
2. Abrir el mismo lote de migración que presentó el RPC_ERROR.
3. Pulsar **Revalidar** / **Validar / Simular**.
4. Verificar que se completa el análisis y se muestran errores/advertencias por proveedor, sin `NameError`.
5. No importar en producción hasta verificar el lote de prueba y los datos de origen.

Esta corrección no elimina ni modifica proveedores existentes; el error anterior provocaba rollback de la transacción de validación.
