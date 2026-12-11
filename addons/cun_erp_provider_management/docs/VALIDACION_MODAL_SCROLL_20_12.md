# Validación de modal de comparación - 19.0.8.20.12

1. Reiniciar Odoo, actualizar módulo, recargar activos con Ctrl+Shift+R.
2. Abrir CPE00076, comparación de ofertas.
3. Confirmar que no existe barra horizontal en el modal general.
4. Dentro de la MATRIZ, hacer scroll horizontal y vertical. La primera columna de productos y el encabezado de proveedores deben quedar fijos.
5. Bajar por el resto del modal; evaluación, etiquetas y pie siguen visibles sin recortes.
6. Cambiar el ganador de un producto; comprobar que los restantes no cambian.

La instalación y la renderización deben comprobarse en Odoo local; la sintaxis CSS no garantiza el comportamiento en todas las vistas.
