# Fase RFQ / Orden de compra CUN

Versión de implementación inicial: `19.0.8.16.0` / v110.

## Decisiones funcionales confirmadas

1. La generación/reintento de RFQ está autorizada para:
   - Cotizador CUN asignado.
   - Gerente de Compras.
2. La primera RFQ se genera automáticamente cuando la Requisición entra en **Lista para compra**.
3. Después de crear la RFQ, los datos económicos y de adjudicación de la CPE quedan bloqueados.
4. Si la RFQ se cancela, la CPE vuelve a **Lista para compra**.
5. La RFQ cancelada se conserva como histórico y puede crearse una RFQ nueva.
6. La confirmación RFQ → Orden de compra usa el flujo y permisos estándar de Odoo Compras.

## Flujo implementado

```text
Adjudicación aprobada + proveedor CUN aprobado
        ↓
Lista para compra
        ↓ automático
purchase.order (RFQ)
        ↓
RFQ generada
        ↓ botón estándar Confirmar pedido
Orden de compra confirmada
```

Ganador externo:

```text
Pendiente de registro de proveedor
        ↓ onboarding CUN aprobado por NIT
Lista para compra
        ↓ automático
RFQ estándar Odoo
```

## Datos transferidos a la RFQ

Por cabecera:

- Proveedor ganador CUN (`res.partner`).
- Compañía de la Requisición.
- Moneda de la compañía.
- Comprador: Cotizador CUN asignado.
- Origen: `Requisición CPE000xx`.
- Vínculo explícito `purchase.order.cun_requisition_id`.

Por línea:

- Producto/servicio.
- Descripción adjudicada de la Requisición.
- Cantidad.
- Unidad de medida.
- Precio unitario adjudicado.
- Impuestos estándar Odoo adjudicados.

No se crea catálogo paralelo de impuestos y no se crea una Orden de compra directamente.

## Validaciones antes de crear RFQ

No se crea RFQ si:

- La CPE no está aprobada.
- El estado no es Lista para compra.
- La adjudicación no está aprobada.
- No existe proveedor ganador CUN aprobado.
- El ganador de propuesta no coincide con el proveedor vinculado.
- No existen líneas.
- Falta producto, descripción, cantidad, unidad o precio adjudicado.
- El producto/servicio no está habilitado para Compras.
- La unidad de medida no pertenece a la categoría de unidad del producto.
- Existen impuestos que no correspondan a Compras/compañía.
- Total adjudicado <= 0.
- Total adjudicado > presupuesto aprobado.
- Ya existe una RFQ/OC activa para la CPE.

## Cancelación y nueva RFQ

La cancelación se realiza con el botón estándar de Odoo sobre la RFQ.

Resultado:

```text
RFQ cancelada
→ se conserva purchase.order cancelado
→ CPE vuelve a Lista para compra
→ actividad al Cotizador
→ botón Generar nueva RFQ
```

Una RFQ CUN cancelada no se reactiva con **Restablecer a borrador**. Debe crearse un documento nuevo para conservar la trazabilidad.

La generación normal inicial sigue siendo automática. El botón de generación manual existe únicamente para:

- reintentar una generación automática que falló; o
- crear el reemplazo de una RFQ cancelada.

## Confirmación estándar Odoo

La RFQ mantiene los botones y permisos estándar de Compras.

- `draft` / `sent`: CPE = RFQ generada.
- `to approve`: CPE continúa = RFQ generada.
- `purchase`: CPE = Orden de compra confirmada.
- `cancel` antes de confirmar la compra: CPE = Lista para compra, si no existe otro documento activo.

La cancelación de una **Orden de compra ya confirmada** no abre por sí sola un
nuevo ciclo de RFQ. Esa situación no formó parte de la regla funcional
confirmada para esta fase y se conserva trazada sin inventar una transición.

## Prueba manual recomendada

### Caso A — CPE00018 existente de v109

1. Actualizar el addon a v110.
2. Abrir CPE00018.
3. Validar que exista una RFQ estándar Odoo vinculada.
4. Validar proveedor = ganador CUN aprobado.
5. Validar `Origen = Requisición CPE00018`.
6. Validar producto, cantidad, unidad, precio e impuestos contra adjudicación.
7. Confirmar que CPE muestre `RFQ generada`.
8. Abrir la RFQ desde la acción `Ver RFQ / OC` de la Requisición.

### Caso B — Confirmación

1. Revisar la RFQ.
2. Usar el botón estándar **Confirmar pedido**.
3. Verificar que Odoo la convierta en Orden de compra según permisos estándar.
4. Volver a la CPE.
5. Validar estado `Orden de compra confirmada`.

### Caso C — Cancelación de RFQ

1. Crear una CPE de prueba hasta RFQ generada.
2. Cancelar la RFQ con el botón estándar Odoo.
3. Validar CPE = `Lista para compra`.
4. Validar que la RFQ cancelada siga visible en `RFQ / OC`.
5. Validar actividad al Cotizador.
6. Pulsar `Generar nueva RFQ`.
7. Confirmar que se crea un nuevo `purchase.order` y no se reactiva el cancelado.

## Criterio de cierre

Esta fase no se considera cerrada hasta validar visualmente con capturas:

- [ ] RFQ automática.
- [ ] Datos de cabecera correctos.
- [ ] Líneas económicas correctas.
- [ ] Vínculo CPE ↔ RFQ.
- [ ] CPE bloqueada para cambios económicos/adjudicación.
- [ ] Cancelación vuelve a Lista para compra.
- [ ] Nueva RFQ conserva histórico.
- [ ] Confirmación estándar crea Orden de compra.
- [ ] CPE cambia a Orden de compra confirmada.
