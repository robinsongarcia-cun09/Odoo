-- =====================================================================
-- CUN / Odoo 19
-- PRE-FLIGHT SOLO LECTURA
-- Fase: Catálogo institucional + Aprobaciones CUN / CPE-FO02
--
-- OBJETIVO:
--   Levantar la estructura REAL del entorno antes de desarrollar.
--
-- REGLA:
--   Este archivo NO hace INSERT / UPDATE / DELETE.
-- =====================================================================

-- ---------------------------------------------------------------------
-- 0. Versión/base y compañía
-- ---------------------------------------------------------------------
SELECT current_database() AS database_name, version() AS postgresql_version;

SELECT id, name, active
FROM res_company
ORDER BY id;

-- ---------------------------------------------------------------------
-- 1. Descubrir tablas/campos reales del módulo Aprobaciones
--    Antes de asumir nombres de campos en Odoo 19.
-- ---------------------------------------------------------------------
SELECT
    table_name,
    column_name,
    data_type,
    is_nullable
FROM information_schema.columns
WHERE table_schema = 'public'
  AND (
      table_name LIKE 'approval_%'
      OR table_name = 'approval_request'
      OR table_name = 'approval_category'
  )
ORDER BY table_name, ordinal_position;

-- Listado de tablas Approval disponibles.
SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_name LIKE 'approval%'
ORDER BY table_name;

-- ---------------------------------------------------------------------
-- 2. Categorías actuales de Aprobaciones
-- ---------------------------------------------------------------------
SELECT *
FROM approval_category
ORDER BY id;

-- Solicitudes actuales, muestra controlada.
SELECT *
FROM approval_request
ORDER BY id DESC
LIMIT 20;

-- ---------------------------------------------------------------------
-- 3. Usuarios internos disponibles para simulación
--    Jefe inmediato, Vicerrector y validadores técnicos.
-- ---------------------------------------------------------------------
SELECT
    ru.id AS user_id,
    rp.name,
    ru.login,
    rp.email,
    ru.active
FROM res_users ru
JOIN res_partner rp ON rp.id = ru.partner_id
WHERE ru.share = FALSE
ORDER BY rp.name;

-- ---------------------------------------------------------------------
-- 4. Empleados y jerarquía organizacional (si HR está instalado)
-- ---------------------------------------------------------------------
SELECT
    he.id AS employee_id,
    he.name AS employee_name,
    he.user_id,
    he.parent_id AS manager_employee_id,
    he.department_id,
    he.job_id,
    he.active
FROM hr_employee he
ORDER BY he.name;

SELECT id, name, parent_id, manager_id, active
FROM hr_department
ORDER BY name;

SELECT id, name
FROM hr_job
ORDER BY name;

-- ---------------------------------------------------------------------
-- 5. Catálogo estándar Odoo: productos/servicios
-- ---------------------------------------------------------------------
SELECT
    pt.id AS template_id,
    pp.id AS product_id,
    pt.name,
    pt.type,
    pt.purchase_ok,
    pt.sale_ok,
    pt.active,
    pt.uom_id,
    pt.uom_po_id
FROM product_template pt
JOIN product_product pp ON pp.product_tmpl_id = pt.id
WHERE pt.active = TRUE
ORDER BY pt.name
LIMIT 200;

-- Unidades de medida.
SELECT
    id,
    name,
    category_id,
    uom_type,
    factor,
    active
FROM uom_uom
WHERE active = TRUE
ORDER BY category_id, name;

-- ---------------------------------------------------------------------
-- 6. Proveedores CUN y sus categorías/subcategorías actuales
-- ---------------------------------------------------------------------
SELECT
    rp.id AS partner_id,
    rp.name,
    rp.vat,
    rp.email,
    rp.supplier_rank,
    rp.active
FROM res_partner rp
WHERE rp.supplier_rank > 0
ORDER BY rp.name
LIMIT 200;

-- Relación de etiquetas/categorías del partner.
SELECT
    rp.id AS partner_id,
    rp.name AS partner_name,
    rpc.id AS category_id,
    rpc.name AS category_name,
    rpc.parent_id
FROM res_partner rp
JOIN res_partner_res_partner_category_rel rel
    ON rel.partner_id = rp.id
JOIN res_partner_category rpc
    ON rpc.id = rel.category_id
WHERE rp.supplier_rank > 0
ORDER BY rp.name, rpc.parent_id, rpc.name;

-- ---------------------------------------------------------------------
-- 7. Analítica / Centro de costo
--    Necesario para decidir el mapeo de CeCo del CPE-FO02.
-- ---------------------------------------------------------------------
SELECT
    id,
    name,
    code,
    plan_id,
    active,
    company_id
FROM account_analytic_account
WHERE active = TRUE
ORDER BY name;

SELECT id, name, parent_id
FROM account_analytic_plan
ORDER BY id;

-- ---------------------------------------------------------------------
-- 8. Impuestos de compra
-- ---------------------------------------------------------------------
SELECT
    id,
    name,
    amount,
    amount_type,
    type_tax_use,
    company_id,
    active
FROM account_tax
WHERE active = TRUE
  AND type_tax_use IN ('purchase', 'none')
ORDER BY company_id, name;

-- ---------------------------------------------------------------------
-- 9. Diarios relevantes para etapas posteriores
-- ---------------------------------------------------------------------
SELECT id, name, code, type, company_id, active
FROM account_journal
WHERE active = TRUE
  AND type IN ('purchase', 'bank', 'cash')
ORDER BY type, name;

-- ---------------------------------------------------------------------
-- 10. Estados existentes de purchase.order
-- ---------------------------------------------------------------------
SELECT state, COUNT(*) AS cantidad
FROM purchase_order
GROUP BY state
ORDER BY state;

-- ---------------------------------------------------------------------
-- 11. Estructura real de purchase.order y purchase.order.line
--     Para planear campos CUN sin duplicar estándar.
-- ---------------------------------------------------------------------
SELECT table_name, column_name, data_type, is_nullable
FROM information_schema.columns
WHERE table_schema = 'public'
  AND table_name IN ('purchase_order', 'purchase_order_line')
ORDER BY table_name, ordinal_position;

-- ---------------------------------------------------------------------
-- 12. Estructura del modelo de producto para decidir cómo añadir
--     la subcategoría CUN sin crear catálogo paralelo.
-- ---------------------------------------------------------------------
SELECT table_name, column_name, data_type, is_nullable
FROM information_schema.columns
WHERE table_schema = 'public'
  AND table_name IN ('product_template', 'product_product', 'product_supplierinfo')
ORDER BY table_name, ordinal_position;

-- ---------------------------------------------------------------------
-- 13. Conteo rápido para dimensionar la demo.
-- ---------------------------------------------------------------------
SELECT 'approval_category' AS objeto, COUNT(*) AS cantidad FROM approval_category
UNION ALL
SELECT 'approval_request', COUNT(*) FROM approval_request
UNION ALL
SELECT 'product_template', COUNT(*) FROM product_template
UNION ALL
SELECT 'product_product', COUNT(*) FROM product_product
UNION ALL
SELECT 'res_users internos', COUNT(*) FROM res_users WHERE share = FALSE
UNION ALL
SELECT 'hr_employee', COUNT(*) FROM hr_employee
UNION ALL
SELECT 'account_analytic_account', COUNT(*) FROM account_analytic_account
UNION ALL
SELECT 'purchase_order', COUNT(*) FROM purchase_order;
