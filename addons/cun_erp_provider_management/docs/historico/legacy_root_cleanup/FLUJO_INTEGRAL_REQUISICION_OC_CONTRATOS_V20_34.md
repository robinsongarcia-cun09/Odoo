# Manual funcional y técnico — Requisiciones y compras CUN (Odoo 19)

**Corte:** 22 de octubre de 2026 · **Módulo:** `cun_erp_provider_management` · **Versión candidata:** `19.0.8.20.34` · **Ámbito:** pruebas locales `localhost:1869`.

## Resumen y límites
Este manual describe el flujo implementado y las decisiones confirmadas. El control de contrato se basa en **presupuesto total aprobado de la requisición (con impuestos)** y **45 × SMMLV del año**; el disparador es **estrictamente mayor**, no mayor o igual. En el catálogo local de prueba, para 2026 figura $1.750.905 y un umbral de $78.790.725. El dato es configurable en Compras → Configuración → SMMLV anual CUN. Las OC **no** determinan por separado si aplica contrato; se evalúa la requisición completa.

**Importante:** crear automáticamente un **registro borrador de contrato** no equivale a celebrar o firmar un contrato legal. Las fechas y el acta de inicio las valida un responsable. La confirmación de OC queda bloqueada mientras el contrato no esté activo.

## Roles principales
- Solicitante: crea requisición y productos; adjunta necesidades y especificaciones.
- Aprobadores de requisición / técnico: validan necesidad, presupuesto y criterio técnico cuando aplica.
- Cotizador CUN: selecciona candidatos, invita, gestiona recepción de propuestas y adjudica preliminarmente.
- Validador de adjudicación: verifica precios, impuestos, justificación y autoriza o devuelve.
- Compras / responsable contractual: revisa el expediente, firma y carga acta de inicio, define vigencia, activa contratos, confirma y envía OC.
- Almacén central: registra cantidades reales y firma la recepción nativa antes de validarla.
- Contabilidad: crea/contabiliza facturas de proveedor, notas crédito y pagos nativos.

## Flujo general
1. Crear requisición, líneas de productos, presupuesto e información organizacional; seleccionar aprobadores.
2. Revisar/aprobar requisición (con validación técnica si aplica). Se asigna cotizador.
3. Candidatos: proveedores operativos Odoo y potenciales proveedores CUN; invitación por correo y WhatsApp según disponibilidad del canal.
4. Portal CUN: propuesta estructurada, cotizaciones PDF/legados con extracción de texto, OCR y reglas Python; archivos cifrados o protegidos se rechazan y explican. No hay IA externa para PDF.
5. Cerrar recepción, comparar ofertas (matriz con scroll horizontal/vertical exclusivo), analizar precios, IVA, condiciones comerciales e histórico.
6. Modalidad de adjudicación: **proveedor único** para toda requisición, o **un ganador por cada producto** (varios productos pueden adjudicarse a un mismo proveedor). La matriz es ayuda de decisión, no adjudica sola.
7. Justificar y enviar al validador; éste puede aprobar o devolver para correcciones. La evidencia de comparación queda visible para trazabilidad.
8. Proveedor ganador nuevo: crear OC en borrador, bloquear su confirmación hasta que se apruebe el proveedor; no bloquear OC de otros proveedores ya aprobados.
9. Odoo prepara automáticamente una OC por proveedor; comprador puede reintentar con «Preparar nueva OC» si falla o es necesaria recuperación en los estados habilitados. Las líneas/precios/impuestos se trasladan sin recalcular desde la oferta ganadora.
10. Ramificación contractual: si el presupuesto total aprobado supera 45 SMMLV, se crea/reutiliza un expediente general y **contrato individual en borrador por proveedor ganador**, vinculado a su OC. La OC sigue en borrador hasta adjuntar acta inicio firmada, fechas legales y activar contrato. Sin superar umbral no se crea expediente ni actas contractuales.
11. Confirmar OC (respetando bloqueo de proveedor nuevo y contrato), revisar envío y enviar al proveedor con PDF nativo de OC.
12. Recibir productos mediante stock.picking nativo de Odoo, con firma obligatoria del responsable de almacén central; se imprime nota de recepción CUN con firma y detalle de cantidades aceptadas.
13. Crear factura de proveedor después de recepción, contabilizar, gestionar devoluciones y notas crédito cuando proceda, registrar pagos. La requisición muestra resumen de OC, facturas y pagos y enlaces al desglose. Una nota crédito de compensación NO debe confundirse con pago de efectivo.
14. En contratos: cerrar contrato tras obligaciones cumplidas, recepciones centrales firmadas, facturación y acta de fin adjunta; expediente finaliza cuando todos sus contratos terminaron.

