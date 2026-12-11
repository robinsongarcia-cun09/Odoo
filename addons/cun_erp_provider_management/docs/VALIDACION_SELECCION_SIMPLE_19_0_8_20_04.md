# Selección sencilla de ganadores por producto — 19.0.8.20.04

- La izquierda muestra nombres legibles de productos y permite **Ver ofertas**.
- A la derecha se ven las ofertas solo del producto elegido. **Elegir proveedor** aplica precio e impuestos desde la oferta al producto de la requisición.
- Elegido es estado de solo lectura, no interruptor editable.
- **Finalizar selección y volver a requisición** requiere que cada producto tenga un ganador. No valida ni aprueba la adjudicación; esa acción sigue en la requisición.
- La edición de precios e IVA permanece dentro de **Correcciones de precio e IVA**, plegada por defecto.

## Pruebas
1. Instalar/actualizar en copia de pruebas. Abrir CPE00076 en Preparación de adjudicación.
2. Elegir modalidad por producto, abrir Comparación de ofertas. Comprobar nombres legibles en panel izquierdo.
3. Pulsar Ver ofertas del primer producto y Elegir proveedor para una oferta.
4. Cambiar al segundo producto, elegir otro proveedor. Comprobar que el primero mantiene su ganador.
5. Intentar Finalizar con productos sin ganador: debe listar productos faltantes.
6. Elegir ganadores de todos los productos y Finalizar: debe abrir la requisición, conservando precios e impuestos.
7. Confirmar que Enviar a validación sigue exigiendo el flujo normal y que no se generan OC por solo finalizar la selección.
8. Repetir en modalidad proveedor único: debe conservar el botón de aplicación existente.
