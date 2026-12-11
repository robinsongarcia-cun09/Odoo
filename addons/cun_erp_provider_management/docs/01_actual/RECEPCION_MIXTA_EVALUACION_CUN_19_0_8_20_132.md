# CUN Compras — recepción mixta y evaluación del área (19.0.8.20.132)

## Objetivo del ajuste

En una orden de compra CUN que mezcla bienes y servicios, **la Evaluación Final – Área Solicitante** se habilita únicamente cuando la totalidad de ambos tipos de líneas se haya recibido, con su evidencia firmada. La recepción física sigue siendo un `stock.picking` nativo; la aceptación de servicios continúa en el registro documental CUN, sin movimientos de inventario.

### Caso de referencia P00093 / RQ00105

- Servicio de cableado: 1 solicitado, 1 recibido mediante constancia CUN.
- Portátil Apple: 1 solicitado, 0 recibido por inventario.
- Resultado esperado: la evaluación del área **no** debe aparecer como disponible ni bloquear la facturación parcial, hasta que se registre y firme el recibido del portátil. Después de recibir ambos, se activa la encuesta pendiente del área.

## Regla de activación

- Se consideran solo las líneas reales de producto (bienes tipo `consu` y servicios `service`) con cantidad solicitada positiva; se excluyen secciones, notas y anticipos.
- **Bienes:** cada línea debe tener `qty_received >= product_qty` **neto de devoluciones**, y existir recibido nativo `done` con firma del responsable CUN; no sirve únicamente que una recepción tenga firma si otra línea sigue pendiente.
- **Servicios:** cada línea debe alcanzar la cantidad solicitada mediante su registro de aceptación CUN (recibos anteriores firmados y movimientos cuantitativos de servicio, incluyendo devoluciones). No se sustituyen con productos ficticios de inventario.
- Un recibido parcial de bienes o servicios no activa la evaluación del área. La tercera evaluación de Compras continúa vinculada a la creación de borrador de factura según la versión 128.
- Las encuestas **pendientes ya creadas antes del ajuste** se ocultan del botón automático y no pueden abrirse/finalizarse hasta completar las evidencias. No se borra ni altera una evaluación histórica finalizada.
- El paso `create_bill` no bloquea facturación parcial con una encuesta de área que todavía no puede activarse. Se conservan las reglas propias de contratos y actas, de forma independiente.

## Visualización en recepción nativa

En **Inventario → Recepción** de una OC mixta, la vista `stock.picking` conserva `Operaciones` y `Recepción CUN`. Se añade una pestaña **Servicios recibidos CUN** (solo lectura), que muestra:

1. Los servicios de la OC, cantidades solicitadas, aceptadas y pendientes.
2. Las constancias existentes (recibidos, devoluciones y confirmaciones documentales), identificador y fecha.
3. Los recibidos históricos firmados, cuando existan.

No se crean `stock.move`, `stock.move.line`, `stock.picking` adicionales por servicios. No se modifica `qty_received`, `invoice_status`, las facturas, sus líneas, las firmas, contratos o S3. Para OCs solo de servicios, se mantiene la pestaña **Servicios CUN** de la propia OC; Odoo no genera una recepción de Inventario porque no hay bienes físicos.

## Validación de regresión requerida en localhost:1869

| Escenario | Resultado esperado |
| --- | --- |
| Servicio completo, bien pendiente | Evaluación del área no disponible; recepción nativa muestra servicio recibido |
| Bien completo, servicio parcial | Evaluación no disponible |
| Bien y servicio completos con firmas | Evaluación del área se habilita una sola vez |
| Dos bienes, uno pendiente | Evaluación no disponible |
| Cantidad recibida pero firma de bien ausente | Evaluación no disponible |
| Devolución parcial posterior | El cálculo de completitud vuelve a ser falso para posteriores activaciones; reglas históricas de anulación se conservan |
| Factura parcial antes de completar recepción | Conserva facturación CUN/nativa permitida sin activar anticipadamente evaluación del área |
| OC solo bienes | Comportamiento nativo con firma y evaluación al completar todos |
| OC solo servicios | Comportamiento de constancias CUN, sin picking falso |
| Otra OC sin requisición CUN | No cambia la recepción de Odoo |
| OC con contrato | Firmas/actas y prerequisitos originales permanecen separados |

## Pruebas ejecutadas fuera de Odoo

- Sintaxis Python y parseo XML.
- Nueve escenarios del predicado de recepción completa con objetos simulados (sin ORM ni DB).
- Referencias del manifiesto e integridad ZIP.

**Límite:** estas comprobaciones no sustituyen instalar/actualizar el módulo en Odoo 19 con PostgreSQL y completar las pruebas transaccionales de la tabla anterior.
