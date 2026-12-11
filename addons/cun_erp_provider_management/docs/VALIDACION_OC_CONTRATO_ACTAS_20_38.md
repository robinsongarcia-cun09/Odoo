# CUN Compras 19.0.8.20.38 — Contrato y Actas dentro de la OC

## Objetivo
Retirar el flujo separado de `cun.contract.dossier` / `cun.contract.supplier` del proceso operativo.

La regla de 45 SMMLV se conserva únicamente como indicador **Contrato** de solo lectura en la Orden de compra.

## Flujo
1. La Requisición determina automáticamente si requiere contrato.
2. La OC muestra **Contrato = Sí/No** (solo lectura).
3. Si Contrato = Sí, el comprador adjunta el PDF directamente en la OC.
4. Al confirmar la OC, Odoo activa automáticamente Acta Inicial y Acta Final.
5. Ambas Actas se firman desde la OC: primero CUN y luego proveedor (Portal).
6. La OC con contrato solo puede enviarse cuando ambas Actas están firmadas por las dos partes.
7. Después del envío continúa recepción/facturación estándar de Odoo con las compuertas CUN existentes.
8. Si Contrato = No, no se generan Actas contractuales y la OC sigue el envío normal.

## No se debe ver
- Botón `Contratos y actas CUN` en la Requisición.
- Botón `Ver contrato y actas` en la OC.
- Pantallas operativas de expediente/contrato individual.
- Selección manual de Acta Inicial/Final.

## Prueba manual
### Caso A — OC con contrato
- Abrir una Requisición que supere el umbral.
- Preparar OC.
- Confirmar que `Contrato` aparece marcado y no editable.
- Intentar confirmar sin PDF: debe bloquear.
- Adjuntar PDF y confirmar.
- Deben existir Acta Inicial y Acta Final en la pestaña Actas.
- Firmar ambas por CUN; cada una debe enviarse al proveedor para firma.
- Mientras alguna Acta no esté `Firmada`, `Enviar OC CUN` permanece bloqueado/oculto.
- Cuando ambas estén firmadas, `Enviar OC CUN` se habilita.

### Caso B — OC sin contrato
- `Contrato` aparece desmarcado y no editable.
- No exige PDF.
- No genera Actas contractuales.
- Al confirmar puede continuar directamente con `Enviar OC CUN`.
