# Arquitectura y decisiones del proyecto

## Regla principal

`cun_erp_provider_management` es un único proyecto y se mantendrá como un único addon Odoo.

No se dividirán Portal, migración, solicitudes de cambio, compras o documentación en addons dependientes separados.

## Principios

1. Extender Odoo estándar, no modificar core.
2. Reutilizar `res.partner`, `res.partner.bank`, `purchase.order`, `account.move`, `account.payment`, Portal y Aprobaciones.
3. Crear modelos CUN únicamente cuando el estándar no cubra el concepto.
4. Mantener trazabilidad en chatter.
5. Los archivos PDF permanecen en S3; Odoo conserva referencias y metadata.
6. No aplicar una fase nueva hasta cerrar decisiones funcionales y validar manualmente la anterior.
7. Los errores de integración no deben derribar el registry completo.
8. No crear documentos contables o de compras por `INSERT SQL`; usar UI/ORM.

## Componentes actuales dentro del addon

- Solicitudes de proveedor.
- Catálogos CUN.
- Integración S3.
- Aprobación y creación/reutilización de `res.partner`.
- Acceso Portal.
- Registro público.
- `/my/account`.
- `/my/proveedor`.
- Solicitudes de modificación `CUN-CAMB`.
- Migración Excel/XML.
- Documentación funcional/técnica y evidencias.

## Arquitectura funcional

```text
Registro público
    ↓
Solicitud CUN
    ↓
Revisión
    ↓
Aprobación
    ↓
res.partner + res.partner.bank
    ↓
Usuario Portal
    ↓
/my + /my/proveedor
    ↓
Solicitudes de modificación
```

Migración histórica:

```text
XLSX / XML
    ↓
Validar / Simular
    ↓
Importar ACTIVO
    ↓
Proveedor CUN aprobado
    ↓
S3 + Portal + trazabilidad
```

Compras objetivo:

```text
Aprobaciones
Categoría "Crear solicitudes de cotización"
    ↓
CPE-FO02 adaptado
    ↓
Aprobación interna
    ↓
Compras selecciona proveedor(es) elegible(s)
    ↓
RFQ estándar
    ↓
Orden de compra
    ↓
Recepción
    ↓
Factura proveedor
    ↓
Pago / conciliación
```


## Alcance de Codex

Codex se usa únicamente como apoyo técnico para preparar datos locales de
simulación cuando hacerlo manualmente consumiría tiempo innecesario.

No se delega a Codex:

- la arquitectura del addon;
- las decisiones funcionales;
- la documentación;
- el README;
- el roadmap;
- la validación de fases;
- la responsabilidad de mantener `cun_erp_provider_management`.

ChatGPT continúa llevando la trazabilidad del proyecto y actualizando todos los
artefactos del addon.


## Aprobaciones CUN / CPE-FO02 — gate cerrado

Decisiones confirmadas:

```text
1. Jefe inmediato: hr.employee.parent_id
2. Vicepresidente: gerente de la Vicepresidencia derivada de la rama HR
3. Validadores técnicos: gerente de cada departamento técnico seleccionado
4. Presidente: no participa en CPE-FO02
5. CeCo: account.analytic.account
6. RFQ: reutilizar integración estándar approval -> purchase
```

No se crean equivalencias de cargos, nombres o IDs en código.

La ruta se toma de los registros estándar de Empleados y Departamentos.


## Ajuste Approval Settings

La categoría CUN conserva las capacidades estándar:

```text
Gerente del empleado = Aprobador requerido
Aprobadores = lista configurable por administrador
```

La lista estándar no sustituye la jerarquía dinámica. Se combina con ella:

```text
técnicos
→ gerente
→ aprobadores adicionales configurados
→ Vicerrector
```

La Vicerrectoría continúa siendo parte explícita del CPE-FO02.


## Decisión final — aprobadores configurables por administrador

Se abandona la resolución automática de aprobadores desde RR. HH. para el
CPE-FO02.

La jerarquía de Empleados se conserva como dato organizacional y puede
mostrarse en la solicitud, pero no determina quién aprueba.

Fuente de aprobación:

```text
approval.category.approver_ids
```

Administración:

```text
Aprobaciones
→ Configuración
→ categoría CUN
→ Aprobadores
```

Beneficios:

```text
- sin usuarios hardcodeados;
- sin lógica de búsqueda de Vicerrectoría;
- cambios productivos sin despliegue;
- aprovecha Odoo estándar;
- menor riesgo sobre approvals_purchase.
```


