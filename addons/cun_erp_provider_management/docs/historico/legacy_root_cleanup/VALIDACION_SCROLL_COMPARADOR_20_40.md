# Corrección visual de la matriz de ofertas – v19.0.8.20.40

## Problema observado
Al hacer scroll vertical dentro de la matriz, las filas separadoras «Resumen comercial» y «Contexto nativo de Odoo» aparecen como franjas blancas que tapan el encabezado del proveedor.

## Causa
El HTML creaba dichas filas con `td colspan="99"`. Las reglas globales del comparador trataban la celda como primera columna fija (`position: sticky; z-index: 6`), por delante de la cabecera de proveedores (`z-index: 5`).

## Corrección
- Se sustituyó cada celda `colspan=99` por una fila con una celda por columna: una etiqueta y celdas vacías para cada proveedor.
- La cabecera de proveedores queda encima del contenido; la columna Producto permanece fija a la izquierda.
- Las filas separadoras tienen un fondo uniforme y altura definida.
- Se conserva el desplazamiento vertical y horizontal **dentro de la matriz** y el scroll general del modal.
- No se cambió la adjudicación, el selector de proveedores, los precios, el IVA o el guardado de correcciones.

## Prueba manual de Odoo 19
1. Actualizar el módulo desde Aplicaciones, reiniciar Odoo y forzar recarga del navegador (`Ctrl + Shift + R`).
2. Abrir una requisición en Preparación de adjudicación y pulsar «Comparación de ofertas».
3. Mover el scroll **vertical de la matriz** hasta «Resumen comercial» y «Contexto nativo de Odoo». **Esperado:** ninguna franja blanca oculta el nombre del proveedor; los separadores están alineados.
4. Mover el scroll **horizontal de la matriz** con 3 o más proveedores. **Esperado:** la columna Producto permanece fija y las cabeceras de proveedores se mantienen legibles.
5. Elegir un ganador por producto, mover ambos scrolls y volver al producto. **Esperado:** la elección no se pierde y no se cierra el modal.
6. Cerrar el comparador. **Esperado:** el formulario de requisición conserva su funcionamiento habitual.

**Nota:** revisión estática realizada en el paquete ZIP; la prueba visual real debe realizarse en el navegador del entorno local.
