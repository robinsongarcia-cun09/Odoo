## 19.0.1.6.6 — Envío inmediato de correos (07/12/2026)

- Los seis eventos operativos, las invitaciones de firma externa y las copias de actas se generan en `mail.mail`, se vinculan al expediente y se envían mediante `send_after_commit()` nativo de Odoo 19, sin esperar el cron periódico.
- El intento SMTP ocurre después de confirmar la transacción; se conserva el estado real y su auditoría en Chatter. `auto_delete=False` mantiene el correo técnico. Un fallo de correo no revierte una operación ya confirmada.
- No se modifica el SMTP, el cron general, los destinatarios, las plantillas, los permisos, el inventario ni los expedientes previos. No se dispara automáticamente el envío de correos pendientes de versiones anteriores. Los límites nativos de servidores personales pueden aplazar envíos.
- Las pruebas de integración ORM y SMTP requieren Odoo local. Ver `docs/ENVIO_INMEDIATO_166.md`.

> **Actualización 19.0.1.5.2:** Invitación y copia final usan el layout de correo institucional nativo; no se modifican tokens, caducidad ni PDF adjunto. El visor interno utiliza una ruta autenticada diferente al portal externo. Detalle: [AJUSTES_INSTITUCIONALES_152.md](AJUSTES_INSTITUCIONALES_152.md). Las secciones anteriores se conservan como historial cuando corresponda.

# Firma por enlace privado — Entrega y devolución de activos CUN

**Versión:** 19.0.1.4.5 · Odoo 19 Enterprise · 2026-11-20

## Alcance

- El colaborador revisa el acta en pantalla y dibuja su firma desde una URL segura, **sin tener cuenta ni sesión de Odoo**.
- Funciona para empleados sin `res.users` y empleados archivados, siempre que su ficha continúe existiendo y haya correo de contacto.
- El documento definitivo se crea **solo con las dos firmas**: colaborador y responsable autorizado CUN.
- El PDF oficial, con firmas, se almacena en AWS S3 por medio de `CunS3Service`.
- Una copia del **mismo PDF descargado y verificado desde S3** se adjunta en un correo para la dirección laboral y otro para la personal. Se evita duplicar direcciones. En empleados archivados se omite el correo laboral por seguridad y se usa el personal o alternativo.
- El chatter registra invitación en cola, firma por portal, documento S3 y estados que notifique `mail.mail`.

## Experiencia del colaborador

1. Recibe correo con enlace personal (las direcciones se obtienen de `hr.employee.work_email`, el correo del usuario Odoo vinculado (`hr.employee.user_id.email`), el contacto de trabajo, el correo personal o el alternativo del gestor).
2. Abre el enlace HTTPS en un navegador, **sin iniciar sesión**.
3. Revisa el PDF integrado a la izquierda y firma a la derecha; confirma explícitamente su lectura.
4. La URL queda inutilizable tras la firma. Se informa si el responsable CUN ya firmó o si todavía falta.
5. Cuando CUN y el colaborador completan ambas firmas, las copias del PDF definitivo quedan en la cola de correo. No se afirma entrega al destinatario mientras SMTP no lo confirme.

## Experiencia del gestor

- Al confirmar la recepción/entrega en Inventario, Odoo crea automáticamente una invitación de firma de **entrega** o **devolución**.
- En el formulario aparecen **Enviar enlace de firma al colaborador** o **Enviar enlace de devolución al colaborador**, disponibles solo mientras esté pendiente la firma externa. Reenviar revoca enlaces anteriores únicamente después de crear una nueva invitación en cola.
- **Correo alternativo para firma:** disponible al Gestor si la cuenta institucional ya no es utilizable. No implica crear un usuario de Odoo.
- **Reenviar copia de entrega/devolución:** disponible solo cuando exista el documento final en S3.

## Seguridad

- Token aleatorio de 256 bits; en PostgreSQL solo se conserva el SHA-256.
- Firma mediante enlace válido por siete días, de un solo uso y asociado a **una solicitud y una fase**.
- Revalidación de estado, expiración y firma previa; bloqueo de filas para impedir doble uso concurrente.
- Formularios POST con protección CSRF nativa de Odoo 19.
- El portal solo muestra el nombre del colaborador, el identificador de la solicitud, el acta PDF y el control de firma. No habilita lectura de otros modelos de Odoo.
- Los PDF se entregan con `no-store`, `no-referrer` y `nosniff`; la vista preliminar no se archiva como PDF oficial.
- La clave secreta **no se guarda** en el chatter ni como valor legible en PostgreSQL. La URL sí estará en el correo y puede ser usada por quien la obtenga: tratar el correo como confidencial. La firma por enlace **no es una firma digital certificada ni acredita identidad con certeza jurídica**.
- El sistema exige HTTPS salvo en `localhost` para pruebas. `web.base.url` debe apuntar a un servidor HTTPS público o accesible por el destinatario; configure `dbfilter`/enrutamiento de base de datos para que los accesos anónimos lleguen a la base correcta; `localhost:1869` solo funciona en el equipo que lo ejecuta.
- En caso de baja del colaborador, conservar su ficha archivada y disponer de correo personal o alternativo; **no reactivar res.users**.

