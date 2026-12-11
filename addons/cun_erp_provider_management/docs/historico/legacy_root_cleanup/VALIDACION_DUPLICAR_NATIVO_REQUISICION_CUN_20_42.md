# Odoo 19 CUN — Validación del botón nativo «Duplicar» (v19.0.8.20.42)

## Alcance y decisión

Se conserva el menú estándar **Acciones → Duplicar** de `approval.request`.
La extensión se limita a registros cuyo `category_id` corresponde al XML ID
`cun_erp_provider_management.approval_category_cun_goods_services`.
Las demás categorías de Aprobaciones pasan sin cambios a `super().copy()`.

## Implementación

**Archivo:** `models/approval_cpefo02.py`.
**Método:** `ApprovalRequest.copy(self, default=None)`.

- Llama `super().copy(default=...)`, sin controlar, reemplazar ni añadir botones.
- Copia los productos por medio de nuevos comandos `Command.create` en `product_line_ids`.
- Copia de cada línea: `product_id`, `description`, `product_uom_id`, `quantity`, `cun_approved_budget_vat` y `cun_cost_center_id`.
- Conserva la justificación HTML `reason` que se muestra en la pestaña **Descripción**.
- Respeta `default` si fue entregado por otra llamada a Odoo (no lo modifica).
- No copia las invitaciones, el comparador, ganadores, precios adjudicados, órdenes,
  facturas, contratos, actas ni actividades del proceso. Los campos de control existentes
  tienen reglas `copy=False` o no forman parte de los nuevos `Command.create`.
- El estado y el nuevo consecutivo quedan a cargo del proceso nativo de creación
  de Odoo y de la configuración de categoría y secuencia CUN.

## Pruebas manuales obligatorias (ambiente local)

1. **Requisición CUN con múltiples productos:** abrir una requisición de prueba con 3 o más productos, descripciones, cantidades, presupuestos y centros de costo diferentes. Anotar los valores.
2. En **Acciones** (icono de engranaje) seleccionar **Duplicar**, exactamente el botón nativo.
3. Confirmar que se abre **una nueva** requisición, en **Borrador / Nueva**, con referencia nueva de la secuencia vigente (RQ).
4. En la pestaña **Productos**, confirmar mismo número de renglones, referencias, descripción comercial, unidad, cantidades, presupuesto aprobado y centro de costo. Probar que son registros independientes (editar el borrador nuevo no cambia el original).
5. En **Descripción**, confirmar que la justificación original se conserva y es editable en el borrador.
6. Comprobar que la copia no contiene adjudicación aprobada, proveedores invitados, OC, facturas, pagos, contratos, actas ni actividades originales. Los aprobadores deben ser los del flujo normal de una nueva requisición.
7. Radicar la requisición copiada y verificar que entra en el flujo normal CUN sin heredar el estado de la original.
8. **Prueba de no regresión:** abrir una aprobación de **otra categoría**, pulsar el mismo **Duplicar** y confirmar que su comportamiento es idéntico al de Odoo estándar.
9. **Prueba de valores:** si alguna línea histórica tiene presupuesto 0, el validador CUN puede impedir crear la copia. No se reemplazan importes por valores ficticios: corregir el origen si procede o revisar la regla antes de aprobar.

## Comprobaciones automatizadas efectuadas

- Sintaxis de todos los Python y XML del módulo.
- Pruebas aisladas del método: dos líneas con valores distintos, descripción HTML,
  categoría no CUN, respeto de valores `default` proporcionados externamente.
- Verificación de estructura e integridad del ZIP.

**No se ha ejecutado una prueba contra la base real `localhost:1869`: requiere actualizar
el módulo en ambiente local y confirmar el comportamiento del servidor.**
