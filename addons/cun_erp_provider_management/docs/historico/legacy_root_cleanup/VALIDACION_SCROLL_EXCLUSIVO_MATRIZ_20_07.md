# Scroll exclusivo de la matriz — 19.0.8.20.07

- Solo la matriz `.cun-cmp-scroll` tiene desplazamiento horizontal.
- Los encabezados de proveedores se fijan al desplazar la matriz hacia abajo.
- La columna Producto queda fija al desplazarse horizontalmente.
- El resto del modal se desplaza verticalmente como siempre.

## Validación
1. Abrir CPE00076 y Comparación de ofertas.
2. Mover la barra horizontal interna de la matriz: Producto debe quedar visible.
3. Mover la barra vertical interna de la matriz: nombres de proveedores visibles.
4. Usar la rueda fuera de la matriz: desplazar el modal verticalmente.
5. Cambiar selecciones y confirmar que no salte el scroll.

**Alcance**: esta versión corrige únicamente el scroll de la interfaz 20.06. No implementa aún cantidades adjudicadas a varios proveedores para un mismo producto.
