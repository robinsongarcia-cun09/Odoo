# Ajuste visual: ayuda discreta en migraciones CUN (19.0.8.20.122)

## Solicitud
Eliminar el aviso informativo azul que ocupa espacio en el formulario de migración y respetar el patrón de ayuda contextual mediante iconos.

## Cambios
- Se retiró exclusivamente el bloque `alert alert-info` de `views/cun_erp_provider_migration_views.xml`.
- Se añadió ayuda nativa (`help`) al campo `file_data` (Archivo de migración), que Odoo presenta con su icono contextual junto a la etiqueta.
- Se mantiene el icono de ayuda ya presente en `validate_s3`.
- La información esencial acerca de validación, documentos, NIT, ciudades, portal, idioma y bancos permanece en el tooltip de Archivo de migración; no se muestra permanentemente.
- Sin cambios en métodos de validación/importación, restricciones, permisos, modelos funcionales, compras, contratos ni S3.

## Validación pendiente
Actualizar el módulo en Odoo 19 y confirmar que el aviso azul desaparece, que el icono se muestra y su tooltip aparece al pasar el cursor.
