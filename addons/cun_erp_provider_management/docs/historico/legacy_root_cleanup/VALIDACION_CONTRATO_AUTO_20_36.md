# CUN/Odoo 19 — Validación v19.0.8.20.36

## Alcance del cambio

**Problema:** después de preparar o reemitir la OC de una requisición que requiere contrato, puede faltar el expediente/contrato individual. `CPE00079`, órdenes `P00057` (cancelada) y `P00059`, es el caso de referencia.

**Corrección:** la creación de cualquier `purchase.order` asociada a una requisición CUN aprobada y que supere 45 SMMLV crea/reutiliza el expediente y el contrato individual **en borrador** una vez que existen líneas con importe positivo. Se mantiene el enlace mediante `cun_supplier_contract_id`. El proceso es idempotente. La migración v20.36 intenta reparar OC anteriores ya vinculadas por `cun_requisition_id`.

**No se alteran:** adjudicación, documentos aprobados, impuestos, importes de líneas, estados de OC, configuración SMMLV, actas firmadas ni recepción/facturación.

## Prueba 1 — OC existente / CPE00079

1. Respalde la base PostgreSQL y el módulo anterior.
2. Instale/actualice v20.36 y reinicie Odoo.
3. Abra `CPE00079` y entre a **Contratos y actas CUN** (sin cancelar `P00059`).
4. Compruebe que existe **un expediente** de la requisición, y un contrato **borrador** para Apple Colombia S.A.S si hay una OC vigente con importe positivo.
5. Abra `P00059` en **Otra información**. Compruebe **Contrato CUN** vinculado y **Ver contrato y actas** disponible.
6. La OC no debe poder confirmarse hasta activar el contrato con fechas legales y acta de inicio firmada. El sistema debe explicar el motivo, sin crear actas ficticias.

Resultado esperado: no se crean OC ni contratos duplicados al abrir varias veces el expediente. Si la orden existente fue cancelada y reemitida, el importe del borrador refleja la(s) OC activa(s).

## Prueba 2 — Nueva OC (requisición con presupuesto mayor que 45 SMMLV)

1. Prepare una OC desde la requisición aprobada.
2. Compruebe que aparece el expediente y el contrato borrador del proveedor, con importe de OC.
3. Compruebe que no se confirma antes del acta de inicio ni se altera la adjudicación.

## Prueba 3 — Sin contrato

En una requisición cuyo **presupuesto aprobado total** no supera 45 SMMLV, la OC debe seguir el flujo directo sin obligar a adjuntar contratos ni actas contractuales.

## Prueba 4 — Diagnóstico si los botones marcan 0/0

Ejecute **solo consultas SELECT**, sin cambios directos en PostgreSQL:

```sql
SELECT id, name, request_status, cun_minimum_wage_year,
       cun_minimum_wage_value, cun_contract_threshold,
       cun_contract_dossier_id
FROM approval_request WHERE id = 86;

SELECT COALESCE(SUM(cun_approved_budget_vat), 0) AS presupuesto_aprobado
FROM approval_product_line WHERE approval_request_id = 86;

SELECT id, name, state, amount_total, cun_requisition_id,
       cun_supplier_contract_id, cun_contract_flow_v2
FROM purchase_order
WHERE cun_requisition_id = 86 OR id IN (57, 59)
ORDER BY id;

SELECT id, name, requisition_id, state
FROM cun_contract_dossier WHERE requisition_id = 86;

SELECT id, name, dossier_id, partner_id, contract_amount, state
FROM cun_contract_supplier
WHERE dossier_id IN (
  SELECT id FROM cun_contract_dossier WHERE requisition_id = 86
);
```

**Lectura:** Si `P00059` no tiene `cun_requisition_id = 86`, su ruta visual no demuestra por sí sola una relación ORM válida. No la vinculamos automáticamente por el texto de `origin`, por seguridad. Debe diagnosticarse antes de modificar la relación.

**SMMLV:** se mantiene la regla `presupuesto aprobado > (valor SMMLV del año * 45)`. Si el SMMLV está en cero o el presupuesto aprobado es inferior al umbral, no se debe crear contrato; revise la configuración anual y los valores reales de la requisición.

## Alcance de las comprobaciones locales

Se revisaron XML, sintaxis Python y estructura del ZIP. No es posible ejecutar Odoo 19 ni consultar la base del usuario desde este entorno. Las pruebas 1–4 deben verificarse en la instalación local.
