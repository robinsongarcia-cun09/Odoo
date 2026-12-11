> **Actualización 19.0.1.5.2:** Opciones calculadas solo en borradores, selección ordenada con prefetch y exclusión de bienes con condición deteriorada o reparación; verificación transaccional al enviar/preparar. Detalle: [AJUSTES_INSTITUCIONALES_152.md](AJUSTES_INSTITUCIONALES_152.md). Las secciones anteriores se conservan como historial cuando corresponda.

# Selección automática de serie y acceso al producto — Odoo 19 CUN

**Versión:** 19.0.1.4.9  
**Alcance:** nuevas solicitudes, sin cambios en flujos históricos.

## Reglas funcionales

- Los bienes solicitables deben ser inventariables (`is_storable`) y rastrearse por número de serie único (`tracking = serial`). Un lote (`tracking = lot`) no equivale a una serie de una unidad.
- La lista se limita a productos con al menos una unidad física disponible en la sede y ubicación elegidas. La serie debe existir en `stock.lot` y corresponder exactamente a `product.product` (variante).
- Al agregar o cambiar el producto se ejecuta el onchange de la línea y se busca una serie libre distinta a las usadas en otras líneas de la misma solicitud. Se ordenan los resultados para obtener una elección determinista.
- Se conserva una serie válida que ya venga preseleccionada desde el dashboard. Si la variante cambia se descarta la serie anterior y se elige una del nuevo producto.
- Las altas mediante ORM cuentan con respaldo de selección de serie. Si no hay stock disponible la línea no inventa un serial y la validación de envío impide confirmar la solicitud.
- Al enviar la solicitud se verifica nuevamente la disponibilidad para evitar asignaciones duplicadas o series de otra sede. La reserva y el traslado siguen siendo nativos.
- El botón **Ver producto** de las líneas y del panel abre `product.product` en modo formulario y usa los permisos estándar (no `sudo`).

## Protección de datos y compatibilidad

No cambia tablas ni series históricas. No altera `stock.quant` directamente ni crea traslados, firmas o documentos al cambiar un producto. Los nombres de campos y métodos siguen en inglés; todos los mensajes visibles siguen en español.

## Pruebas obligatorias antes de cerrar

Cambiar Dell por HP desde un borrador, crear dos líneas del mismo producto con series distintas, añadir producto sin disponibilidad, cambiar de sede, abrir ficha nativa como Gestor y Solicitante, guardar, enviar, reservar, confirmar entrega y verificar que la serie en acta y picking es la seleccionada. Comprobar que no haya acceso no autorizado a inventario.
