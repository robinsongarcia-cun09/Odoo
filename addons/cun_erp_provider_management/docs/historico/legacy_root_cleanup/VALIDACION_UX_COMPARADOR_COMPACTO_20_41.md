# Comparador de ofertas CUN — interfaz compacta (19.0.8.20.41)

## Objetivo
Reducir información duplicada y espacio vertical del modal sin alterar cálculos de evaluación, ni adjudicación, selección o datos almacenados.

## Alcance exacto
- La matriz muestra **producto, cantidad, proveedor, total, precio unitario sin IVA, IVA y casilla de selección** por línea. El encabezado del proveedor indica si la propuesta llegó mediante formulario CUN o PDF histórico; la explicación detallada queda disponible pasando el mouse.
- El scroll **vertical y horizontal permanece únicamente en la matriz**. Se conserva su encabezado y la primera columna fijados.
- «Resultado de extracción» se transforma en un apartado cerrado por defecto («Origen de los datos y mensajes de extracción»).
- Las cinco condiciones comerciales y los cinco datos históricos de cada proveedor continúan accesibles, en «Condiciones comerciales y antecedentes de proveedores», cerrado por defecto. No se eliminan ni cambian los datos.
- El análisis conserva puntajes, clasificación y recomendación. El desglose completo por proveedor ahora está en «Ver justificaciones y desglose de puntajes».
- La sección antigua de navegación por producto (oculta/no utilizada) se retira de la vista. Se recupera la tabla para **corregir precios e IVA** en un apartado cerrado por defecto, manteniendo sus métodos de guardado y restablecimiento.
- El flujo de proveedor único, adjudicación por producto y los botones «Aplicar ganadores por producto», «Usar proveedor seleccionado», «Guardar correcciones» y «Restablecer valores de la propuesta» se conservan.

## Pruebas manuales en Odoo 19

1. **Abrir** una requisición en «Preparación de adjudicación», con al menos dos proveedores y dos productos.
   - Esperado: tabla compacta, nombre y origen del proveedor, producto, cantidad, total, sin IVA e IVA.
2. **Desplazar** la matriz verticalmente y horizontalmente.
   - Esperado: encabezados y columna de productos legibles, sin franjas blancas ni segundo scroll horizontal fuera de la matriz.
3. **Elegir proveedor por producto** en dos productos distintos.
   - Esperado: una casilla marcada por producto y el resumen de elegidos actualizado, sin cambiar la requisición todavía.
4. **Aplicar ganadores por producto**.
   - Esperado: pasan a la requisición sin aprobar ni confirmar órdenes de compra.
5. **Ampliar detalles comerciales y antecedentes** y **origen/extracción**.
   - Esperado: datos antes visibles en las filas inferiores continúan consultables; los detalles se pueden cerrar.
6. **Ampliar justificaciones y desglose**.
   - Esperado: aparecen ponderaciones y observaciones completas. Las propuestas incompletas no generan una recomendación definitiva.
7. **Probar modalidad de proveedor único**.
   - Esperado: selector de ganador y botón «Usar proveedor seleccionado» funcionan como antes; no aparecen checkboxes para seleccionar ganadores por producto.
8. **Corregir precio o IVA** usando «Corregir precios o IVA», guardar y abrir de nuevo la matriz.
   - Esperado: valores corregidos reflejados en totales, sin sustituir el PDF original. Usar «Restablecer valores de la propuesta» solo si desea descartar correcciones.

## Seguridad y límites
No se modificaron fórmulas de puntuación, proveedores ganadores, permisos, contratos, correos, actas, facturas ni integraciones. Validación realizada: sintaxis Python/XML y prueba aislada de generación HTML. **Pendiente**: validar la representación real del modal en el navegador y la actualización en la base local.
