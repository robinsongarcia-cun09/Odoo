# Validación de matriz 19.0.8.20.06

Cambios: scroll vertical/horizontal independiente, cabecera de proveedores y primera columna fijas, persistencia visual de selecciones por producto durante actualizaciones del widget.

## Pruebas manuales
1. Abrir CPE00076 con varios proveedores y productos en modalidad por producto.
2. Desplazar la matriz verticalmente y horizontalmente: cabecera y columna Producto permanecen fijas.
3. Marcar proveedor A en producto 1, proveedor B en producto 2 y proveedor C en producto 3, sin cerrar modal. Deben permanecer tres marcas, una por producto.
4. Cambiar solo el ganador del producto 2 y comprobar que 1 y 3 conservan sus marcas.
5. Al desplazarse y marcar otra oferta, la matriz no debe regresar arriba ni a la izquierda.
6. Usar Escoger proveedores: verificar traslado de los tres ganadores y valores a la requisición, sin aprobación automática.
7. Comprobar proveedor único: mismo funcionamiento anterior.
