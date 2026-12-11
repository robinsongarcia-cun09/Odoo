# v19.0.8.20.50 - Reparación controlada de bancos CUN

- Retoma la versión 20.48, conservando el flujo de migración de proveedores.
- No hay carga automática de bancos durante instalación o actualización.
- En `res.bank.create()` se bloquean creaciones duplicadas desde el portal CUN o CSV con campos CUN, incluyendo registros archivados. El control de nombre es deliberadamente conservador.
- La limpieza de duplicados existentes NO ocurre durante la instalación: ejecutar por separado el script SQL **solo en una copia de QA** tras realizar respaldo.
- El script enlaza IDs externos anteriores (`__import__.cun_bank_portal_*`) a los registros conservados, para una reimportación de prueba con `id,name`.
- El script omite coincidencias que tienen BIC, ID histórico o relaciones externas contradictorias; esos casos requieren revisión manual.

## Pruebas de regresión
1. Actualizar el módulo y confirmar ausencia de RPC_ERROR.
2. Crear banco nuevo desde Bancos Portal Financiero; confirmar en `res.bank`.
3. Repetir el mismo nombre desde CUN; debe bloquearse con mensaje explícito.
4. Desmarcar Disponible en Portal CUN, actualizar módulo: debe seguir deshabilitado.
5. Importar CSV de dos columnas generado por el SQL; repetir; cantidad de bancos permanece igual.
6. Verificar las cuentas históricas de proveedores en `res.partner.bank`, las solicitudes y los cambios de banco.
