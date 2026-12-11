# Validación manual Odoo 19 — v19.0.8.20.33

**Ambiente recomendado:** una copia de la base local. No ejecutar esta prueba en producción sin respaldo.

## A. Botón de actualización contable

1. Abrir una requisición con OC y facturas como `CPE00080`.
2. Verificar que **Actualizar flujo contable** ya no aparece.
3. Confirmar que permanecen `Ver OC` y los tres botones estadísticos en la franja superior.
4. Contabilizar una factura de prueba y comprobar el estado consolidado. El método de sincronización no se ha eliminado.

## B. Comparación de ofertas por producto

1. Crear una requisición de prueba con dos productos y dos proveedores con propuestas diferentes.
2. Seleccionar modalidad **Un proveedor ganador por producto**.
3. Elegir un proveedor distinto por línea, enviar y validar.
4. En **Comparación de ofertas**, ver **Seleccionado para este producto** solo en la celda que corresponde al ganador de esa línea, no en toda la columna de un proveedor.
5. Comprobar la etiqueta **Menor valor ofertado** por producto (IVA incluido). Si el adjudicado es otro, deben verse ambas referencias sin cambiar la decisión humana.
6. Revisar la matriz de condiciones comerciales debajo y probar scroll horizontal/vertical. En modalidad de proveedor único, conservar el indicador de ganador a nivel de propuesta.
7. No debe aparecer el bloque explicativo de evidencia encima de la matriz; sí deben existir los PDF originales.

## C. Secuencia RQ

1. Revisar última referencia histórica (por ejemplo `CPE00080`). No debe cambiar.
2. Crear una requisición nueva, guardar y confirmar referencia `RQ...` con numeración continuada.
3. Validar que la solicitud mantiene sus productos, aprobadores, cotización y OC, y que no se duplican números.
4. Si Odoo aún genera `CPE`, revisar en Aprobaciones la categoría **Requisición de compras**, campo Código y su secuencia técnica; comprobar que la migración se ejecutó al actualizar el módulo.

## D. Filtro por proveedor de facturas

1. Abrir una requisición con varios proveedores que tengan facturas y/o notas crédito.
2. Pulsar **Facturas de proveedores**. La lista debe agruparse automáticamente por **Proveedor**.
3. Desplegar un proveedor y comprobar que sus facturas y notas crédito se muestran sin cambiar los documentos ni el total neto.
4. Quitar el filtro/agrupación desde Buscar y comprobar que vuelve la lista normal; usar el filtro por proveedor del campo de búsqueda.

## E. Correo de adjudicación múltiple

1. En una requisición de dos o más productos, adjudicar un producto a Proveedor A y otro a Proveedor B.
2. Enviar y validar la adjudicación usando correos de prueba.
3. Cada proveedor debe recibir **el diseño completo original de correo CUN**, con logo, saludo, identificación de requisición y pie; dentro del cuerpo debe aparecer una tabla **solo con sus productos seleccionados**, cantidad y precio unitario.
4. No debe existir una segunda tabla fuera del pie ni la explicación repetitiva «Esta selección es parcial...».
5. Simular un proveedor candidato nuevo; su correo de registro también debe usar el mismo diseño y tabla, incluyendo enlace seguro de registro.

## Criterio de avance

Continuar cuando los cinco casos se validen sin RPC_ERROR, sin pérdidas de funcionalidad previa en adjudicación, creación de OC, contratos/actas SMMLV o facturación. Documentar toda diferencia observada antes de modificar reglas de negocio.
