# Flujo integral CUN — decisiones aprobadas (19 octubre 2026)

## Objetivo
Mantener un único addon `cun_erp_provider_management` y la funcionalidad existente: invitación de cotizaciones, comparador PDF editable, portal, aprobaciones, AWS S3, comunicaciones y compras. No usar Gemini/OpenAI en validación PDF; conservar OCR, extracción de texto y reglas Python.

## Reglas vinculantes
1. El módulo se refiere al comparador como **Comparación de ofertas**. La adjudicación futura será **por producto** (un ganador por línea), elegida por el encargado. Nunca inferir que renombrar el comparador implementa multiadjudicación.
2. Valor global de la requisición **superior** a 45 SMMLV (umbral parametrizable por vigencia): expediente contractual general y contrato individual por proveedor adjudicado. Contrato firmado -> acta de inicio -> OC.
3. Solo requisiciones sujetas a contratos permiten OC sucesivas a lo largo de varios meses: validar fecha, saldo y obligaciones del contrato por proveedor. Bajo umbral: compra directa, sin actas contractuales.
4. Por cada adjudicatario se genera su propia OC; varios productos del mismo proveedor se agrupan. La existencia de proveedor nuevo NO bloquea las OC de proveedores aprobados: se permite borrador de OC nueva y se bloquea confirmación indicando motivo.
5. Recepción de proveedor en **almacén central**, luego factura de proveedor; distribución posterior a sedes. Mantener recepción parcial y saldo pendiente.
6. Tras OC planificar distribución de productos y presupuesto por sede, con fondo y centro de costos de la sede. La afectación presupuestal CUN solo ocurre por cantidades **efectivamente aceptadas por la sede**, sin duplicar factura o asientos. Requiere confirmación de Finanzas si implica contabilización analítica adicional.
7. Acta de recibido por sede: QR es enlace de acceso, **NO firma automática**. Usuario autorizado revisa cantidades y seriales y dibuja firma dentro del aplicativo; acceso directo sin QR también permitido. Firma y confirmación solo una vez, con trazabilidad, recepciones parciales y novedades.
8. Activos: serial individual, sede, empleado responsable, acta de asignación y relación con activo fijo contable según política de capitalización.
9. Acta de fin contractual solo cuando sedes han recibido y firmado, y todas las obligaciones del contrato están cumplidas.
10. Preservar todas las funciones anteriores, migración sin pérdida de datos y permisos existentes. No reinterpretar una requisición ya adjudicada histórica como multiadjudicación por cambiar el texto.

## Estado del código base 19.0.8.19.85
- Incorporada recepción por sede con QR/firma y desconexión de IA externa; pruebas funcionales en Odoo pendientes.
- La adjudicación subyacente sigue usando `cun_proposed_winner_invitation_id` único; requiere nueva entidad de adjudicación por línea, validaciones, comparador y generación/seguimiento de múltiples OC.
- Contrato por proveedor, umbral de 45 SMMLV, presupuesto por sede al aceptar y activos vinculados están pendientes de desarrollo.
- La versión de este documento corrige la etiqueta del comparador, **no** implementa por sí sola los puntos pendientes.

## Pruebas de regresión obligatorias
Caso un ganador para todas las líneas; ganador A para producto 1/B para producto 2; proveedor B pendiente de registro con OC B bloqueada y OC A funcional; requisición >45 SMMLV con expediente y contratos A/B; OC sucesivas solo bajo contrato vigente y con saldo; recepción central parcial; factura parcial; distribución a sedes y aceptación parcial; QR sin auto-firma; restricciones de acceso; fondos sin duplicar gasto; documentos PDF protegidos rechazados y OCR sin IA.
