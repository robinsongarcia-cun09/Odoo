# Recuperación de Odoo 19 — HTTP 500 al activar firma por portal

**Base local de pruebas:** `entrepite19_pruebas`  
**Addon:** `cun_erp_asset_assignment`  
**Versión correctiva:** `19.0.1.4.4`

## Síntoma y causa

Al colocar código nuevo de la versión 19.0.1.4.3 antes de actualizar el módulo, Odoo intentaba consultar la columna `ir_attachment.cun_asset_mail_copy` que todavía no existía en PostgreSQL. Como `ir.attachment` es un modelo global, el problema podía afectar la entrada al sistema, Discuss y otras aplicaciones.

En esta corrección se **retira** ese campo nuevo de `ir.attachment` y se reutiliza su campo nativo `description` para reconocer las copias temporales de correo. El PDF oficial continúa en S3.

## Procedimiento de recuperación (Windows local)

1. Detener la instancia Odoo local (proceso, servicio o ejecución desde VS Code) para que no arranque con código nuevo sin actualizar el esquema.
2. Hacer copia recuperable de PostgreSQL **y** del filestore de `entrepite19_pruebas`.
3. Reemplazar la carpeta `cun_erp_asset_assignment` de la ruta `D:\ODOOENTREPITE19\server\cun_addons-1` con **el contenido del ZIP 19.0.1.4.4**.
4. Revisar cuál es el archivo `.conf` o los argumentos de arranque que realmente utiliza la instancia (deben incluir todos sus `addons_path`). No usar una configuración inventada.
5. Ejecutar en PowerShell, **adaptando la ruta de `odoo.conf` a la que utiliza realmente el servidor**:

```powershell
& 'D:\ODOOENTREPITE19\python\python.exe' 'D:\ODOOENTREPITE19\server\odoo-bin' `
  -c 'RUTA_REAL_DEL_ODOO_CONF' `
  -d entrepite19_pruebas `
  -u cun_erp_asset_assignment `
  --stop-after-init
```

Si tu instalación arranca con parámetros específicos en VS Code, mantén los mismos. La ruta del ejecutable `odoo-bin` también debe comprobarse en el entorno local.

6. Confirmar en la salida de consola que la actualización **terminó exitosamente**; si falla, copiar **el primer error de actualización**, no los 500 repetidos del navegador.
7. Arrancar Odoo normalmente y probar acceso, Discuss, solicitudes de Activos CUN, invitación pública y cola de correos.

## Qué no hacer

- No desinstalar el módulo.
- No eliminar solicitudes, actas ni archivos S3.
- No ejecutar `ALTER TABLE` o `UPDATE` directos para crear esta columna: el módulo ya no la necesita.
- No ejecutar `-u all` en vez de actualizar únicamente `cun_erp_asset_assignment`.
- No afirmar éxito funcional sin comprobar correos/portal en la base local.

## Verificación técnica

Después de la actualización, en la lista de campos del modelo `ir.attachment` no debe existir el campo específico `cun_asset_mail_copy` declarado por este addon. La marca temporal se almacena ahora en `description`, con el valor técnico `CUN_ASSET_MAIL_COPY_TEMPORAL_V1` y referencia a la solicitud. Los campos de `mail.mail` y el nuevo modelo de invitaciones se crean o actualizan mediante la actualización del addon, no con SQL manual.
