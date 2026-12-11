# Bancos del Portal CUN — Carga manual ÚNICA (módulo v19.0.8.20.47)

## Cambios de funcionamiento
- Versión anterior (20.46): al actualizar el módulo ejecutaba `data/bank_data.xml` -> `res.bank.cun_sync_financial_portal_banks()`, recreando registros borrados.
- Versión 20.47: **se elimina la ejecución automática y el método que creaba bancos**. Odoo NO vuelve a crearlos durante futuras actualizaciones.
- Se conservan los campos `res.bank.cun_is_financial_portal_bank` y `cun_financial_portal_bank_id`, el vínculo nativo `res.partner.bank.bank_id` y todo el flujo de registro/aprobación de proveedores.
- La importación CSV es una acción administrativa **MANUAL**; no se invoca automáticamente por la actualización del addon.

## Archivos
- `01_IMPORTAR_SOLO_FALTANTES_24_RES_BANK.csv`: 24 bancos del catálogo 20.46 que no aparecen entre los **14** registros visibles en tus capturas.
- `02_CATALOGO_33_COMPARACION_NO_IMPORTAR.csv`: revisión de los 33 bancos/entidades del catálogo de código. **No importar este archivo completo** o podrías duplicar registros.

## Pasos IMPORTANTES
1. Haz respaldo de base de datos y filestore.
2. Actualiza primero el módulo a 20.47 para **desactivar la recarga automática**.
3. Abre **Proveedores CUN > Configuración > Bancos Portal Financiero** (modelo `res.bank`). Quita filtros y revisa también **Archivados en Odoo**.
4. Si ya instalaste v20.46 y se crearon los 24 faltantes automáticamente, **NO importes este CSV**; ya existen. En ese caso solo deja 20.47 instalada.
5. Si aún tienes únicamente los 14 registros de las capturas, sube `01_IMPORTAR_SOLO_FALTANTES_24_RES_BANK.csv` mediante **Importar registros**. Antes, busca los nombres para evitar duplicados. Si un banco ya existe con otro nombre histórico, no importes su fila: habilita el registro que ya existe.
6. En el asistente mapea `id` a **ID externo**, `name` a **Nombre**, `cun_is_financial_portal_bank` a **Disponible en Portal CUN**, y `cun_financial_portal_bank_id` a **ID Portal Financiero (legado)**. Verifica la vista previa; usa **Probar** antes de importar.
7. Comprueba el Portal CUN y que el banco seleccionado se conserve en `res.bank` y la cuenta aprobada en `res.partner.bank`.
8. Prueba desmarcar **Disponible en Portal CUN** y actualizar nuevamente el módulo: la casilla debe permanecer desmarcada; luego archiva un banco de prueba y verifica que no reaparezca activo.
9. NO vuelvas a importar el CSV como una forma de sincronización periódica. El CSV es un cargue inicial. Si se reimporta, Odoo puede actualizar registros asociados a los ID externos y restablecer el campo de disponibilidad.

## Observaciones
- El CSV usa ID externos estables bajo `__import__` para los registros importados; no debe confundirse con el ID Portal Financiero (legado).
- Los nombres equivalentes (por ejemplo DAVIbank/Scotiabank Colpatria) necesitan revisión humana para no duplicar bancos históricos. La fila de DAVIbank no se incluye porque en tu captura ya existe Scotiabank Colpatria con ID legado 6.
- El catálogo de código no garantiza que todas las entidades estén autorizadas y activas en Colombia a la fecha. Verifica las entidades según la política del área financiera antes de habilitarlas.
- Si se elimina un banco vinculado a cuentas, Odoo puede impedirlo por integridad de datos. Es más seguro deshabilitarlo solo para Portal CUN.

## Consulta SQL solo lectura (PostgreSQL)
```sql
SELECT id, name, active, cun_is_financial_portal_bank,
       cun_financial_portal_bank_id
FROM res_bank
ORDER BY lower(name);

SELECT lower(trim(name)) nombre, count(*) cantidad
FROM res_bank GROUP BY lower(trim(name)) HAVING count(*) > 1;
```

## Pruebas de no-regresión
- Instalar/actualizar el addon sin el CSV: no aparecen nuevos bancos.
- Importar una vez: los bancos faltantes aparecen en `res.bank`.
- Deshabilitar/archivar: actualizar el addon no cambia esas decisiones.
- Aprobar proveedor: `res.partner` y `res.partner.bank` se vinculan al `res.bank` seleccionado.
