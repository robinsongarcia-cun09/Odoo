# Validación modal de ofertas y adjudicación por producto (19.0.8.19.90)

## Alcance
- Mantiene el modal y el flujo tradicional de un único ganador.
- En modalidad por producto aparece **Elegir este producto** en cada línea de oferta dentro del modal.
- Solo actualiza proveedor, precio e impuestos de la línea elegida; la validación posterior continúa obligatoria.
- Si el usuario editó precio o IVA debe guardar las correcciones primero.
- Añade la justificación general en modo múltiples ganadores, requerida por la validación previa.

## Pruebas manuales
1. Hacer respaldo y actualizar módulo en base de pruebas. Abrir requisición en preparación; elegir proveedor único y verificar que el modal conserve **Usar proveedor seleccionado** y que precargue como antes.
2. En una requisición NUEVA con varias ofertas recibidas, elegir modalidad **Un proveedor ganador por producto**. Abrir modal **Comparación de ofertas**. En una oferta del producto A pulsar **Elegir este producto**. El modal debe continuar abierto. Cerrar y comprobar que solo producto A tiene proveedor/precio/IVA precargados.
3. Repetir con producto B y proveedor diferente. Verificar que producto A no se haya modificado.
4. Corregir IVA/precio en el modal: primero **Guardar correcciones**, luego elegir la línea. Comparar importes con el PDF.
5. Completar **Motivo de adjudicación por producto** y validador. Enviar a validación y comprobar dos órdenes por proveedor al aprobar.
6. Probar intento de usar acción fuera de preparación: debe bloquear. Probar una oferta sin precio: debe bloquear.
7. Regresión de una requisición histórica de proveedor único: la elección y OC deben funcionar igual.

## No certificado
No se ha instalado ni ejecutado funcionalmente en el Odoo local del usuario. Validaciones estáticas Python/XML y empaquetado solamente.
