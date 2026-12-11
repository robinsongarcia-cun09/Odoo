# Análisis real de Aprobaciones Odoo 19 — CUN

## Resultados recibidos

Base: `entrepite19_pruebas` — PostgreSQL 12.16.

La configuración analizada de Aprobaciones pertenece a `company_id = 1`.

## Tablas reales confirmadas

- approval_approver
- approval_category
- approval_category_approver
- approval_product_line
- approval_request

## Hallazgo principal

La categoría `id = 9`, **Crear solicitudes de cotización**, ya tiene:

- `approval_type = purchase`
- `has_product = required`
- `has_quantity = required`
- `requirer_document = optional`
- `automated_sequence = true`

Además `approval_product_line` contiene `seller_id` y `purchase_order_line_id`.
Esto indica que la instalación estándar ya contempla relación con proveedor y Compras/RFQ.

## Consecuencia

La categoría CUN `Requerimiento de bienes y servicios CUN` debe reutilizar el tipo purchase y extender el formulario CPE-FO02. No se debe construir un generador paralelo de RFQ hasta verificar el comportamiento real de APPR00003.

## Consultas restantes

Solo quedan dos comprobaciones, incluidas en `sql/sql_preflight_minimo_aprobaciones_rfq.sql`:

1. aprobadores de categoría 9 y APPR00003;
2. líneas de APPR00003 y su vínculo con purchase.order.


## Pre-flight técnico cerrado — APPR00003

### Aprobadores

Resultado real:

```text
REQUEST
sequence = 10
required = false
user_id = 8
usuario = Empleado Horario Flexible - Prueb
status = approved
```

No se devolvieron filas `CATEGORY` para `approval_category_approver` de la
categoría 9.

Conclusión:

- la categoría `Crear solicitudes de cotización` no tiene aprobadores fijos en
  `approval_category_approver` en el entorno de prueba;
- `APPR00003` sí tuvo un aprobador a nivel de solicitud;
- para el flujo CUN no debemos depender de la configuración actual de esa
  categoría para resolver Jefe inmediato, Vicerrector y validadores técnicos.

### Enlace real Aprobación -> Compras

Resultado real de `approval_product_line` para `APPR00003`:

```text
approval_line_id = 2
approval_request_id = 5
product_id = 21
producto = Caja de almacenamiento
quantity = 1
product_uom_id = 1
purchase_order_line_id = 27
purchase_order_id = 6
rfq_oc = P00006
purchase_state = draft
purchase_partner_id = 8
purchase_partner = Wood Corner
amount_total = 1550.20
```

Esto confirma de forma directa:

```text
approval.request aprobado
→ approval.product.line
→ purchase.order.line
→ purchase.order P00006
```

La orden generada está en `draft`, es decir, una RFQ/solicitud de cotización
todavía no confirmada como Orden de compra.

### Nota sobre `seller_id`

La consulta de prueba unió `approval_product_line.seller_id` contra
`res_partner` y mostró `Public user`, mientras que la RFQ real tiene como
proveedor `Wood Corner`.

Por tanto:

- NO debemos interpretar `seller_id` como `res.partner.id`;
- el join de diagnóstico usado para `seller_id` no representa la relación
  funcional real;
- el proveedor fiable del documento generado es
  `purchase_order.partner_id = 8 (Wood Corner)`;
- al desarrollar se debe reutilizar el campo relacional real definido por el
  modelo Odoo, no un join SQL asumido.

### Decisión arquitectónica final

No crear generador paralelo de RFQ.

La categoría CUN nueva debe conservar la capacidad Purchase estándar y añadir
solo:

- formulario CPE-FO02;
- datos presupuestales CUN;
- validación técnica condicional;
- retorno a corrección;
- Jefe inmediato;
- Vicerrector;
- trazabilidad CUN;
- filtrado/selección de proveedores elegibles.

Una vez aprobado el requerimiento, se reutilizará la integración estándar que
ya crea `purchase.order`/`purchase.order.line`.
