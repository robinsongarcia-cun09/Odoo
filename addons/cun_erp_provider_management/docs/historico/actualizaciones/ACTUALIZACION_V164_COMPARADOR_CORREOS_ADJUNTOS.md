# v164 - Comparador, Adjuntar documento y correos de adjudicación

Versión: `19.0.8.19.24`

## Adjuntar documento
Se oculta en Requisiciones CUN mediante un contenedor con condición
`cun_is_cpe_request`. Se conserva para otras categorías de Approvals.

## Comparador PDF
Se corrige el HTML literal y el desplazamiento de columnas causado por la
mezcla de `str` y `markupsafe.Markup`. La tabla vuelve a mostrar correctamente
producto, cantidades, proveedores, valores, IVA, totales y ganador.

## Correos de adjudicación
Se envían al aprobar definitivamente la adjudicación:

- Ganador ya registrado/aprobado CUN: correo `Propuesta seleccionada`.
- No seleccionados que sí enviaron propuesta: correo `Resultado de cotización`.
- Aplica a proveedor interno y candidato externo.
- Ganador externo pendiente de registro: se reutiliza el correo seguro de
  onboarding existente; ahora informa explícitamente que fue seleccionado como
  ganador y mantiene el enlace de creación/registro en Portal.
- No se duplica el correo del ganador externo.
- Un fallo SMTP se registra en chatter y no revierte la adjudicación.
