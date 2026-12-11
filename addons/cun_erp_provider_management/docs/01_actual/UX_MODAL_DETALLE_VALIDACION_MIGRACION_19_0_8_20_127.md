# CUN – Ajuste UX detalle de validación – v19.0.8.20.127

Fecha: 2026-11-27  
Módulo: `cun_erp_provider_management`  
Alcance: **exclusivamente presentación de errores y advertencias en el modal** `cun.erp.provider.migration.line.form`.

## Incidencia
En la ventana «Detalle de validación CUN», el campo de texto `message` estaba dentro de un grupo de dos columnas; su contenido se comprimía en una columna muy estrecha, dejando la mitad del modal sin usar.

## Corrección
Se sustituye solo ese grupo por un contenedor `div` a ancho completo, se conserva el encabezado «Errores y advertencias» y se presenta el mismo campo `message` en modo de solo lectura, con ajuste de palabras largas y respeto por saltos de línea. Se usa el desplazamiento vertical propio del modal; no se añade ayuda invasiva ni nuevas columnas.

## Invariantes funcionales
- **Sin cambios** en modelos, reglas, validaciones, exportaciones, importación, seguridad, compras, contratos, S3, evaluaciones ni portal.
- Se mantienen los campos superiores y los botones del modal.
- El mensaje mostrado sigue siendo el mismo almacenado por el validador (no se divide, elimina ni recorta).

## Validación y QA
1. Abrir Migraciones > lote validado > Con errores > lupa del registro.
2. Verificar que los errores usan todo el ancho disponible del modal y se envuelven correctamente, incluso con correos o palabras largas.
3. Verificar que el modal conserva desplazamiento vertical al mostrar mensajes extensos.
4. Comprobar también un proveedor apto con advertencias.
5. Realizar prueba visual en `localhost:1869` después de actualizar el módulo.

La validación de ZIP/XML es estática; la confirmación visual requiere Odoo 19.
