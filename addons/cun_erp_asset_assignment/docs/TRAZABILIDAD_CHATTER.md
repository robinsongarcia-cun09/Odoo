## 19.0.1.6.6 — Envío inmediato de correos (07/12/2026)

- Los seis eventos operativos, las invitaciones de firma externa y las copias de actas se generan en `mail.mail`, se vinculan al expediente y se envían mediante `send_after_commit()` nativo de Odoo 19, sin esperar el cron periódico.
- El intento SMTP ocurre después de confirmar la transacción; se conserva el estado real y su auditoría en Chatter. `auto_delete=False` mantiene el correo técnico. Un fallo de correo no revierte una operación ya confirmada.
- No se modifica el SMTP, el cron general, los destinatarios, las plantillas, los permisos, el inventario ni los expedientes previos. No se dispara automáticamente el envío de correos pendientes de versiones anteriores. Los límites nativos de servidores personales pueden aplazar envíos.
- Las pruebas de integración ORM y SMTP requieren Odoo local. Ver `docs/ENVIO_INMEDIATO_166.md`.

> **Actualización 19.0.1.5.2:** Se conserva la cola y seguimiento existente; las plantillas incorporan la identidad institucional de la compañía. El rediseño no implica confirmación de recepción SMTP. Detalle: [AJUSTES_INSTITUCIONALES_152.md](AJUSTES_INSTITUCIONALES_152.md). Las secciones anteriores se conservan como historial cuando corresponda.

# Trazabilidad y auditoría — Asignación de Activos CUN

**Versión 19.0.1.3.14 / Odoo 19 Enterprise.**

## Regla funcional

El chatter de `cun.asset.assignment` es el único historial de negocio. Se publica con `mail.thread.message_post` y subtipo `mail.mt_note` para mostrar datos estructurados sin permitir ejecución HTML de texto del usuario. La fecha y el autor se toman del mensaje creado por Odoo, sin inventar firmas.

| Evento | Datos que deben quedar en chatter |
|---|---|
| Creación | Solicitante, colaborador destinatario, sede; fecha/autor del mensaje |
| Envío | Colaborador, solicitante, sede, productos, cantidades |
| Rechazo | Responsable, motivo original escapado, estado |
| Transferencia | Número del traslado nativo y siguiente acción |
| Firma | Rol, firmante autenticado o colaborador presencial y testigo, fecha UTC |
| Entrega | Colaborador custodio, productos, número de traslado, SHA-256 del acta definitiva S3 |
| Devolución | Motivo, observaciones, estado del bien, número de traslado, firmas, SHA-256 del acta |
| Correos | Evento, destinatarios, referencia `mail.mail`, en cola; posteriores estados por `mail.mail.write` |

## Correo: estados comprobables

- `outgoing`: Odoo tiene el mensaje en cola, todavía no afirma que se envió.
- `sent`: entregado por Odoo al servidor SMTP, no confirma entrega al buzón ni lectura humana.
- `exception`: fallo registrado en la cola; se requieren permisos técnicos para inspeccionar y reintentar.
- `cancel`: envío cancelado.

Cada correo se vincula al expediente mediante campos adicionales del modelo nativo `mail.mail` (`cun_asset_assignment_id`, `cun_asset_event`). No se crea modelo de bitácora. Las plantillas originales siguen siendo editables en Odoo. `auto_delete=False` permite revisar el registro nativo.

## Seguridad, privacidad e idempotencia

- No se guarda el PDF preliminar en chatter ni se adjunta el documento oficial: el PDF continúa en S3 y el usuario lo consulta dentro del modal de Odoo.
- No se registra la imagen binaria de la firma, credenciales, URLs S3 temporales ni valores contables sensibles.
- Motivos y nombres son escapados antes de escribir HTML.
- Correos/estados solo se registran al producirse eventos reales, no al abrir vistas. El cambio de estado del correo se detecta comparando antes/después de `write`.
- Las notas generadas por cron usan identidad técnica de Odoo; los firmantes reales se especifican en los eventos de firma.
- No se reconstruyen datos históricos ni se modifican archivos previos en S3.

## Verificación pendiente

Ejecutar tests de Odoo con `--test-enable` en una base aislada, y después pruebas manuales de correo saliente y S3 en `entrepite19_pruebas` con datos autorizados. La compilación Python y el parseo XML fuera del servidor son solo pruebas estáticas.

## Portal de firma pública — v19.0.1.4.3
Registrar invitación en cola, destinatarios, expiración, reenvío, firma del colaborador vía enlace, número interno de invitación, firma CUN, PDF final S3 y cada estado del correo SMTP. No registrar tokens de acceso ni enlaces completos. El estado «En cola» no equivale a «Entregado».

## 19.0.1.5.1
Para `submitted` y `return_requested`, los destinatarios salen únicamente de la configuración activa por compañía y almacén. La validación previa bloquea si no hay ninguno válido; no se genera correo de ese evento ni transición. Si hay destinatario válido pero falla el encolado, se mantiene la auditoría existente de la incidencia. Los fallos SMTP se reflejan después en el estado de la cola; no se bloquean firmas por fallos SMTP. El chatter conserva los destinatarios efectivos y los ID nativos conforme al acceso del expediente.
