# CUN 19.0.8.19.96 — Correcciones de OC y recepción

- Las notificaciones de ganadores múltiples enumeran solo las líneas adjudicadas al destinatario; la OC continúa siendo documento económico definitivo.
- Las OC sin contrato no exigen actas contractuales. Con contrato se mantienen controles del expediente y acta de inicio.
- Indicador de estado de OC sin secuencia numérica; los botones operativos continúan sujetos a sus controles.
- Asistente de envío sin bloque informativo persistente.
- En stock.picking (recepción nativa CUN) es obligatoria la firma dibujada del receptor antes de validar; queda en el mismo picking.
- El acta de sede con QR permanece independiente. La firma no cambia facturas ni transferencias.

## Pruebas manuales obligatorias
1. Compras sin contrato: confirmar OC, abrir Enviar OC y verificar ausencia de bloqueo por actas.
2. Requisición con dos ganadores: comprobar que cada correo enumera solo los productos de su proveedor.
3. OC contractual: comprobar que el contrato activo y acta inicial todavía se exijan conforme a los controles existentes.
4. Inventario: intentar validar stock.picking CUN sin firma (error), firmar y volver a validar (éxito). Verificar las cantidades, seriales y el usuario.
5. Probar stock.picking no CUN y operaciones internas: deben seguir estándar sin firma CUN obligatoria.
6. Recepción por sede con QR: sigue siendo proceso separado.
7. Prueba regresión de proveedor no aprobado: esa OC permanece bloqueada, otra OC aprobada continúa.

**Pendiente de pruebas reales dentro de Odoo 19.** No es una versión certificada en instalación.
