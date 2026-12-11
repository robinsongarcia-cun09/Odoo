# Envío inmediato de notificaciones CUN — 19.0.1.6.6

Base: 19.0.1.6.5. Se conserva el historial y la infraestructura de correo nativa.

## Diseño

Se crea el correo sin enviar con `mail.template.send_mail(force_send=False)` para registrar primero el vínculo `cun_asset_assignment_id`, el evento y los destinatarios, así como la nota del expediente. La función privada `_send_asset_mails_after_commit` selecciona únicamente los nuevos correos salientes vinculados al expediente y llama al método nativo `mail.mail.send_after_commit()`. En ejecución normal Odoo abre un cursor tras el commit exitoso. No se utiliza `force_send=True` antes de confirmar el flujo. En modo de pruebas Odoo ejecuta su ruta de envío en el cursor de prueba; las nuevas pruebas interceptan el método para no contactar SMTP.

Eventos cubiertos: envío a Almacén, rechazo, acta lista para firma, entrega, solicitud de devolución, devolución, invitación de firma externa y copia de acta definitiva. Las copias temporales de PDF se mantienen mientras exista algún correo pendiente o en error.

El estado `sent` indica aceptación por el servidor SMTP, no lectura ni recepción final. Un error SMTP se conserva en `exception` cuando Odoo lo registra. Si no puede ejecutarse el envío, revisar el correo nativo; no se afirma éxito. El tiempo depende de SMTP y los límites nativos. El envío poscommit puede prolongar la respuesta HTTP, pero evita avisos de operaciones revertidas. No se modifica la configuración de servidores ni el cron general.

## Pruebas locales

1. Actualizar sin desinstalar. Enviar una solicitud nueva con un solicitante válido: el correo debe pasar a enviado o error sin ejecutar manualmente el cron. Verificar ID, destinatarios y nota de estado en Chatter.
2. Repetir para rechazo, entrega, devolución parcial/total, invitación y copia de acta. Comprobar que una copia pendiente conserva el adjunto técnico.
3. En ambiente aislado, simular un fallo SMTP; confirmar que el expediente mantiene el estado registrado y el correo indica error real. Restablecer SMTP y reintentar de forma selectiva.
4. Provocar una validación de negocio fallida antes del commit: no debe salir una notificación de una operación revertida.
5. Confirmar que otros correos preexistentes no son enviados por la actualización. Los correos históricos en Por enviar deben revisarse y enviarse individualmente desde Ajustes > Técnico > Correos electrónicos, si aún corresponden al flujo vigente.
6. Comprobar permisos y destinatarios de origen/destino sin cambios. No usar direcciones reales en pruebas automatizadas.

No se ha ejecutado Odoo Enterprise ni SMTP real en el entorno de construcción.
