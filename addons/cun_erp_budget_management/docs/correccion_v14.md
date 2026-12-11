# V14 — corrección del 4 de diciembre de 2026

## Causa
El traceback identifica `UndefinedTable: cun_erp_budget_notification_config`: el registro Python conoce el modelo V13, PostgreSQL no tiene su tabla. Actualizar correctamente el addon; no crear tablas a mano. La V14 elimina la consulta de configuración del flujo y mantiene el modelo como histórico.

## Reglas
Gestor = grupo técnico `group_budget_reviewer`; Administrador = `group_budget_manager`. No se reasignan usuarios. Ambos deciden en una sola etapa, con exclusión del creador y solicitante. El jefe es informativo. Selección de correo: un Gestor con correo válido, si falta un Administrador; menor ID entre usuarios de igual prioridad. No se comprueba DNS. No se requiere configurar destinatario. La decisión se notifica únicamente al solicitante. Fallos de correo no revierten acciones válidas (salvo errores de concurrencia que Odoo debe reintentar). Notas internas registran transiciones, motivo y errores; correo nativo asociado al chatter.

## Validación local
1. Respaldar y detener Odoo/cron. Sustituir el addon en la ruta efectiva `cun_addons-1`. Ejecutar actualización con `-u` y `--stop-after-init`. Verificar versión 19.0.1.13.0 y ausencia de errores. Reiniciar.
2. Comprobar en Ajustes > Usuarios que solo los responsables autorizados tengan Gestor o Administrador; los demás Solicitante. No quitar otros permisos. No se cambian roles por migración.
3. Enviar una solicitud desde otro usuario. Confirmar Pendiente de revisión, un aviso como máximo, sin correos ficticios. Revisar Trazabilidad y cola. Usar SMTP de prueba/capturador.
4. Abrir con Gestor y aprobar directamente. Con otra solicitud, abrir con Administrador, Rechazar, indicar motivo y confirmar. Verificar estado, actor, fecha, motivo, un aviso al solicitante como máximo. Cancelar modal no cambia estado. No se permite decidir solicitud propia/creada por el decisor.
5. Probar sin correo válido y simular error de preparación: la solicitud queda en revisión y los errores quedan en chatter. Reintentar no duplica correos enviados o en cola.
6. Validar que otros módulos, códigos y registros no cambian. No realizar envíos masivos.

Pruebas ORM incluidas, pendientes de ejecutar en Odoo 19. Validación estática no sustituye instalación real.
