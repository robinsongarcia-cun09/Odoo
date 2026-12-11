# CUN Odoo 19 — Validación de firma en PDF y contratación (v19.0.8.20.32)

## Alcance del cambio

1. El **PDF nativo de recepción de Inventario** (`stock.report_delivery_document`) muestra una constancia CUN y la imagen de la firma capturada en la pestaña **Recepción CUN**. Se mantiene el diseño y el funcionamiento del PDF estándar y del acta CUN independiente.
2. Se habilita desde el **encabezado de una requisición aprobada** el botón **Contrato CUN / Actas** únicamente cuando su **presupuesto aprobado** supera `SMMLV del año × 45`. El botón abre/crea el expediente contractual general que agrupa contratos por proveedor adjudicado. No se vuelven a activar los menús de distribución, fondos, activos ni sedes.
3. Las actas contractuales existentes siguen ligadas al contrato individual por proveedor. En el expediente, cada contrato tiene adjuntos **Acta de inicio** y **Acta de fin**; no se altera la validación de OC ni se generan actas automáticamente en esta versión.

## Aclaración sobre el umbral

El registro del módulo contiene **2026 = $1.750.905**, por lo que 45 SMMLV equivalen a **$78.790.725**. Una OC de **$46.380.250** NO demuestra por sí sola que la requisición sea contractual: la regla implementada toma el presupuesto aprobado total de la requisición (suma de las líneas con IVA). En `CPE00078`, verificar ese presupuesto y la configuración real de 2026 antes de evaluar la ruta contractual.

## Pruebas manuales

### A. Recepción firmada y PDF nativo

1. Abrir `WH/IN/00032` desde Inventario o desde la OC `P00051`.
2. En la pestaña **Recepción CUN** verificar que el campo **Firma del receptor** contenga una firma dibujada. Si está vacío en un movimiento ya hecho, no inventar firma ni asignarla sin evidencia: el PDF deberá indicar que no consta firma.
3. Abrir **Imprimir → Nota de recepción de bienes** (o **Albarán de entrega**, nombre dependiente del idioma). La última sección del PDF debe mostrar **CUN · Constancia de recibido en almacén central**, receptor, fecha, observaciones y la firma si existe.
4. Confirmar que el diseño original, productos y cantidades del PDF siguen iguales.
5. Probar recepción ajena a CUN: NO debe añadirse constancia CUN.

### B. Umbral contractual

1. En Compras → Configuración → **SMMLV anual CUN** verificar que el año y valor 2026 sean correctos para las pruebas.
2. Abrir una requisición aprobada con presupuesto <= $78.790.725: **no** debe aparecer **Contrato CUN / Actas**. La OC directa debe mantener su flujo actual.
3. Preparar una requisición **de prueba** con presupuesto aprobado $80.000.000 o más y adjudicación aprobada: debe aparecer **Contrato CUN / Actas** en el encabezado.
4. Abrir el botón, crear contrato individual por cada proveedor adjudicado, cargar el acta de inicio firmada y activar los contratos. Después confirmar la OC de ese proveedor.
5. Comprobar que si falta contrato activo o acta de inicio, la confirmación sigue bloqueada por las validaciones existentes.
6. Tras recepciones nativas firmadas, facturación y cumplimiento, adjuntar el acta de fin a cada contrato y usar **Cerrar contrato**. El expediente se cierra solo cuando todos los contratos estén finalizados.
7. Crear otra prueba por $78.790.725 exactos: bajo la regla acordada de **supera 45 SMMLV**, debe quedar sin contrato (igualdad NO supera).

## Límites de esta verificación

La validación de XML y Python desde el ZIP no equivale a instalar ni renderizar en Odoo. Se requiere realizar las pruebas anteriores sobre copia de la base local antes de producción.
