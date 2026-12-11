# Hotfix v19.0.8.20.143 — Consulta segura de requisiciones por solicitantes

## Síntoma

Al abrir la requisición CUN, usuarios sin permisos de Cotizador/Validador/Compras recibían un `AccessError` al leer `approval.request.cun_quotation_vendor_ids`:

> No puede acceder a los registros 'Proveedor invitado a cotización CUN' (`cun.requisition.quotation.vendor`).

## Causa

La vista de requisiciones utiliza el campo auxiliar `cun_has_pending_quotation_invitations` incluso antes de gestionar cotizaciones. Su función `_compute_cun_has_pending_quotation_invitations()` recorría `cun_quotation_vendor_ids` para todos los usuarios, incluidos los solicitantes y aprobadores normales, aunque el modelo de invitaciones tiene ACL restringidas.

De forma defensiva, se aplica el mismo control al cálculo de `cun_comparator_html`.

## Cambio puntual

- Solicitantes y aprobadores sin permisos de cotización: estos dos cálculos no consultan invitaciones ni propuestas. Sus indicadores internos devuelven valores neutros.
- Usuarios autorizados: mantienen el comportamiento de comparación y alertas, consultando internamente los registros necesarios.
- Se mantienen las ACL y reglas de registro del modelo `cun.requisition.quotation.vendor`; **no se concedió acceso general**.
- No se modifican el formulario de solicitante, la cadena de aprobadores, la unificación de roles, los filtros de requisiciones ni las evaluaciones.
- `no_reset_password=True` permanece sin cambios.

## Pruebas

Archivo: `tests/test_cun_quotation_requester_acl_regression.py`.

Escenarios aislados:
1. Solicitante normal: no intenta leer `cun_quotation_vendor_ids`.
2. Cotizador autorizado: conserva el indicador de invitaciones pendientes.
3. La tabla y el comparador continúan restringidos por grupos en XML.
4. No se agregó permiso general a los usuarios internos.
5. El cálculo del comparador no entrega datos a usuarios sin rol.

### Prueba funcional pendiente en Odoo 19

1. Reiniciar Odoo, actualizar el addon y recargar la pantalla.
2. Ingresar como usuario normal sin rol operativo CUN (p. ej. Abigail), crear requisición, elegir solicitante y guardar.
3. Reabrir y enviar para aprobación: no debe aparecer AccessError.
4. Ingresar como cotizador/Responsable de compras y verificar la visualización y gestión de propuestas, sin ampliación de permisos para el solicitante.
5. Confirmar que `Requiere mi acción` continúa activado por defecto.

No se han ejecutado pruebas end-to-end contra la base local/QA. Si persiste un acceso denegado, consultar el traceback completo para identificar el siguiente campo/calculador específico, evitando conceder acceso general a las cotizaciones.
