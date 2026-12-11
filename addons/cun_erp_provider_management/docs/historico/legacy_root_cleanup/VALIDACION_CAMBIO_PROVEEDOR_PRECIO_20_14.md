# Pruebas manuales v19.0.8.20.14 — Cambio de proveedor desde Productos a adjudicar

## Alcance
En modalidad por producto, al cambiar el proveedor directamente en la línea de la requisición debe precargarse el precio unitario e IVA de su oferta almacenada. No se modifica el comparador ni el modo de un único proveedor para toda la requisición.

## Casos de prueba
1. Abrir CPE00077 en preparación de adjudicación y escoger modalidad un ganador por producto.
2. En Productos a adjudicar, cambiar el proveedor de una línea que tenga ofertas con precios distintos.
3. Esperado: cambian inmediatamente precio, impuesto y total en esa línea. Guardar y reabrir; deben persistir.
4. Abrir Comparación de ofertas; debe resaltar el nuevo proveedor en la misma línea.
5. Verificar que cambiar una línea no altera los demás productos.
6. Cambiar al proveedor original; debe restaurarse su precio e impuesto de oferta.
7. Si no existe una línea de oferta para ese proveedor y producto, precio/impuestos no deben conservar los datos del proveedor anterior. El precio queda 0 e impide la validación hasta resolver el caso.
8. Comprobar que la modalidad proveedor único sigue usando su flujo histórico.
9. Verificar que la matriz mantiene ambos scroll internos y su apariencia.

No se han ejecutado pruebas funcionales reales contra el servidor local Odoo.
