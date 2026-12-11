# Roadmap Aprobaciones -> Compras -> Pago

## Punto de entrada confirmado

Todo nace en el módulo estándar **Aprobaciones**.

Categoría actual:

`Crear solicitudes de cotización`

No se creará un motor paralelo de requerimientos si el estándar puede extenderse.

## CPE-FO02

El formato CUN debe adaptarse sobre la solicitud de Aprobaciones.

Contiene, entre otros:

- Bien / Servicio.
- Validación técnica.
- Fecha.
- Solicitante.
- Vicerrectoría.
- Sede / CUNAD / CeCo.
- Justificación.
- Líneas de requerimiento.
- Unidad.
- Cantidad.
- Presupuesto aprobado incluido IVA.
- Fondo.
- Centro de costo.
- Función.
- Rubro.
- Secuencia.
- Código presupuestal.
- Observaciones.
- Condiciones comerciales.
- Aprobaciones internas.

## Selección del proveedor

El requerimiento nace sin proveedor.

Después de aprobado, Compras selecciona uno o varios proveedores elegibles.

La elegibilidad se basará principalmente en categorías/subcategorías CUN y posteriormente podrá complementarse con `product.supplierinfo`.

## Catálogo de bienes y servicios

No se crearán productos duplicados por proveedor.

Se utilizará un catálogo institucional `product.template/product.product`.

Las categorías CUN servirán para determinar proveedores elegibles.

## Flujo

```text
Aprobaciones
→ requerimiento aprobado
→ proveedor(es) elegible(s)
→ RFQ / purchase.order estándar
→ Confirmar
→ Orden de compra
→ Recepción si aplica
→ Factura proveedor / account.move
→ Pago / account.payment
→ Conciliación
```

## Regla técnica

No insertar directamente por SQL:

- `purchase_order`
- `purchase_order_line`
- `account_move`
- `account_payment`

SQL se usa para diagnóstico/preparación de datos. Los documentos de negocio se crean mediante UI/ORM.


## Estado actualizado al 24/08/2026

```text
[x] Migración histórica XLSX
[x] Migración histórica XML/XSD
[ ] Catálogo bienes/servicios CUN
[ ] Adaptación Aprobaciones / CPE-FO02
[ ] Aprobación -> RFQ
[ ] Orden de compra -> Portal proveedor
[ ] Facturación
[ ] Pagos
```


## Gate funcional Catálogo + Aprobaciones — 24/08/2026

Confirmado:

```text
[x] product.template estándar como catálogo institucional
[x] subcategoría CUN para clasificación
[x] proveedor elegible por subcategoría aprobada
[x] múltiples bienes/servicios por requerimiento
[x] requerimiento nace sin proveedor
[x] selección posterior de proveedor(es) por Compras
[x] una RFQ estándar por proveedor elegido
[x] solicitante crea/envía
[x] Jefe inmediato aprueba
[x] Vicerrector aprueba
[x] validación técnica condicional
[x] representante por área seleccionada
```

Pendiente antes de desarrollar:

```text
[ ] aclarar si se crea categoría CUN aparte en Aprobaciones o sección aparte
[ ] definir orden de validación técnica
[ ] definir efecto de rechazo técnico
```

Propuesta de validación técnica:

```text
¿Requiere validación técnica?
→ No: Jefe inmediato → Vicerrector
→ Sí:
   seleccionar áreas
   → representantes de áreas validan
   → Jefe inmediato
   → Vicerrector
```


## Gate cerrado — Requerimiento de bienes y servicios CUN

Categoría nueva dentro del módulo estándar Aprobaciones:

`Requerimiento de bienes y servicios CUN`

Flujo:

```text
Solicitante
→ Enviar
→ Validación técnica condicional
→ Jefe inmediato
→ Vicerrector
→ Compras
→ Proveedores elegibles
→ RFQ estándar
```

Si una validación técnica no es conforme:

```text
Corrección requerida
→ vuelve al solicitante
→ corrige
→ reenvía
```

