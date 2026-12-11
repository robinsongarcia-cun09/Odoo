# Validación UX 19.0.8.19.93 (candidata)

## Objetivo
Hacer visible la selección de ganadores múltiples: modalidad y apertura del comparador juntas, selección por producto al inicio del modal, marca de oferta elegida, y comparación detallada plegable. Mantener proveedor único y flujos posteriores.

## Pasos manuales Odoo 19
1. Respaldar la base y actualizar módulo en copia de pruebas.
2. Abrir requisición CPE00075 en Preparación de adjudicación; comprobar que el selector Modalidad y botón **Comparar ofertas y elegir proveedores** están juntos al inicio.
3. Elegir **Un proveedor ganador por producto** y abrir comparador: debe aparecer primero la tabla de ofertas por producto.
4. Pulsar **Adjudicar** para Silla con proveedor A. Debe marcarse **Elegido** solo en esa combinación y mantenerse abierto el modal.
5. Pulsar **Adjudicar** para Caja con proveedor B. Deben mantenerse ambos ganadores, precio e IVA de cada oferta al regresar a la requisición.
6. Expandir matriz comparativa, revisar datos comerciales y contraer. Revisar que en pantallas estrechas el scroll horizontal solo afecta a tablas.
7. Cambiar a modalidad de proveedor único en una requisición nueva y comprobar selección global y precarga antigua.
8. Corregir precio/IVA: guardar correcciones antes de adjudicar; verificar que el PDF no cambie.
9. Validar envío al validador, presupuesto, creación de OC, contratos y bloqueo de proveedores nuevos en registros de prueba.

## Riesgos / limitaciones
No se han ejecutado pruebas en entorno Odoo; la forma exacta de desplegar `<details>` debe verificarse en el cliente web de la instalación. La elección sigue siendo precarga de adjudicación y no constituye aprobación.
