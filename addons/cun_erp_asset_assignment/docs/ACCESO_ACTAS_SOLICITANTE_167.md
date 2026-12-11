# Corrección de consulta y firma de actas — 19.0.1.6.7

## Incidencia
En el expediente CUN-ASIG-00014, la cuenta solicitante recibe un error de acceso a `stock.picking` al pulsar Ver acta PDF. El visor de firma devuelve Not Found porque el controlador convierte AccessError en HTTP 404. El administrador sí puede consultar el acta porque tiene permisos de Inventario.

## Solución
`_acta_preview_url` conserva `check_access('read')` antes de elevar únicamente las verificaciones de evidencia del traslado asociado al expediente y su compañía. No se entrega acceso a stock.picking al usuario. La ruta HTTP sigue autenticada y protegida por las reglas de lectura. La comprobación del traslado, series, cantidades y destino no se omite.

`action_confirm` verifica acceso al asistente y al expediente, bloquea el expediente, revalida rol, identidad, fase y evidencia, exige aceptación y firma PNG, mantiene el usuario autenticado como firmante y llama a la finalización interna del mismo expediente con permisos técnicos. La segunda firma puede pertenecer al solicitante. Si falla S3, se conserva el comportamiento transaccional anterior. No se regenera el acta definitiva previamente almacenada.

## Pruebas locales
1. Abrir CUN-ASIG-00014 como solicitante original (sin permisos de Inventario). Ver acta PDF debe mostrar el documento de entrega; Firmar recepción debe mostrarlo dentro del asistente.
2. Confirmar la firma cuando Almacén ya haya firmado. Debe quedar Bajo custodia, con ambas identidades y PDF definitivo S3. Comprobar correo inmediato y Chatter.
3. Repetir con una devolución parcial; confirmar que las otras unidades no pierden la custodia.
4. Repetir con una asignación individual, incluyendo ambas secuencias de firma.
5. Verificar que otro solicitante no pueda abrir el acta ni firmarla, tampoco con la URL directa; comprobar que stock.picking permanece inaccesible.
6. Comprobar que no se permite firmar una transferencia no validada ni una fase incorrecta. Revisar también entrega compartida sin traslado.
7. Comprobar que el administrador mantiene sus accesos anteriores y que las actas históricas se recuperan de S3.

No se requiere limpiar la base ni recrear CUN-ASIG-00014. No se necesita Codex. Pruebas de integración Odoo, QWeb, S3 y SMTP pendientes de ejecución local. No se modificaron los documentos Word históricos.