No se considera rechazo definitivo.

Validadores técnicos iniciales:

```text
Mercadeo
Tecnología
Infraestructura
```

Cada área seleccionada debe tener un usuario representante configurado.

Siguiente actividad:

`sql/sql_preflight_aprobaciones_cpefo02.sql`

No desarrollar hasta revisar sus resultados.


## Hallazgo técnico real de Aprobaciones

La instalación ya tiene `Crear solicitudes de cotización` (`approval_category.id=9`) con `approval_type=purchase`. `approval_product_line` incluye `seller_id` y `purchase_order_line_id`. Se reutilizará esa integración estándar si APPR00003 confirma el vínculo con Compras.


## Pre-flight Aprobaciones -> RFQ cerrado

Se confirmó con `APPR00003` que Odoo ya enlaza:

```text
approval.request
→ approval.product.line
→ purchase.order.line
→ purchase.order (draft/RFQ)
```

Ejemplo real:

```text
APPR00003
→ P00006
→ Wood Corner
→ draft
→ 1550.20
```

Por tanto, la fase CUN no implementará un motor paralelo de RFQ.


## Configuración organizacional — decisión cerrada

No se usarán usuarios hardcodeados.

La producción administrará responsables desde:

```text
Configuración
→ Organización CUN
→ Vicerrectorías
→ Áreas técnicas
```

El jefe inmediato se resuelve desde `hr.employee.parent_id`.

Los datos demo se crean solo en la base local y no forman parte de la lógica
de producción.


## Dependencia previa RR. HH. — completada

La jerarquía local de empleados necesaria para simular el flujo de aprobación
ya está operativa.

Disponible para pruebas:

```text
Solicitante
→ Director/Jefe
→ Vicepresidente
→ Presidente
```

y responsables de:

```text
Tecnología
Infraestructura
Mercadeo
```

Estado:

```text
[x] preparación RR. HH. local cerrada
[ ] implementar Aprobaciones CUN / CPE-FO02
```


## CPE-FO02 — desarrollo 19.0.8.0.0

```text
[x] categoría CUN en Aprobaciones
[x] campos encabezado CPE-FO02
[x] campos presupuestales por línea
[x] CeCo con cuenta analítica
[x] resolución jefe por HR
[x] resolución Vicepresidente por jerarquía HR
[x] áreas técnicas seleccionables
[x] validador técnico = gerente estándar del departamento
[x] validación técnica paralela
[x] retorno a corrección con motivo
[x] reenvío desde estado editable
[x] jefe inmediato
[x] Vicepresidente
[x] cierre sobre estado aprobado estándar
[ ] validar runtime en Odoo
[ ] selección de proveedores elegibles
[ ] múltiples RFQ, una por proveedor
```


## Simplificación del workflow — 19.0.8.0.2

```text
CPE-FO02
→ aprobadores configurados por administrador
→ estándar Odoo Approvals
→ Approved
→ Compras/RFQ estándar
```

Estado:

```text
[x] CPE-FO02 campos funcionales
[x] aprobadores 100% configurables
[x] no generación dinámica de approvers
[x] integración purchase conservada
[ ] upgrade runtime
[ ] prueba aprobación estándar
[ ] prueba RFQ posterior
```


## CPE-FO02 19.0.8.1.0

```text
[x] diseño integrado a UI estándar
[x] productos CPE dentro de pestaña Productos
[x] observaciones dentro de Descripción
[x] aprobadores dentro de pestaña estándar
[x] jefe automático requerido
[x] técnicos automáticos requeridos
[x] admin conserva aprobadores configurables
[x] acción de devolver para corrección
[ ] upgrade runtime
[ ] datos demo productos/proveedor/CeCo por ORM local
[ ] prueba completa de aprobación
[ ] prueba RFQ
```


## Datos presupuestales demo

```text
[x] estructura del código identificada
[x] política de simulación definida
[ ] crear centros de costo por ORM local
[ ] crear proveedor/productos por ORM local
[ ] generar JSON de catálogo presupuestal demo
[ ] implementar catálogo productivo configurable en addon
```


