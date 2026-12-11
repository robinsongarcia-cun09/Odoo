# Compras CUN · Solicitudes a nombre de otro empleado · v19.0.8.20.142

## Objetivo
Permitir que el usuario **registre una requisición de compras para otro empleado** desde la misma pantalla nativa de `approval.request`, manteniendo intacta la cadena de aprobaciones CUN y la trazabilidad del autor.

## Implementación

- Campo visible `cun_requester_employee_id` (`hr.employee`): editable solo mientras la requisición CUN está `new` (Por enviar). Solo permite seleccionar empleados activos de la empresa de la requisición; sin creación de nuevos empleados desde el selector.
- Campo estándar `request_owner_id`: permanece oculto en el formulario CUN y representa al usuario que registró la requisición. **No se sustituye automáticamente por el empleado representado**. Esto evita perder la autoría y permite registrar solicitudes incluso si el empleado representado no tiene cuenta Odoo.
- Al seleccionar al empleado, los campos `cun_requester_department_id`, `cun_manager_employee_id`, `cun_vicerrectory_department_id` y `cun_vicerrector_employee_id` se actualizan desde `hr.employee` y `hr.department`. También se ajustan `cun_site_id` y teléfono desde la ficha del empleado, cuando están disponibles.
- La cadena de aprobación automática utiliza `_cun_get_requester_employee()`, que prioriza al empleado seleccionado, y no al creador del documento.
- Si la requisición fue registrada para otro empleado, **no se activa la aprobación excepcional Gestor integral** simplemente porque el creador tenga el rol. La vía normal exige jefe y vicerrector con usuarios internos Odoo.
- Una vez enviada, el campo es de solo lectura y el ORM rechaza cambios de identidad por escritura directa. El control de aprobaciones original se conserva.
- No se modifican las reglas de categorías, cotizaciones, S3, facturación, contratos ni las evaluaciones posteriores.

## Casos de prueba funcionales pendientes en localhost:1869

1. Crear una requisición con el usuario Abigail Peterson, sin cambiar Solicitante: se toman su jefe y vicerrectoría.
2. Elegir otro empleado activo en la **misma compañía**: el campo Dirección, Jefe inmediato, Vicerrectoría, Vicerrector(a) y Sede se actualizan sin guardar aún.
3. Guardar y enviar: el aprobador es el jefe del **empleado seleccionado**, no el de Abigail. No debe crearse un duplicado de `approval.approver`.
4. Cambiar de un empleado A a uno B mientras está en borrador: desaparecen los aprobadores automáticos del anterior y aparecen los del nuevo, sin alterar aprobadores configurados manualmente.
5. Seleccionar un empleado sin jefe, sin departamento o sin usuario para su superior: `action_confirm` debe mostrar error funcional; no se crean aprobaciones incorrectas.
6. Como Gestor integral, solicitar para otra persona: no debe aplicarse el atajo de aprobación única.
7. Enviada la requisición, comprobar que Solicitante sea de solo lectura y que el ORM no permita cambiarlo de forma directa.
8. Confirmar que la bandeja `Requiere mi acción` y el filtro por autorizaciones mantienen los responsables reales.
9. Hacer la prueba con un usuario **sin permisos de RR. HH.**. Si la seguridad nativa impide consultar empleados en el selector, verificar los permisos con el administrador antes de conceder acceso a datos sensibles de RR. HH.; no utilizar `sudo()` en una ruta pública del selector.

## Nota de compatibilidad
Las requisiciones existentes conservan el solicitante que ya tenían. El cambio no reescribe solicitudes enviadas o aprobadas. Las pruebas estructurales son locales; aún se requiere validar la interacción completa con Odoo 19 y PostgreSQL antes de implementar en Odoo.sh.
