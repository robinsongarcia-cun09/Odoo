# Migraciones CUN — Ubicaciones pendientes y diagnóstico completo (19.0.8.20.126)

## Objetivo
En `cun.erp.provider.migration.batch` conservar las tablas **Aptos para importar** y **Con errores**, añadir **Ubicaciones pendientes** y permitir descargar un XLSX con **todos los resultados de validación**. Nunca inventar países o departamentos.

## Clasificación independiente de ubicación
- `missing_country`: falta `country_code`. El importador no puede crear un contacto sin país; la línea se bloquea y debe corregirse en el Excel.
- `invalid_country`: código de país inexistente en `res.country`: bloquea.
- `missing_state`: país existente y `state_code` vacío: se acepta como **advertencia histórica** si pasa el resto de reglas. Pendiente de actualización desde el Portal.
- `invalid_state`: estado no reconocido: verificar el resultado completo; el validador puede bloquear.
- `ok`: ubicación identificada, pero la línea puede contener otros errores independientes.

La clasificación se calcula desde `source_data` almacenado y se aplica también a lotes existentes al actualizar los campos computados. El resultado real para importar continúa definido únicamente por `result_state` de la simulación (`valid`, `warning`, `error`, `skipped`).

## Excel de la simulación
- **Diagnóstico completo** exporta todas las líneas del lote con resultado, ID, nombre, NIT, correo, país, estado, situación geográfica y mensaje integral.
- Cada pestaña de aptos, errores y ubicaciones conserva paginación independiente de 25 líneas y su propia exportación.
- No se devuelven claves S3, credenciales, tokens o `source_data` completo. Se fuerza texto literal para evitar inyección de fórmulas.
- Descarga exige autenticación, ACL y `group_cun_erp_provider_approver`; no se crean adjuntos permanentes.

## Alcance de QA
1. Abrir un lote ya validado; en Ubicaciones pendientes ver tanto registros sin país como extranjeros sin región.
2. Verificar que una línea sin país esté en **Con errores** y también en **Ubicaciones pendientes**.
3. Verificar que una línea con país y sin región pueda estar en **Aptos** con advertencia si carece de otros errores.
4. Descargar **Diagnóstico completo** y cruzar los conteos con los del lote.
5. Descargar **Ubicaciones pendientes** y comprobar que todas las filas tengan causa y mensaje completo.
6. Confirmar que `action_import_valid()` y la creación nativa de estados/ciudades permanecen sin cambios.
7. Revalidar contra los catálogos concretos del Odoo local y, después, en un staging Odoo.sh: el Excel sin conexión no puede descubrir países/estados personalizados, proveedores duplicados ni bancos del sistema destino.

## No cambia
Onboarding, aprobación, Portal, cotizaciones, contratos, actas, inventario, facturación, S3 ni evaluaciones. No se relaja la validación de identificaciones ni se habilitan usuarios Portal automáticamente.
