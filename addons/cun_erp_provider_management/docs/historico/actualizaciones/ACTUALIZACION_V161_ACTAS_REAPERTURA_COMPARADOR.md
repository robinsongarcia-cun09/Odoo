# v161 - Actas seleccionables, Comparador persistente y reapertura por OC cancelada

Versión: `19.0.8.19.21`

- Se oculta **Adjuntar documento** en Requisiciones CUN.
- La pestaña **Comparador PDF** aparece al enviar a Validación de adjudicación, se oculta si el Validador devuelve y permanece después de aprobar.
- Firma Portal de Actas valida la pertenencia de la OC/proveedor con `sudo()` técnico y no concede ACL sobre `approval.request`.
- La OC permite seleccionar independientemente **Acta Inicial** y **Acta Final**.
- `Recibir` y `Crear factura` se bloquean hasta que todas las Actas seleccionadas estén firmadas por ambas partes.
- Sin Actas seleccionadas, el flujo estándar permanece libre.
- Al cancelar una OC, las firmas/PDF existentes se conservan. Las Actas pendientes quedan canceladas y sus enlaces dejan de aceptar firma.
- La Requisición pasa a **OC cancelada - Requiere nueva adjudicación** y puede usar **Reabrir adjudicación** después de validar que no existan recepciones completadas ni facturas activas.
- El Acta Final usa el formato CUN GJU-FO52, con líneas, subtotal, IVA, total y firmas.
