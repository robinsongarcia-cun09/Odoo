# Resultado datos demo CPE-FO02

Validación reportada el 25/08/2026 mediante ORM estándar de Odoo 19.

## Base

```text
entrepite19_pruebas
```

## Recursos creados/reutilizados

```text
Compañía CUN: ID 1

Plan analítico:
Centros de costo CUN Demo
ID 4

Cuentas analíticas:
Bogotá        ID 28
Medellín      ID 29
Barranquilla  ID 30
Montería      ID 31
Neiva         ID 32
Santa Marta   ID 33
Sincelejo     ID 34
Ibagué        ID 35

Proveedor:
Proveedor Eventos CPE-FO02 Demo
ID 146
supplier_rank = 1

Productos:
29 registros
IDs 58–86

product.supplierinfo:
29 relaciones
IDs 28–56

Categoría CUN:
approval.category ID 10

Aprobador administrativo requerido:
vicepresidente.admin.demo@cun.local
res.users ID 19
approval.category.approver ID 14
required = True
```

## Catálogo JSON local

```text
D:\ODOOENTREPITE19\scripts\catalogo_presupuestal_demo_cun.json
```

Contiene:

```text
2 vicerrectorías demo
2 áreas demo
2 proyectos
1 grupo
2 códigos presupuestales de referencia
```

Códigos:

```text
PACI-101-5195-2026-000053
CSCM-112-5195-2026-281016
```

No se atribuye significado institucional oficial a:

```text
CS
CM
PA
CI
```

## Idempotencia

Segunda ejecución:

```text
0 registros creados
8 cuentas analíticas reutilizadas
29 productos reutilizados
29 supplierinfo reutilizados
proveedor reutilizado
plan reutilizado
aprobador reutilizado
JSON regenerado sin duplicados
validación final OK
```

No se crearon documentos transaccionales:

```text
NO approval.request
NO purchase.order
NO factura
```

Estado:

```text
Preparación técnica local = VALIDADA
Evidencia visual en Odoo = pendiente
```
