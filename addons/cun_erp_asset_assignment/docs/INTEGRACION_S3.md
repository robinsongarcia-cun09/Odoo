# AWS S3 compartido con Compras CUN

Integración mediante `CunS3Service` de `cun_erp_provider_management`; se reutilizan credenciales existentes y su generador de claves conforme política CUN.

- Al completarse ambas firmas, se genera PDF QWeb y se sube a S3; Odoo guarda `*_s3_key`, `*_s3_bucket` y hash SHA-256.
- La falla de S3 impide finalizar el acta. La descarga usa URL temporal a través del servicio.
- Se preservan las claves, se evita PII en rutas S3 y no se incluyen credenciales en el addon.
- La firma manuscrita se captura en un campo Odoo binario para componer el PDF; el documento oficial final es el PDF almacenado en S3.
- `initial_import` registra historia, no fabrica actas retroactivas firmadas.

**Requiere** que el addon de Compras CUN instalado exponga `CunS3Service` y su contrato `upload_bytes`, `generate_download_url`, `build_cun_object_key`.


### Visualización en el mismo formulario (19.0.1.3.6)

Los PDF oficiales permanecen exclusivamente en S3. El visor de Odoo descarga los bytes en memoria a través de `CunS3Service.download_bytes`, comprueba permiso de lectura del expediente y la huella SHA-256, y expone un Binary computado no persistente (`attachment=False`) al `pdf_viewer` nativo. Nunca se genera un enlace prefirmado con apertura externa para el usuario final. La vista previa QWeb anterior a las firmas tampoco se almacena en S3. Límite de visualización: 12 MB; para archivos mayores se requiere un visor por streaming con autorización en Odoo.

## Copias al empleado (19.0.1.4.3)
Al completar la firma CUN y del colaborador, el archivo oficial ya generado en S3 se descarga mediante `CunS3Service` y se verifica su SHA-256. Se adjunta una copia técnica a los correos de destino mediante la cola nativa de Odoo, sin crear una segunda versión oficial. La copia técnica se libera después del procesamiento de todos los correos; en error SMTP queda para reintento.


### Nota de actualización 19.0.1.4.4 — Recuperación de Odoo

Se retiró el campo personalizado `ir.attachment.cun_asset_mail_copy` que causaba errores HTTP 500 cuando el archivo Python se cargaba antes de actualizar la base de datos. Las copias técnicas para SMTP se distinguen ahora por un marcador en el **campo estándar** `ir.attachment.description`; el PDF oficial permanece en S3. No crear ni alterar columnas por SQL.

Si Odoo no permite entrar a Aplicaciones, detener el servidor y ejecutar una actualización de módulo desde consola con el mismo archivo de configuración de la instancia, la base `entrepite19_pruebas`, `-u cun_erp_asset_assignment` y `--stop-after-init`. Luego iniciar el servidor normalmente. Conservar respaldo de base y filestore.
