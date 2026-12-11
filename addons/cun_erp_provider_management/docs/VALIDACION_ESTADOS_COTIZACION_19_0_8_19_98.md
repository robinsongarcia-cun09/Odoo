# Ajustes de visibilidad por estado — 19.0.8.19.98

## Objetivo
Las mejoras visuales no deben alterar la máquina de estados ni mostrar acciones improcedentes.

## Reglas
- `quotation_management`: mostrar **Enviar solicitud de cotización** solamente si existen invitaciones o canales pendientes.
- `quotation_sent`, `waiting_proposals`: ocultar el botón de envío inicial. Mostrar **Reintentar envíos pendientes** únicamente si hay invitaciones/canales pendientes. Esta acción usa el mismo método existente, que filtra los pendientes; no reinicia el proceso.
- `quotation_sent`, `waiting_proposals`: mantener **Cerrar recepción y preparar adjudicación** con las validaciones originales.
- `proposal_evaluation`, `waiting_provider_registration`, `ready_for_rfq`: mostrar el acordeón de adjudicación completo, incluido su título.
- Cualquier otro estado: ocultar por completo el acordeón de adjudicación. El grupo interno conserva el control de visibilidad redundante.
- Los acordeones visibles quedan desplegados inicialmente; pueden cerrarse manualmente.

## Pruebas manuales
1. En una requisición sin invitaciones enviadas, agregar proveedores y verificar envío inicial.
2. Enviar invitaciones: al refrescar, el botón **Enviar solicitud de cotización** no debe aparecer.
3. Simular un error aislado de WhatsApp/correo: el botón de **Reintentar envíos pendientes** debe aparecer si hay canal pendiente. Confirmar que no duplica entregas exitosas.
4. En estado Gestión de cotización, no mostrar siquiera el encabezado **Preparación y validación de adjudicación**.
5. Cerrar la recepción, y comprobar que el apartado de adjudicación aparezca.
6. Probar requisiciones históricas, invitaciones enviadas y sin enviar, y canceladas.
7. Verificar que 'Cerrar recepción' conserva su confirmación y restricciones originales.

No modifica modelos, datos, la generación de OC, contratos, validaciones de adjudicación ni el método de envío.