## CPE-FO02 integrado en pestañas estándar

La UI se mantiene estándar:

```text
Productos | Descripción | Aprobadores
```

No se crea un notebook ni un bloque CPE separado.

Aprobadores:

```text
Administrador
→ puede configurar usuarios normales de Approval Settings.

Automático:
Solicitante.parent_id.user_id
→ requerido.

Validación técnica:
departamento.manager_id.user_id
→ requerido por cada área seleccionada.
```

No hay flujo paralelo de estados CUN.

Para corrección se añade una acción explícita distinta de `Rechazar`.


## Simulación presupuestal hasta recibir catálogo oficial

Decisión:

```text
Centro de costo
→ Analítica estándar.

Código presupuestal
→ futuro catálogo CUN estructurado.

Fondo / Función / Rubro / Secuencia
→ permanecen independientes.

Presupuesto aprobado
→ control/autorización.
```

La simulación usa únicamente nombres DEMO y los dos códigos que aparecen en
la evidencia suministrada.


## Catálogo presupuestal productivo configurable

Se evita texto libre para Código presupuestal.

Componentes:

```text
Vicerrectoría presupuestal
Área presupuestal
Proyecto presupuestal
Grupo presupuestal
Año
Número de registro
```

`Vicerrectoría` y `Área` pueden relacionarse opcionalmente con
`hr.department`, sin modificar Empleados.

`Proyecto presupuestal` NO se considera automáticamente `project.project`
hasta que CUN confirme equivalencia.

`Grupo` se conserva como catálogo de 4 dígitos. La relación definitiva con el
plan de cuentas se resolverá cuando esté disponible el catálogo contable.

`Número de registro` no se autogenera todavía porque no conocemos la regla
oficial de reinicio/consecutivo.


## Organigrama → Código presupuestal

Fuente organizacional:

```text
hr.department
```

Configuración presupuestal:

```text
hr.department Vicerrectoría
→ cun.erp.budget.vicerrectory

hr.department Área/Departamento subordinado
→ cun.erp.budget.area
```

Regla:

```text
Área.hr_department_id
debe ser descendiente de
Vicerrectoría.hr_department_id
```

Proyecto se mantiene como catálogo presupuestal independiente porque la
evidencia no confirma que un Proyecto pertenezca exclusivamente a un Área.

El código une todas las dimensiones.


## Aprobador Vicerrector derivado del organigrama

La fuente única de verdad es RR. HH.:

```text
hr.employee.parent_id
hr.employee.department_id
hr.department.parent_id
hr.department.manager_id
```

No se configura un Vicerrector fijo en código.

El Vicerrector requerido se resuelve como el Gerente de la Vicerrectoría del
solicitante.

Los aprobadores de categoría son solo adicionales configurables.


## Requerimiento sin producto/proveedor maestro

Regla funcional:

```text
CPE
→ puede existir sin product.product
→ puede existir sin proveedor

Compras
→ antes de RFQ debe resolver producto
→ selecciona proveedor(es)
→ genera cotización(es)
```

El dato mínimo de un ítem no catalogado es:

```text
Descripción
Unidad
Cantidad
Presupuesto / información CPE
```

El Código presupuestal se selecciona exclusivamente desde el catálogo existente.


## Compras como segunda puerta de entrada

No se trasladan datos entre aplicaciones para navegar.

```text
Aprobaciones
→ approval.request

Compras / Requisiciones de compras
→ el MISMO approval.request

Proveedores CUN / Solicitudes
→ cun.erp.provider.application

Compras / Proveedores CUN / Solicitudes de proveedor
→ el MISMO cun.erp.provider.application
```

Esto evita duplicación y mantiene una sola fuente de verdad.

Sede, CUNAD y CeCo se separan:

```text
Sede  → Char
CUNAD → Char
CeCo  → account.analytic.account
```

El antiguo `cun_site_location` se conserva oculto solo por compatibilidad histórica.


## Decisión AWS S3 — administración segura de credenciales

Decisión vigente desde `19.0.8.11.0`:

```text
- archivos físicos: AWS S3
- integración: boto3 directo
- credenciales AWS: cifradas en PostgreSQL cuando se usa modo administrado
- clave maestra: CUN_CREDENTIALS_MASTER_KEY fuera de PostgreSQL
- administración: rol Administrador AWS S3 CUN
- prueba: PUT + GET + DELETE técnico
- alternativa: IAM Role / cadena estándar boto3
```

La master key no es una credencial AWS y no se almacena en el ERP.


