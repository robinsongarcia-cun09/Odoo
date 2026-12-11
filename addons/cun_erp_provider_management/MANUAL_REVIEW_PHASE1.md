# Revisión manual Fase 1

Correcciones técnicas aplicadas durante revisión manual:

1. Odoo 19 usa `res.groups.privilege` para presentar los grupos en los permisos de usuario. Se agregó el privilegio **Gestión de proveedores CUN** y se vinculó el grupo **Aprobador de proveedores**.
2. `rejection_reason` dejó de ser readonly a nivel de modelo; la vista controla que solo sea editable en `under_review`.
3. El VAT se normaliza también durante `create()`, no solamente en `write()`.
4. El correo de rechazo usa `raise_exception=True` para poder detectar un fallo SMTP real y conservar el estado `rejected` registrando el error.
5. El remitente se obtiene de `company_id.partner_id.email_formatted`.

## Paso manual después de actualizar el módulo

Asignar al usuario de pruebas el privilegio/grupo **Aprobador de proveedores**. El menú raíz y la pestaña **Información CUN** están restringidos a ese grupo.
