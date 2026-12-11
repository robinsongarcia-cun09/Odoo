# Comparación de ofertas — UX matriz 19.0.8.19.99

## Alcance
- Matriz comparativa con scroll vertical y horizontal propios.
- Nombres de proveedores fijos en cabecera al desplazar hacia abajo.
- Columna Producto fija al desplazar lateralmente.
- Intersección Producto/Proveedor con prioridad visual y filas más compactas.
- No cambia la lógica de puntuación, correcciones, selección de ganador único o por producto, ni la generación de OC.

## Validación manual Odoo 19
1. Instalar/actualizar el módulo en una copia de pruebas, reiniciar si es necesario y refrescar con Ctrl+F5.
2. Abrir una requisición con varias ofertas y el modal Comparación de ofertas.
3. En la matriz, desplazar verticalmente: los nombres de proveedores permanecen visibles en la cabecera.
4. Desplazar horizontalmente: la primera columna de nombres de productos permanece visible.
5. Combinar desplazamientos, usar rueda del ratón y Shift+rueda o barra inferior, verificar que no se solapen cabeceras.
6. Abrir y cerrar el acordeón de matriz, corregir precios/IVA y comprobar los dos modos de selección; no deben perder valores.
7. Comprobar en una ventana angosta y con 5+ proveedores. Comprobar que el resto del modal sigue desplazándose para ver las otras secciones.

## Criterio de aceptación
Scroll multidireccional usable, encabezados legibles y resultados funcionales idénticos a 19.0.8.19.98. El diseño debe comprobarse en el navegador real; sintaxis correcta no garantiza que el CSS se aplique bajo la sanitización del widget HTML.