## Propuesta de proveedor en Requisición — PDF como fuente comercial

Desde `19.0.8.12.0` la propuesta no se normaliza en campos económicos del
Portal.

Razón funcional:

```text
cada proveedor maneja una estructura de propuesta diferente
→ exigir precio/impuesto/moneda/vigencia duplicaría o distorsionaría el PDF
```

Contrato vigente:

```text
Requisición muestra ítems solicitados
Proveedor adjunta PDF
Proveedor puede agregar observaciones
Odoo versiona el PDF en AWS S3
Cotizador revisa el PDF desde la misma Requisición
```

Los campos económicos creados en fases anteriores se conservan físicamente
solo por compatibilidad con datos de prueba/históricos, pero ya no forman
parte del flujo funcional nuevo.


## Fechas de Requisición CUN

La Requisición diferencia dos momentos:

```text
cun_request_date
→ creación del borrador
→ automática
→ no editable

cun_filing_date
→ primera radicación/Submit exitoso
→ automática
→ no editable
→ no cambia por una devolución y reenvío
```

El campo estándar `approval.request.date` se conserva para compatibilidad con
Approvals porque la categoría usa `has_date = required`, pero no se expone al
solicitante. Antes del Submit se sincroniza internamente con
`cun_request_date`.


## Cancelación de Requisición durante cotización

Una Requisición aprobada puede detenerse durante Gestión de cotización sin
crear documentos de compra.

```text
Cotizador asignado
→ puede cancelar con motivo obligatorio.

Gerente/Administrador de Compras
→ puede cancelar.
→ puede eliminar definitivamente una Requisición ya cancelada.
```

La eliminación definitiva queda bloqueada si existe una RFQ/Orden de compra.
La cancelación invalida tokens pero conserva PDFs recibidos hasta que un
Gerente/Admin decida eliminar definitivamente la Requisición.


## Adjudicación CUN con segregación de funciones

Se separan dos responsabilidades:

```text
Cotizador CUN
→ propone proveedor ganador
→ extrae precio/impuestos desde PDF
→ justifica selección

Validador de adjudicación CUN
→ revisa
→ aprueba o devuelve
```

No existe adjudicación definitiva hasta la aprobación del Validador.

Los impuestos adjudicados utilizan `account.tax` estándar de Odoo para que la
siguiente fase pueda trasladarlos directamente a `purchase.order.line`.

Si el ganador no existe como proveedor CUN aprobado, la Requisición queda en
`waiting_provider_registration`. La aprobación posterior de una solicitud de
proveedor con el mismo NIT/documento + correo vincula automáticamente el
`res.partner` ganador y mueve la Requisición a `ready_for_rfq`.


## Estado de adjudicación integrado al flujo de compras

`cun_adjudication_state` continúa siendo un estado técnico interno. La
experiencia del usuario utiliza un único `Estado de compras`.

`proposal_evaluation` se representa como:

```text
cun_adjudication_state != pending_validation
→ Preparación de adjudicación

cun_adjudication_state == pending_validation
→ Validación de adjudicación
```

La entrada a `proposal_evaluation` ya no ocurre implícitamente. El Cotizador
debe ejecutar `Cerrar recepción y preparar adjudicación`.

La carga de propuestas solo está abierta cuando:

```text
cun_procurement_state in (quotation_sent, waiting_proposals)
AND fecha límite vigente
AND invitación no cancelada.
```


## Proveedor CUN y res.partner son una única entidad funcional

Desde `19.0.8.14.3`, la solicitud aprobada conserva referencia explícita al
`res.partner` creado/reutilizado (`approved_partner_id`).

Principio:

```text
CUN Provider Application = expediente / gobierno / documentos
res.partner              = maestro operacional estándar Odoo
```

No deben divergir.

Los cambios básicos se sincronizan bidireccionalmente. Los cambios sensibles
(categorías, tributaria, banco, documentos) conservan el flujo de Solicitud de
cambio para no perder control de aprobación.


## Rechazo de onboarding del ganador

La aprobación comercial de una adjudicación y la aprobación como proveedor son
controles independientes.

```text
Adjudicación válida ≠ Proveedor habilitado
```

Por tanto, un rechazo en onboarding invalida la adjudicación operativa vigente
para compra, pero no borra la historia comercial. La Requisición regresa a
Preparación de adjudicación y debe ser validada nuevamente antes de intentar
otra vez el paso a `waiting_provider_registration` o `ready_for_rfq`.
