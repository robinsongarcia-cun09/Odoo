# VALIDACIÓN 19.0.8.20.19 — Franja superior OC / facturas / pagos

## Cambios aplicados
- Se movió el resumen ejecutivo de OC / facturas / pagos desde el cuerpo del formulario a la franja superior de la requisición CUN.
- Se mantuvo la lógica existente de contadores, estados y accesos.
- Se compactó el diseño para que funcione como tablero ejecutivo debajo de las acciones principales.

## Validación sugerida
1. Abrir una requisición CUN con OC creadas.
2. Confirmar que las tarjetas aparecen debajo de los botones principales y antes del contenido del formulario.
3. Verificar que los contadores y los botones "Ver órdenes", "Ver facturas" y "Ver pagadas" conservan la funcionalidad actual.
4. Validar responsive básico en un ancho menor de pantalla.
