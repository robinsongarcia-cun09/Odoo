# CUN - Ajuste de filtros de requisiciones (v19.0.8.20.140)

## Motivo
Tras unificar los roles de Compras, el filtro `Requiere mi acción` se activaba automáticamente desde la acción de menú de requisiciones. Para un administrador sin tareas pendientes, la lista podía quedar vacía aunque existieran requisiciones visibles.

## Cambio
- Los usuarios `base.group_system` y `purchase.group_purchase_manager` abren la lista sin `Requiere mi acción` aplicado por defecto. La acción sigue limitada a la categoría de requisiciones CUN.
- Los demás usuarios siguen entrando en la bandeja de trabajo con `Requiere mi acción` por defecto.
- Todos conservan los filtros manuales «Requiere mi acción», «Mis solicitudes», «Por aprobar», «Aprobadas por mí», «Asignadas a mí», «Adjudicaciones por validar», etc., según sus permisos.
- El rol Gestor integral se mantiene independiente del administrador; un administrador NO obtiene facultades de aprobación integral por esta vista.
- No se cambian reglas de registro (ACL), aprobadores, asignaciones, ni transición de estados.

## Comprobaciones funcionales pendientes
1. Administrador sin rol integral: entrar en Compras → Requisiciones; confirmar lista sin filtro automático y visibilidad histórica; aplicar «Requiere mi acción» manualmente.
2. Responsable de Compras: confirmar que las acciones de operación se muestran según los estados actuales y los filtros de etapa funcionan.
3. Solicitante: sólo debe aparecer como «Requiere mi acción» si realmente tiene un trámite pendiente.
4. Aprobador de requisiciones: «Por aprobar» y «Requiere mi acción» deben mostrar las solicitudes pendientes para esa cuenta.
5. Verificar que los usuarios sin autorización integral no puedan saltar aprobaciones.
6. Repetir con usuarios multicompañía y usuarios sin permisos sobre alguna requisición (el filtro no concede acceso).

**Nota**: la validación estática no sustituye las pruebas en Odoo 19.
