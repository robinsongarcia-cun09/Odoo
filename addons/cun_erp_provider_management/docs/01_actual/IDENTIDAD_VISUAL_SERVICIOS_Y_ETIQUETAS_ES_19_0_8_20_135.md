# CUN Compras — v19.0.8.20.135

## Alcance aprobado

1. En **Requisiciones CUN (CPE)**, la pestaña estándar «Descripción» se presenta como **«Justificación»**. Es solo una etiqueta visual por el script backend ya existente; las otras categorías de `approval.request` conservan su pestaña nativa y el campo `reason` no cambia.
2. En evaluaciones CUN, el campo técnico `phase` se presenta **Fase** en sus modelos y vistas. Se normalizan también las etiquetas visibles en español de responsable, estado, fecha y servicio. Los valores técnicos (`initial`, `requester`, `closing`, `draft`, etc.) permanecen intactos.
3. El reporte activo de constancia de servicios `cun.purchase.service.movement` (`CUN-SRV`) incorpora encabezado **verde CUN #08783e**, acento institucional **#85c900**, logo oficial del módulo embebido en línea, resumen, detalle, observaciones, firma y aclaraciones según tipo de movimiento.
4. Se armoniza visualmente el reporte legado `cun.purchase.service.receipt` para futuras impresiones.
5. Los PDFs ya firmados y almacenados en AWS S3 permanecen inmutables; la nueva plantilla aplica a **nuevas constancias**. No se reescribe evidencia histórica.

## Límites de la intervención

- Sin cambios en cantidades de Inventario ni servicios, facturación, impuestos, evaluación (cálculo o eventos), contratos, actas, repositorio S3 o seguridad.
- `no_reset_password=True` se conserva.
- La visualización de «Justificación» solo se activa cuando el formulario exhibe el marcador CUN `o_cun_cpe_dom_marker`.

## QA en localhost:1869 y luego Odoo.sh (rama de desarrollo)

1. Crear o abrir `approval.request` de categoría CUN-CPE: pestaña **Justificación**. Comprobar color de obligatorio cuando está vacía; justificar y observar que desaparece la señal roja.
2. Abrir una solicitud de aprobación de otra categoría: la pestaña mantiene su etiqueta nativa (no se cambia a Justificación).
3. Entrar a OC > Evaluaciones CUN, encuestas, plantillas y auditorías: comprobar **Fase**, **Estado**, **Proveedor**, **Evaluador**, **Evaluada el** sin etiquetas por defecto en inglés.
4. Generar una **nueva** constancia firmada de servicio: logo CUN visible sobre encabezado verde, datos correctos, filas, firma, observaciones y pie.
5. Probar devolución y reconfirmación documental; cada variante debe tener un título específico y conservar las cantidades originales.
6. Abrir el PDF desde el visor modal CUN y descargar desde S3; confirmar integridad de la evidencia.
7. Validar que facturas, compras, contratos, actas y recepción de bienes mantienen comportamiento anterior.

La revisión estática y el ejemplo de diseño no sustituyen una prueba de renderización QWeb dentro de Odoo 19.