## Correo y almacenamiento

- Correo saliente configurado y funcional en Ajustes de Odoo.
- La copia **oficial** del acta reside en S3. Para el envío como adjunto se crea una **copia técnica transitoria en la cola `mail.mail` / `ir.attachment`**; se elimina al completarse el envío de todos los correos asociados. Si hay fallo de SMTP, la copia temporal permanece para permitir reintentos; deben revisarse periódicamente los mensajes en error. No exponer S3 por una URL pública permanente.
- El proceso de firma no se invalida por un problema de SMTP posterior a las firmas. En el chatter queda registrada la situación de la cola y se ofrece reenvío.

## Casos de prueba obligatorios

1. Colaborador activo con correo corporativo y personal diferentes.
2. Colaborador sin `res.users`, correo personal conocido.
3. Colaborador dado de baja (`hr.employee.active=False`), correo institucional deshabilitado y dirección alternativa válida.
4. Enlace vencido y reenvío, con revocación del antiguo.
5. Enlace usado dos veces; segunda operación rechazada.
6. Intento de firma sin aceptación o sin trazo PNG válido.
7. Completar primero firma colaborador y luego firma CUN; repetir el orden inverso.
8. Confirmar S3 y los dos correos con PDF adjunto **solo después** de ambas firmas.
9. Devolución por retiro, con acta y copia en ambos correos.
10. Error SMTP: el acta queda finalizada; el correo queda en error y puede ser reintentado.

## Responsables

- ChatGPT: lógica Python, XML, controladores, firma, S3 y documentación del addon.
- Codex: únicamente configuración e inspección de datos de la BD local cuando se le autorice. No modificar los addons.


### Nota de actualización 19.0.1.4.4 — Recuperación de Odoo

Se retiró el campo personalizado `ir.attachment.cun_asset_mail_copy` que causaba errores HTTP 500 cuando el archivo Python se cargaba antes de actualizar la base de datos. Las copias técnicas para SMTP se distinguen ahora por un marcador en el **campo estándar** `ir.attachment.description`; el PDF oficial permanece en S3. No crear ni alterar columnas por SQL.

Si Odoo no permite entrar a Aplicaciones, detener el servidor y ejecutar una actualización de módulo desde consola con el mismo archivo de configuración de la instancia, la base `entrepite19_pruebas`, `-u cun_erp_asset_assignment` y `--stop-after-init`. Luego iniciar el servidor normalmente. Conservar respaldo de base y filestore.

## Corrección y prueba de destinatarios — 19.0.1.4.5

- El correo de solicitud enviado a **Almacén** es un evento distinto de la **invitación de firma al colaborador**. Que el primero aparezca en el chatter no demuestra que el segundo se haya creado.
- La invitación se genera al confirmar el traslado de entrega/devolución. Si no se envió, pulsar **Enviar enlace de firma al colaborador** en el expediente.
- Para colaboradores activos, consultar `work_email`, `user_id.email`, `user_id.partner_id.email`, `user_id.login` (solo si tiene formato de correo), `work_contact_id.email`, `private_email` y `portal_contact_email`, sin duplicar. Para colaboradores archivados, usar correos personales y alternativos, nunca la cuenta laboral/usuario.
- Si no hay ninguna dirección válida, el botón muestra un error comprensible; la acción automática anota el bloqueo en chatter. Si el correo es válido pero SMTP falla, revisar **Ajustes > Técnico > Correo electrónico > Correos electrónicos**, el servidor saliente y la acción programada **Mail: Email Queue Manager**.
- Al encolar una invitación o una copia firmada, se solicita a `mail.ir_cron_mail_scheduler_action` una ejecución próxima (`_trigger()`), si está activo. **En cola** no significa **enviado**; el chatter registra el resultado real que confirme Odoo.
- En local, `http://localhost:1869` solo es accesible desde el propio equipo; para que el colaborador firme desde su dispositivo es necesaria una URL HTTPS accesible y configuración de base de datos correcta.

### Lista de verificación de la solicitud CUN-ASIG-00004

1. Confirmar la ficha de **Contable Compras Demo CUN** y sus correos de usuario, laboral o personal.
2. Validar que el estado sea *Pendiente de acta* y que no esté firmada por el colaborador.
3. Pulsar *Enviar enlace de firma al colaborador*; comprobar nota **Enlace privado de firma encolado** con dirección del colaborador.
4. Comprobar el registro `mail.mail` de evento *Invitación a firma externa*. Si permanece *En cola*, revisar el cron SMTP.
5. Probar el enlace desde una dirección accesible (en producción usar HTTPS). Una vez ambas partes firmen, verificar la copia PDF en correo laboral/personal y el registro de S3.