## Reglas por caso
- **Sin contrato:** contrato y actas no son obligatorios; una ronda de OC basada en adjudicación aprobada, sin ejecuciones mensuales adicionales.
- **Con contrato:** expediente único para la requisición, contrato individual por proveedor, varias OC durante vigencia solo cuando existe contrato activo con saldo disponible.
- **Límite:** el salario y el umbral deben estar configurados y aprobados; sin SMMLV válido, impedir avance que requiera evaluación contractual. Se usa valor aprobado total de requisición, no cada OC por separado.
- **Una o varias ofertas ganadoras:** no permitir múltiples ganadores para *un mismo producto* (decisión vigente). Se permiten proveedores diferentes para líneas diferentes.
- **Firma:** se registra con responsable de almacén central; la impresión nativa refleja la imagen si está guardada. No se inventa firma faltante.
- **Facturación:** factura, nota crédito/reversión y estado de pago en la contabilidad nativa, vinculados a OC y requisición.

## Qué conserva Odoo y qué personaliza CUN
**Nativo Odoo:** RFQ/OC, stock.picking, facturas `account.move`, notas crédito, conciliación/pagos, productos, impuestos, usuarios. **CUN:** requisición, portal del proveedor, comparador, adjudicación y validación, correo y WhatsApp, contratos CUN/actas, firma de recibido, reportes CUN, estados e indicadores consolidados.

## Capacidades pausadas a esta fecha
Distribución y recepciones **por sede**, ejecución de fondos/centros de costo **por sede** y custodia individual de activos/seriales están retiradas del módulo operativo hasta revisar el flujo de requisición. La recepción CENTRAL nativa y la firma obligatoria permanecen. No asumir que exista firma de sede o afectación presupuestal por sede.

## Ejemplo de prueba actual — CPE00079, P00057
La imagen muestra `P00057`, 70 unidades del producto `DESK0005` a $950.000 antes de impuestos; total de esa OC $79.135.000. Para evaluar el contrato, consultar **el presupuesto aprobado TOTAL de `CPE00079`**, que puede ser diferente al total de esta OC. Si su presupuesto aprobado supera $78.790.725 y el SMMLV registrado es $1.750.905, al preparar la OC debe existir un expediente vinculado y un contrato borrador de Apple Colombia S.A.S. No debe permitir confirmar la OC sin acta de inicio firmada, fechas legales y activación del contrato. Si el presupuesto no supera ese umbral, no corresponde contrato, independientemente de cuánto figure en una OC aislada.

## Guía de pruebas manuales de la versión 20.34
| Caso | Pasos | Esperado |
|---|---|---|
| T01 Menor que umbral | Requisición aprobada por debajo o igual a 45 SMMLV; adjudicar; preparar OC | Sin expediente contractual; OC directa |
| T02 Mayor que umbral | Requisición aprobada por encima de 45 SMMLV, adjudicar y preparar | Expediente creado automáticamente; un contrato por proveedor; OC vinculadas |
| T03 Bloqueo legal | Abrir OC contractual borrador y pulsar confirmar sin acta inicial | Error controlado; OC sigue en borrador |
| T04 Activación | En contrato, ingresar vigencia real, adjuntar acta de inicio firmada, activar, confirmar OC | Se habilita confirmación si el proveedor está aprobado |
| T05 Dos proveedores | Adjudicar productos A/B a diferentes proveedores; preparar | Un expediente, dos contratos borrador, dos OC vinculadas |
| T06 Mismo proveedor | Adjudicar varios productos a un proveedor | Un solo contrato y una OC para ese proveedor |
| T07 Idempotencia | Reabrir «Contratos y actas» varias veces | No crea duplicados ni altera actas vigentes |
| T08 Nuevo proveedor | Ganador pendiente aprobación CUN | OC y contrato en borrador; no confirma hasta aprobación |
| T09 Vigencia | Intentar activar contrato sin fechas o con fecha final anterior | Validación comprensible, sin fechas fabricadas |
| T10 Fin contractual | Recepción central firmada, factura, obligaciones cumplidas, adjuntar acta fin, cerrar | Contrato finalizado y expediente cerrable |
| T11 Firma recepción | Recepción con firma y sin firma, imprimir PDF | Firma aparece cuando fue capturada; no se inventa |
| T12 Factura/NC | Revertir factura desde Odoo | Factura y nota crédito visibles en requisición, sin contarse como pago efectivo |
| T13 Reintento OC | Forzar error transitorio en ambiente de pruebas, reintentar | No duplica OC ni contratos |
| T14 Habilitación roles | Probar cotizador y gerente de compras | Cotizador puede consultar, gerente administra contrato/actas |

## Recomendaciones de puesta en marcha
- Hacer respaldo de base antes de actualizar el addon.
- Actualizar módulo en ambiente **local de prueba**, reiniciar servidor y limpiar caché del navegador.
- Confirmar el año y el valor SMMLV CUN en configuración; verificar la condición estricta `>`.
- Ejecutar T01-T14 sin importar datos artificiales a bases de producción.
- No declarar esta versión validada en producción sin pruebas funcionales reales; las verificaciones estáticas no reemplazan instalación Odoo 19.
