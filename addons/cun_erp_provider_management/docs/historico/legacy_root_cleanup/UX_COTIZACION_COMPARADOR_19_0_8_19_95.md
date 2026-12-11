# UX Cotización y comparación de ofertas — versión 19.0.8.19.95

## Reglas de diseño aprobadas

- La pestaña **Cotización** se organiza en acordeones independientes: asignación y condiciones; proveedores y recepción; preparación/validación. Los apartados secundarios pueden plegarse sin perder valores.
- En la adjudicación, la **modalidad** se elige antes de abrir el **comparador**. Las dos opciones originales siguen disponibles.
- El modal **Comparación de ofertas** empieza por la **matriz** de precios, impuestos y condiciones, para ofrecer contexto antes de decidir.
- En modalidad **proveedor único**, aparece selección explícita del proveedor ganador para toda la requisición y permanece la acción **Usar proveedor seleccionado**.
- En modalidad **por producto**, aparece la tabla de ofertas con acción **Seleccionar** y estado de elección actual; cada selección afecta solamente a su producto. Nunca significa aprobación formal.
- Las explicaciones se muestran únicamente como iconos de información con tooltip al pasar el mouse; no como secciones numeradas, recuadros o avisos permanentes.
- Los botones de guardar correcciones, restaurar y cerrar siguen disponibles, y el envío formal a validación continúa en la requisición.

## Verificación manual en Odoo 19

1. Abrir requisición CPE00075 > Cotización: comprobar tres acordeones y conservar los datos al abrir/cerrar.
2. En preparación, elegir modalidad **proveedor único**; abrir el modal: matriz primero, campo de ganador único disponible y botón inferior para aplicar.
3. Elegir modalidad **por producto**; abrir el modal: matriz primero, tabla con **Seleccionar** y estado de elección actual, sin campo de ganador único.
4. Seleccionar proveedores distintos para dos productos; cerrar y verificar adjudicación, precios e IVA por línea.
5. Corregir precio / IVA y guardar; comprobar que el documento original no se altera.
6. Regresar a proveedor único; confirmar que el flujo anterior sigue operativo.
7. Enviar a validación con los permisos apropiados; comprobar que la selección por sí sola no adjudica de manera definitiva.
8. Verificar acceso por teclado y toque a la ayuda; los tooltips nativos por atributo `title` están optimizados para mouse y podrían requerir una mejora adicional para móvil.

## Alcance y limitaciones

Cambio de presentación XML, sin alterar métodos Python de adjudicación ni modelos de contratos, OC, inventario, presupuestos, proveedores y QR. Validación estática no equivale a validación real en Odoo; probar en una copia de base antes de actualizar producción.
