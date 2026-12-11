# CUN — 19.0.8.20.114 · Serial obligatorio en la fila de recepción

## Solicitud funcional

El requisito visual es que **Operaciones → Números de serie** informe por cada producto qué está pendiente, sin bloques de advertencia separados y sin una columna adicional «Serial CUN».

| Condición | Contenido de la columna «Números de serie» | Color |
| --- | --- | --- |
| Recepción CUN, producto con tracking=serial, cantidad a recibir > 0, seriales incompletos | **REQUERIDO** | Rojo |
| Recepción CUN, seriales completos para la cantidad real | **OK** | Neutro |
| Recepción CUN, producto sin serial obligatorio o sin cantidad a recibir | **—** | Neutro |
| Operación no CUN | `lot_ids` nativo de Odoo | Nativo |

## Solución técnica

- `stock.move.cun_serial_status`: selección computada que determina si hacen falta seriales por unidad recibida. Se reutiliza la lógica 113 de cantidad/seriales y las dependencias ORM; se etiquetan los estados como REQUERIDO/OK.
- Vista heredada `stock.view_picking_form`: en CUN oculta solo la columna visual nativa para presentar en su lugar el estado **dentro de «Números de serie»** mediante widget `badge` y `decoration-danger`; para operaciones no CUN conserva el campo `lot_ids` original.
- `column_invisible` depende de `parent.cun_central_receipt_required` y mantiene oculto el campo en borradores conforme a Odoo nativo.
- No se crean números de serie paralelos. **Detalles** abre el flujo estándar de `stock.move.line`; solo Odoo gestiona los lotes reales.
- Se elimina el bloque `alert` anterior, que no era lo solicitado.
- `button_validate`, `_action_done`, controles de firma y S3 permanecen intactos.

## Pruebas manuales en Odoo 19 Enterprise

1. Respaldar addon y base. Reiniciar Odoo, actualizar `cun_erp_provider_management` y forzar recarga de navegador (Ctrl+F5).
2. En `WH/IN/00060` con 1 unidad y sin serial, ver una insignia **REQUERIDO** roja en **Números de serie**, no arriba.
3. Pulsar **Validar**: el backend rechaza la recepción mientras falte el serial.
4. Abrir **Detalles**, crear/asignar el serial real y guardar; la insignia debe cambiar a **OK** neutra.
5. Probar 2 unidades con un solo serial: sigue **REQUERIDO**; con dos seriales válidos, **OK**.
6. Probar producto sin seguimiento por serial y una recepción no CUN (deben conservar el comportamiento esperado de Odoo).
7. Completar la firma CUN y validar: el estado terminado debe mantener OK para productos correctamente serializados.

### Límites de la revisión

Hay validación estática del addon y del XML; la visualización efectiva debe probarse en la instalación local. Las recepciones CUN muestran el indicador en vez del widget de etiquetas nativo en esa columna; los números efectivos se consultan y editan desde **Detalles**.
