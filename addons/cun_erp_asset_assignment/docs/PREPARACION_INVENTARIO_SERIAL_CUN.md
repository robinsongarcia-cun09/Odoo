# Diagnóstico de trazabilidad para Inventario CUN

## Alcance y responsabilidad
Codex solo consulta y, previa autorización, prepara datos en una base de pruebas mediante el ORM de Odoo. ChatGPT mantiene el código del addon.

## DESK0005 (antecedente del diagnóstico 2026-11)
Se reportaron existencias positivas de `DESK0005` con seguimiento `serial` pero sin identificador de serie. No se deduce ningún número de serie a partir del código del producto ni de una fila de `stock.quant`.

Antes de intentar entregar ese escritorio, el responsable de Inventario debe verificar si la política real requiere series físicas. Si es así, se debe identificar físicamente cada unidad y conciliar su trazabilidad mediante el procedimiento nativo autorizado. Si no se necesita seguimiento individual, el responsable de Inventario debe evaluar y aprobar un eventual cambio de seguimiento; no hacerlo automáticamente desde el módulo.

## Productos de prueba
Utilice un producto con `tracking=none` y existencia libre, o un producto con lotes/series ya registrados en `stock.quant`. El módulo `19.0.1.3.1` vincula automáticamente el lote/serie real utilizado por la reserva nativa al preparar la entrega. No inventa stock, números, compras ni facturas.

## Criterios de aceptación
- Preparar una entrega de producto no rastreado sin pedir lote.
- Preparar una entrega de producto rastreado con lote/serie existente sin capturar el identificador manualmente.
- Bloquear stock serializado sin identificación física y explicar la corrección de datos que corresponde.
- Preservar los lotes en el acta y al devolver el bien.