## Catálogo presupuestal — 19.0.8.2.0

```text
[x] datos maestros demo por ORM
[x] diseño estructurado del código
[x] modelos configurables dentro del mismo addon
[x] Many2one en línea CPE
[ ] prueba runtime del catálogo
[ ] crear CPE de ejemplo
[ ] aprobar CPE
[ ] propagar analítica/código a RFQ/OC
[ ] validar factura proveedor
```


## Presupuesto + Organigrama — 19.0.8.3.0

```text
[x] Vicerrectoría vinculada a RR. HH.
[x] Área vinculada y validada contra jerarquía RR. HH.
[x] secuencia Proyecto
[x] secuencia Número de registro
[x] filtro de códigos por Vicerrectoría del CPE
[ ] ejecutar demo Capital Social
[ ] crear primer CPE con código CSCM
[ ] aprobar
[ ] propagar a RFQ/OC
```


## Capital Social demo

```text
[x] organigrama demo por ORM
[x] catálogo presupuestal demo
[x] secuencias
[x] idempotencia
[ ] validar visualmente en Odoo
[ ] crear CPE Capital Social
[ ] aprobar CPE
[ ] generar RFQ
[ ] propagar Centro de costo + Código presupuestal
[ ] probar factura proveedor
```


## Aprobadores CPE — claridad 19.0.8.4.0

```text
[x] jefe derivado de RR. HH.
[x] técnico derivado de gerente de departamento
[x] aprobador ADMIN conservado
[x] vista previa sin tocar approval.approver en onchange
[x] nombres simples de departamentos
[ ] validar visualmente preview
[ ] Enviar y verificar aprobadores persistidos
[ ] completar aprobación
[ ] continuar RFQ
```


## Aprobación por organigrama

```text
[x] Jefe dinámico
[x] Vicerrectoría dinámica
[x] Vicerrector dinámico
[x] Técnicos dinámicos
[x] aprobadores ADMIN = adicionales
[ ] limpiar aprobador demo fijo local
[ ] validar visualmente
[ ] Enviar CPE
[ ] completar aprobación
[ ] continuar RFQ
```


## Ítems no catalogados

```text
[x] CPE permite producto no creado
[x] CPE permite proveedor no definido
[x] descripción/UoM/cantidad son mínimo requerido
[ ] etapa Compras: crear/vincular producto antes de RFQ
[ ] etapa Compras: elegir uno o varios proveedores
[ ] generar RFQ estándar por proveedor
```


## Estándar Approvals restaurado

```text
[x] CPE aislado de otras categorías en product_line_ids
[x] aprobadores automáticos persistidos antes de Submit
[x] onchange sin NewId approvers
[ ] upgrade runtime
[ ] resincronizar borradores antiguos
[ ] validar Enviar
[ ] validar otra categoría Approval
[ ] continuar CPE → RFQ
```


## Requisición visible desde Compras — 19.0.8.5.0

```text
[x] nombre visual Requisición de compras
[x] secuencia CPE conservada
[x] Sede/CUNAD/CeCo separados
[x] acceso desde Compras
[x] acceso a solicitudes proveedor desde Compras
[x] acceso a cambios proveedor desde Compras
[x] proveedor retirado del formulario del solicitante
[ ] validar runtime
[ ] cerrar aprobación
[ ] diseñar bandeja de requisiciones aprobadas para Compras
[ ] generar RFQ por proveedor
```


## Ajustes previos a RFQ — 19.0.8.5.1

```text
[x] formulario Requisición seccionado
[x] cabecera estándar duplicada limpiada
[x] Referencia/Categoría movidas a Solicitante
[x] Justificación corregida
[x] acción Compras corregida sin XMLID en contexto cliente
[ ] validar runtime
[ ] completar prueba de aprobación
[ ] diseñar bandeja Compras de requisiciones aprobadas
```
