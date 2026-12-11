# Resultado demo Capital Social + presupuesto

Fecha de validación reportada: 25/08/2026.

Base:

```text
entrepite19_pruebas
```

Preparación realizada exclusivamente mediante Odoo ORM.

Script local:

```text
D:\ODOOENTREPITE19\scripts\setup_capital_social_budget_demo.py
```

Comando ejecutado:

```powershell
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
"exec(open(r'scripts/setup_capital_social_budget_demo.py', encoding='utf-8').read())" |
    .\python\python.exe .\server\odoo-bin shell `
    -c .\server\odoo.conf `
    -d entrepite19_pruebas `
    --no-http
```

## Resultado

```text
Addon instalado: 19.0.8.3.0
Compañía: ID 1

Presidencia: departamento ID 30
Vicerrectoría Capital Social: departamento ID 39
Área CM: departamento ID 40

Cargos: IDs 36, 37, 38
Usuarios: IDs 26–29
Empleados: IDs 34–37

Vicerrectoría presupuestal CS: ID 1
Área presupuestal CM: ID 1
Grupo 5195: ID 1
Proyectos 112/113/114: IDs 1, 2, 3
Códigos presupuestales: IDs 1, 2, 3
```

Códigos calculados:

```text
CSCM-112-5195-2026-281016
CSCM-113-5195-2026-281017
CSCM-114-5195-2026-281018
```

Secuencias:

```text
cun.erp.budget.project
ID 50
siguiente = 115

cun.erp.budget.registration
ID 51
siguiente = 281019
```

## Validaciones

```text
[x] organigrama correcto
[x] gerentes correctos
[x] Área CM pertenece a Vicerrectoría CS
[x] constraint organizacional aceptado
[x] usuarios/cargos/jefes correctos
[x] 4 autenticaciones con Cun12345 = OK
[x] códigos calculados exactos
[x] segunda ejecución = cero registros creados
[x] reutilización de IDs
[x] cero duplicados en claves verificadas
[x] no approval.request
[x] no purchase.order
[x] no factura
```

## Incidencias no bloqueantes

### PostgreSQL

El entorno utiliza PostgreSQL 12 y Odoo 19 advierte que su mínimo soportado es
PostgreSQL 13. La demo no falló por este motivo, pero debe tratarse como deuda
de infraestructura antes de producción.

### Constraints Odoo 19

Odoo 19 ya no soporta la declaración histórica `_sql_constraints` y solicita
`models.Constraint`.

Los constraints introducidos por el catálogo presupuestal fueron migrados en
la versión 19.0.8.3.1.
