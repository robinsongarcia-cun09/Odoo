# Incidente de correo V13

V12 llama a `_role_recipients('reviewer')`, que obtiene `all_user_ids` (miembros directos e implícitos) y genera un aviso individual por cada usuario elegible. El grupo no debe funcionar como lista de distribución. La cantidad real de usuarios y sus asignaciones debe comprobarse en la base local. El contador de Gmail puede incluir devoluciones, no prueba 38 destinatarios distintos.

## Contención
1. No crear nuevas solicitudes ni reintentar correos hasta instalar V13. Detener Odoo y todos los procesos/cron que consuman la cola antes de actualizar. Si no se puede detener, deshabilitar temporalmente la acción planificada de cola de correo con autorización: afecta a todo Odoo.
2. Respaldar base, reemplazar addon, ejecutar actualización `-u cun_erp_budget_management --stop-after-init` con la base y configuración reales. Migración cancela correos automáticos pendientes/fallidos del módulo por modelo y prefijo de asunto. No borra correos ni histórico. No recupera mensajes entregados al SMTP.
3. Iniciar Odoo, comprobar correos cancelados y configurar un único destinatario en Configuración > Notificaciones. Activar nuevamente el cron si se deshabilitó.
4. Probar una solicitud; comprobar un destinatario en chatter y cola. Las demás personas con rol Revisor o Administrador conservan sus permisos. Revisar los roles de prueba y retirar los innecesarios solo tras autorización.

## Auditoría de roles (Odoo Shell, solo lectura)
```python
prefix = 'cun_erp_budget_management.group_budget_'
company = env.company
for role in ('user', 'reviewer', 'manager'):
    group = env.ref(prefix + role)
    users = group.all_user_ids.filtered(lambda u: u.active and not u.share and company in u.company_ids)
    print(role, len(users))
    for u in users:
        print(u.id, u.name, u.login, u.email, 'directo' if u in group.user_ids else 'heredado')
```
No ejecutar cambios automáticos de roles. No compartir correos/documentos reales fuera del ambiente autorizado.
