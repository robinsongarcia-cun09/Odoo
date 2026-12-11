# Jerarquía organizacional CUN — Odoo estándar + SQL demo

## Regla vigente

Hasta nuevo aviso, los datos de empleados de la simulación se crean por SQL.

No se agregan campos custom al módulo Empleados.

Se usan exclusivamente:

```text
res.company
hr.department
hr.employee
hr.version
resource.resource
res.users
res.partner
```

## Corrección del primer SQL

El primer script intentó crear filas en `hr_job`.

En la base está instalado Reclutamiento. En Odoo 19, `hr_recruitment` hace que
`hr.job` herede `mail.alias.mixin`; por eso la tabla exige `alias_id`.

Para la jerarquía de aprobación NO necesitamos crear `hr.job`.

El script V2 utiliza el campo estándar:

`hr.version.job_title`

para mostrar el cargo del empleado y evita completamente el problema de
`mail.alias`.

## Estructura demo

```text
Presidencia
├── Vicepresidencia Académica
└── Vicepresidencia Administrativa y Financiera
    ├── Dirección de Compras
    ├── Dirección de Tecnología
    ├── Dirección de Infraestructura
    └── Dirección de Mercadeo
```

Empleados:

```text
Presidente
├── Vicepresidente Académico
└── Vicepresidente Administrativo y Financiero
    ├── Director de Compras
    │   └── Solicitante / Profesional de Compras
    ├── Director de Tecnología
    ├── Director de Infraestructura
    └── Director de Mercadeo
```

## Credenciales demo

Contraseña común:

`Cun12345`

El script crea usuarios internos estándar y los vincula con los empleados.

Después de ejecutar el SQL se debe reiniciar Odoo para que el mecanismo
estándar de `res.users` convierta las contraseñas insertadas por SQL a hash.

## Producción

La estructura no depende de IDs quemados del módulo.

En producción se administrará desde Odoo estándar:

```text
Empleados
→ Departamentos
→ Gerente

Empleados
→ Empleado
→ Jefe
```

Los datos demo son únicamente registros de la base local.


## Simulación local RR. HH. — VALIDADA

Fecha de validación: 25/08/2026.

La estructura local fue creada mediante ORM estándar de Odoo 19, sin SQL
directo y sin modificar `cun_erp_provider_management`.

Script local ejecutado:

```text
D:\ODOOENTREPITE19\scripts\setup_hr_demo_cun.py
```

Base real utilizada:

```text
entrepite19_pruebas
```

Nota: `entrepit19_pruebas` no existe; el nombre correcto de la base local es
`entrepite19_pruebas`.

Resultado confirmado:

```text
7 departamentos
8 cargos
8 usuarios internos
8 empleados
8 autenticaciones OK
validación final OK
idempotencia OK
```

Jerarquía validada:

```text
Presidente Demo CUN
├── Vicepresidente Académico Demo CUN
└── Vicepresidente Administrativo y Financiero Demo CUN
    ├── Director de Compras Demo CUN
    │   └── Solicitante de Compras Demo CUN
    ├── Director de Tecnología Demo CUN
    ├── Director de Infraestructura Demo CUN
    └── Director de Mercadeo Demo CUN
```

Todos los departamentos tienen:

```text
departamento padre
gerente
```

y todos los empleados tienen:

```text
cargo
departamento
jefe
usuario asociado
```

La evidencia visual confirma para `Vicepresidente Académico Demo CUN`:

```text
Empresa:
CORPORACION UNIFICADA NACIONAL DE EDUCACION SUPERIOR CUN

Departamento:
Presidencia / Vicepresidencia Académica

Puesto de trabajo:
Vicepresidente Académico

Gerente/Jefe:
Presidente Demo CUN
```

El organigrama mostrado por Odoo refleja:

```text
Presidente Demo CUN
└── Vicepresidente Académico Demo CUN
```

Incidencias/resoluciones del setup:

```text
- Odoo 19 usa `group_ids` en `res.users` en este entorno.
- El script fue adaptado a ese campo.
- El ORM gestionó automáticamente recursos, versiones, aliases y filestore.
- PostgreSQL 12.16 sigue generando advertencia de versión para Odoo 19,
  pero no impidió completar la simulación.
```

Conclusión:

```text
FASE PREPARACIÓN LOCAL RR. HH. = CERRADA
```

Esta jerarquía queda disponible para la siguiente fase de Aprobaciones CUN.
