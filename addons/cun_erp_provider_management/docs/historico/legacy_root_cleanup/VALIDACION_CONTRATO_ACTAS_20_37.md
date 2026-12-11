# CUN Compras — Restauración Contrato → Actas CUN (19.0.8.20.37)

## Objetivo
Restaurar la lógica de Actas CUN ya existente (`cun.purchase.order.act`) y conservar el contrato automático por proveedor para requisiciones que superan 45 SMMLV.

## Regla funcional
1. La requisición supera estrictamente 45 SMMLV.
2. Odoo prepara la OC y crea/vincula el Contrato CUN del proveedor.
3. Mientras el contrato esté en Borrador, las Actas contractuales permanecen bloqueadas.
4. El comprador define vigencia y pulsa **Activar contrato y habilitar actas**.
5. Odoo selecciona/prepara las Actas CUN existentes en la OC; no se sube ningún PDF manual.
6. La OC continúa con su flujo CUN ya existente: confirmar/revisar, Enviar OC CUN, firma CUN del Acta, envío al Portal, firma proveedor, recepción/facturación.
7. Los PDFs y firmas continúan usando el modelo `cun.purchase.order.act` y AWS S3.
8. El PDF del Acta usa como referencia el Contrato CUN cuando exista.

## Qué se retiró del flujo
- Requisito de subir `Acta de inicio` como `ir.attachment` al contrato.
- Requisito de subir `Acta de fin` como `ir.attachment` al contrato.
- Bypass `cun_contract_flow_v2` que marcaba las Actas como completas sin firmas reales.

Los campos de adjuntos se conservan solo por compatibilidad de base con 20.34–20.36 y no se muestran ni gobiernan el proceso.

## Validación manual
### Caso A — Requisición > 45 SMMLV
- Generar/adjudicar la requisición hasta crear OC.
- Esperado: OC vinculada a Contrato CUN en Borrador.
- Intentar confirmar antes de activar contrato.
- Esperado: bloqueo solicitando activar Contrato CUN.
- Abrir contrato, completar fechas válidas y activarlo.
- Esperado: estado **Activo**; en la OC aparecen Acta Inicial y Acta Final preparadas mediante `cun.purchase.order.act`.
- Confirmar/revisar y usar **Enviar OC CUN**.
- Esperado: se habilitan las acciones de firma existentes.
- Firmar Acta Inicial/Final por CUN y completar firma de proveedor en Portal.
- Esperado: estados y PDFs siguen siendo los mismos del flujo anterior.

### Caso B — Requisición <= 45 SMMLV
- Esperado: no se crea/obliga expediente contractual por esta regla.
- El flujo vigente no contractual no debe cambiar.

### Caso C — Regresión 20.36
- Abrir un contrato/OC creado en 20.36 con `cun_contract_flow_v2=True` y sin Actas seleccionadas.
- Activar/reabrir contrato según estado de prueba.
- Esperado: el sistema deja de dar por completas las Actas artificialmente y usa los registros reales `cun.purchase.order.act`.

## Criterio de aprobación
Se aprueba cuando ningún usuario necesita subir un archivo de Acta al contrato y todo el ciclo de Actas vuelve a realizarse mediante los botones de firma, Portal, PDF y S3 ya existentes.
