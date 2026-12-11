# Incidencias y soluciones relevantes

## Error VAT Colombia al aprobar proveedor

Síntoma: identificación fiscal inválida.

Solución: respetar el tipo real de documento; CC no debe tratarse como NIT.

## `No database is selected`

La integración API debe enviar el encabezado/configuración de base requerido por Odoo cuando aplique.

## Portal `/proveedores/registro` y Website

Se ajustaron las plantillas para convivir con Website y login estándar sin modificar core.

## `request.session.modified`

Odoo 19 no expone esa propiedad como se intentó inicialmente. Se corrigió el manejo de sesión.

## `/my/account` devolvía JSON

Se ajustó el flujo estándar del formulario Portal para conservar la navegación esperada.

## Campo city no enfocables / HTML validation

Se eliminó la dependencia incorrecta de controles ocultos requeridos y se adaptó el catálogo de ciudad.

## Seguridad Portal

Se corrigió un diseño demasiado amplio basado en `supplier_rank`/sector. La validación terminó usando proveedor CUN aprobado + datos de identidad ya protegidos.

## `KeyError: complete_name`

`res.partner.category` no dispone de `complete_name` en esta instalación. La traza usa `Categoría padre / Subcategoría`.

## Registry caído por migración

Error:

```text
ImportError: cannot import name 'get_module_resource'
from 'odoo.modules.module'
```

Causa: uso de API eliminada/incompatible de Odoo 19.

Solución `19.0.7.0.1`:

- eliminar dicho import;
- usar `odoo.tools.file_path`;
- localizar XSD solo cuando se ejecuta validación XML;
- si falta recurso, fallar la operación de migración, no todo Odoo.

## Advertencias ajenas al addon

Los logs pueden mostrar:

- PostgreSQL 12 por debajo del mínimo recomendado para Odoo 19;
- bases antiguas Odoo 14/16/17/18 omitidas;
- Fetchmail sin alias.

Estas incidencias son independientes del flujo de proveedores salvo que un traceback señale expresamente al addon.

## Migración: solicitud activa duplicada

Síntoma:

`There is already an active provider application with the same identification.`

Causa: el importador encontraba el contacto por VAT, pero buscaba la solicitud
aprobada por VAT + email. Un correo diferente provocaba que intentara crear
otra solicitud para la misma identificación.

Solución `19.0.7.0.3`: reutilizar solicitud aprobada por
tipo de identificación + VAT + país. Una solicitud pendiente real se trata
como conflicto explícito.


## Migración — unicidad de correo

Se formalizó la regla CUN:

`1 proveedor CUN = 1 correo único`.

Se valida en la simulación y otra vez antes de importar contra:

- filas del mismo archivo;
- contactos;
- solicitudes CUN;
- usuarios Odoo / Portal.

La revalidación de `MIG-CUN-00002` terminó con cero errores, confirmando que
los dos correos del archivo de ejemplo no tienen conflicto en el entorno actual.


## Preparación RR. HH. local

### Incidencia: SQL directo sobre `hr_job`

Síntoma:

```text
alias_id NOT NULL
```

Causa:

La instalación estándar incluye Reclutamiento y `hr.job` requiere la lógica
ORM asociada a `mail.alias.mixin`.

Solución definitiva:

```text
Descartar SQL directo para crear la simulación HR.
Usar script local con ORM estándar de Odoo.
```

### Incidencia: campo de grupos en `res.users`

En este entorno Odoo 19 se utilizó:

```text
group_ids
```

en lugar del enfoque antiguo esperado por el primer intento.

El script ORM quedó adaptado.

### Incidencia: nombre real de base

Nombre incorrecto usado inicialmente:

```text
entrepit19_pruebas
```

Nombre correcto:

```text
entrepite19_pruebas
```

### Resultado final

```text
7 departamentos
8 cargos
8 usuarios
8 empleados
8 autenticaciones OK
idempotencia OK
```


## CPE-FO02 — consideraciones de implementación

La nueva lógica evita repetir los errores del setup HR:

```text
- no INSERT SQL para workflow;
- no IDs de usuarios;
- no nombres de Vicepresidencias en código;
- no campos custom en Empleados para representar jerarquía.
```

La jerarquía se resuelve sobre `hr.employee.parent_id`,
`hr.department.parent_id` y `hr.department.manager_id`.


## RPC CPE-FO02 — `manager_approval = no`

Traceback:

```text
Wrong value for approval.category.manager_approval: 'no'
```

Corrección:

```text
manager_approval = required
```

Además se decidió reutilizar completamente la configuración estándar de
Aprobadores de la categoría. Las líneas configuradas por el administrador
se copian a la ruta CUN como aprobadores adicionales.


## Simplificación de Aprobadores

Para evitar dependencias innecesarias entre RR. HH. y Aprobaciones se elimina
el workflow dinámico propuesto inicialmente.

Solución final:

```text
Administrador configura approval.category.approver_ids.
Odoo estándar ejecuta el flujo.
```

La jerarquía RR. HH. sigue disponible para consulta y para completar el
formato, pero no se usa para crear aprobadores.


## UI CPE-FO02 v53 demasiado separada

Problema:

Los campos CPE se agregaron como grupos completos al final del `sheet`,
produciendo una segunda interfaz debajo de las pestañas estándar.

Corrección 19.0.8.1.0:

```text
encabezado estándar → campos de solicitante
Productos estándar → columnas presupuestales CPE
Descripción estándar → observaciones / condiciones
Aprobadores estándar → manager/técnicos requeridos
```

No se duplica el formulario.


## RPC 19.0.8.1.0 — XPath de `product_line_ids`

Error:

```text
//field[@name='product_line_ids']/list/field[@name='quantity']
no se puede localizar en la vista principal
```

Diagnóstico:

El formulario estándar expone el campo `product_line_ids`, pero no expone la
subvista list como descendiente XML dentro de la arquitectura heredable.

Solución 19.0.8.1.1:

- heredar el campo x2many completo;
- reemplazar únicamente `product_line_ids`;
- conservarlo exactamente en la pestaña estándar Productos;
- reproducir las columnas estándar visibles;
- agregar allí las columnas CPE;
- no intervenir la subvista interna de `approver_ids`.


## RPC `Expected singleton` al marcar validación técnica

Síntoma:

```text
approval.approver(<NewId ...>, <NewId ...>)
```

Causa:

duplicación temporal del mismo usuario dentro de `approver_ids` durante
`onchange`.

Solución 19.0.8.1.2:

- no crear aprobadores durante onchange;
- sincronizar únicamente sobre registros persistidos al enviar;
- deduplicar por `user_id`;
- priorizar la línea manual/de categoría cuando existe;
- convertirla en requerida en lugar de duplicarla.


## Ajuste de diseño — Código presupuestal basado en organigrama

La relación `hr_department_id` dejó de ser meramente informativa.

Ahora Vicerrectoría y Área presupuestales deben estar vinculadas al organigrama
y se valida la dependencia real del Área.

También se automatizan las dos secuencias que la guía define explícitamente:

```text
Proyecto: 3 dígitos
Número de registro: 6 dígitos
```


## Warning Odoo 19 — `_sql_constraints` no soportado

El framework Odoo 19 emite:

```text
Model attribute '_sql_constraints' is no longer supported,
please define models.Constraint on the model.
```

Corrección para el catálogo presupuestal:

```python
_cun_budget_code_company_uniq = models.Constraint(
    "UNIQUE(code, company_id)",
    "El Código presupuestal debe ser único por compañía.",
)
```

La migración se realizó en 19.0.8.3.1.

## Warning PostgreSQL 12

La base local funciona sobre PostgreSQL 12.16.

Odoo 19 requiere PostgreSQL 13 o superior.

No se modifica PostgreSQL dentro de esta fase funcional, pero debe existir un
plan de actualización antes del paso a producción.


## Migración completa `_sql_constraints` → `models.Constraint`

Después del warning de Odoo 19 se revisó todo el addon, no solo el catálogo
presupuestal.

Migrados:

```text
cun.erp.provider.change.document
cun.erp.provider.document
cun.erp.economic.sector
cun.erp.provider.application
cun.erp.budget.vicerrectory
cun.erp.budget.area
cun.erp.budget.project
cun.erp.budget.group
cun.erp.budget.code
```

Resultado:

```text
0 declaraciones `_sql_constraints` restantes en Python.
```

Esto alinea el addon completo con la API de constraints de Odoo 19.


## Aprobadores automáticos no visibles en borrador

La v56 corrigió el RPC `Expected singleton` dejando de crear
`approval.approver` durante onchange. Como consecuencia, el borrador solo
mostraba las líneas persistentes/configuradas por el administrador.

Solución 19.0.8.4.0:

```text
- NO volver a crear approval.approver en onchange;
- mostrar campos calculados de vista previa;
- crear las líneas reales únicamente al Enviar.
```

Así se mantiene la seguridad del estándar y el usuario entiende el flujo antes
de enviar.

## Nombres jerárquicos de hr.department

Odoo 19 permite:

```python
context={'hierarchical_naming': False}
```

para mostrar `department.name` en vez de `complete_name`.

Se aplica en el CPE a:

```text
Vicerrectoría
Dirección
Áreas técnicas
```

sin cambiar Empleados globalmente.


## Vicerrector fijo incorrecto en CPE Capital Social

Síntoma:

El solicitante pertenecía a Capital Social, pero en Aprobadores permanecía
`Vicepresidente Administrativo y Financiero Demo CUN`, proveniente de una
regla de categoría creada como dato demo.

Corrección:

```text
Vicerrector requerido
→ se deriva del organigrama del solicitante

approval.category.approver
→ solo aprobadores adicionales
```

La regla local anterior se elimina por ORM, nunca con una condición hardcodeada
en el addon productivo.


## Código presupuestal mostraba solo `Crear`

Causa:

El dominio del Many2one filtraba por la Vicerrectoría almacenada en el
`approval.request`. Un borrador antiguo o todavía no refrescado podía tener la
Vicerrectoría vacía y por tanto devolver cero códigos.

Corrección:

```text
selector UI
→ company_id + active

validación servidor al Enviar
→ confirma que el código pertenece a la Vicerrectoría real del solicitante
```

Además se deshabilita crear códigos presupuestales desde la línea del CPE.


## Botón Enviar ausente en CPE00007

Causa funcional:

Después del hotfix del singleton se evitó crear `approval.approver` durante
onchange. Sin embargo, los aprobadores automáticos tampoco se persistían hasta
`action_confirm`.

El estándar de Odoo necesita aprobadores reales en el borrador para habilitar
su flujo normal de envío.

Solución 19.0.8.4.3:

```text
create/write de CPE persistido
→ sincronizar approval.approver

onchange
→ solo preview
```

Así no regresamos al error `NewId` y mantenemos el botón estándar.

## Regresión potencial en otras categorías Approval

Causa:

La vista CPE reemplazaba `product_line_ids` en el formulario padre, por tanto
la sustitución aplicaba a todas las categorías.

Corrección:

```text
campo estándar
→ permanece intacto para no-CPE

campo CPE adicional
→ visible exclusivamente en la categoría CPE
```


## Campo combinado Sede / CUNAD / CeCo

Problema:

El CPE inicial representaba tres conceptos distintos en un solo Char.

Corrección 19.0.8.5.0:

```text
cun_site                  → Sede
cun_cunad                 → CUNAD
cun_request_cost_center_id → CeCo / Analítica
```

`cun_site_location` permanece oculto como dato legado para no eliminar
información histórica.

## Navegación Compras ↔ Proveedores CUN

Se implementan menús alias a acciones existentes. No se copian registros ni
se cambia la propiedad de los modelos.


## EvalError al abrir Requisiciones desde Compras

Error:

```text
Token cannot be parsed
%(cun_erp_provider_management.approval_category_cun_goods_services)d
```

Causa:

El `context` de `ir.actions.act_window` era evaluado por el cliente y contenía
un placeholder XMLID no resuelto.

Solución 19.0.8.5.1:

```text
ir.actions.server
→ approval.request.action_cun_open_my_purchase_requisitions()
→ env.ref(CPE_CATEGORY_XMLID)
→ env.user.id
```

La acción resultante filtra:

```text
category_id = Requisición de compras
request_owner_id = usuario actual
```

y al crear usa esos mismos valores como defaults.

## Editor de Justificación colapsado

La segunda representación del campo `reason` estaba dentro de un `group`,
provocando una presentación incorrecta del editor.

Solución:

```text
reason estándar
→ widget="html"
→ colspan=4
→ ancho completo
```


## RPC upgrade — External ID de acción con modelo diferente

Error:

```text
found record of different model ir.actions.act_window
```

Diagnóstico:

Un External ID de Odoo queda ligado al modelo del registro que creó. No se
puede reutilizar el mismo XMLID para pasar de `ir.actions.act_window` a
`ir.actions.server`.

Solución 19.0.8.5.2:

```text
acción server nueva:
action_cun_purchase_my_requisitions_server

menú:
actualizado para apuntar a esa acción
```

La acción histórica no se fuerza a borrar ni convertir.


## `date` nativo seguía visible después de 19.0.8.5.3

Evidencia Studio:

```text
campo: Date
modelo: approval.request
```

El label quedaba oculto, pero el valor seguía renderizándose bajo el nombre de
la solicitud.

Solución 19.0.8.5.4:

```xml
<xpath expr="//field[@name='date']" position="attributes">
    <attribute name="invisible">
        cun_is_cpe_request or has_date == 'no'
    </attribute>
</xpath>
```

Se aplica un xpath independiente al label y otro al field, evitando depender
de la combinación `add/separator`.


## ParseError 19.0.8.5.4 — label `date_confirmed` inexistente

El XPath asumía que la vista estándar tenía:

```xml
<label for="date_confirmed"/>
```

pero Odoo 19 no expone ese nodo en la vista padre.

Solución 19.0.8.5.5:

```xml
<xpath expr="//field[@name='date_confirmed']" position="attributes">
    ...
</xpath>
```

No se vuelve a apuntar a nodos no presentes.


## ParseError search view Q1 — atributos legacy en `<group>`

Error:

```text
La definición de la vista
approval.request.cun.purchase.requisition.search
no es válida
```

Causa:

```xml
<group expand="0" string="Agrupar por">
```

Odoo 19 valida las search views con un schema que no admite `expand` ni
`string` en ese nodo.

Corrección:

```xml
<group>
```

Los filtros `group_by` internos se conservan sin cambios.


## Cotizador veía la Requisición pero no sus Productos

Síntoma:

La vista abría correctamente porque el Cotizador tenía acceso a
`approval.request`, pero `product_line_ids` aparecía vacío.

Causa:

Las líneas `approval.product.line` tienen controles de acceso/reglas propios.

Solución 19.0.8.7.3:

- ACL read-only para el grupo Cotizador CUN.
- Regla restringida a líneas cuya Requisición está asignada al usuario.
- Sin permisos de modificación de la necesidad aprobada.


## Error de acceso approval.approver al gestionar proveedores

Error:

```text
Cotizador ... no tiene acceso 'leer' a:
Aprobador (approval.approver)
```

Solución 19.0.8.8.1:

- ACL read-only al grupo Cotizador CUN.
- Regla limitada a aprobadores de la Requisición asignada.
- Sin permisos de modificación sobre approval.approver.


## Correos Q2A permanecían en estado Saliente

Síntoma:

```text
mail.mail = Saliente
```

aunque la Requisición mostraba invitación enviada.

Solución 19.0.8.8.2:

- entrega inmediata mediante `mail.mail.send(raise_exception=True)`;
- `Enviado` solo se registra después de confirmación de `mail.state = sent`;
- un fallo SMTP deja la invitación reintentable y registra el error;
- no se genera RFQ ni se revierte la aprobación.


## Forbidden al abrir token de candidato externo

El `write()` de la invitación exigía permisos de Cotizador incluso para la
actualización técnica `sent → opened` realizada después de validar el token.

19.0.8.8.3 permite ese cambio únicamente con contexto interno
`cun_invitation_system_write`.

## Proveedor autenticado sin bandeja de Cotizaciones

Se agrega `/my/cotizaciones` y `/my/cotizaciones/<id>` para que un proveedor
CUN aprobado consulte desde su Portal las invitaciones que le pertenecen.


## 500 QWeb al abrir Cotizaciones CUN

Traceback:

```text
AssertionError:
QWeb widgets do not work correctly on 'td' elements
```

El `t-field` de la fecha límite estaba aplicado directamente al `<td>`.

Solución 19.0.8.8.4:
usar `<span t-field="..."/>` dentro de la celda y normalizar el mismo patrón
en las páginas de cotización pública y Portal.


## 500 `KeyError: website` al abrir invitación externa

La ruta `/proveedores/cotizacion/<token>` renderizaba un layout Website sin
haber sido declarada `website=True`.

Solución 19.0.8.8.5:

- `website=True` en la ruta pública;
- `website.layout` para la página externa.


## External ID no encontrado — acción Reabrir recepción

Traceback:

```text
External ID not found in the system:
cun_erp_provider_management.action_cun_requisition_quotation_reopen_wizard
```

Causa:

`approval_cpefo02_views.xml` referenciaba la acción del wizard antes de que
Odoo cargara el XML que crea esa acción.

Solución 19.0.8.9.1:

Mover en `__manifest__.py`:

```text
wizard/cun_requisition_quotation_reopen_wizard_views.xml
```

antes de:

```text
views/approval_cpefo02_views.xml
```


## External ID de Reabrir recepción persistía tras cambiar orden del manifest

La solución por orden de carga no fue suficiente en el entorno runtime.

Solución definitiva 19.0.8.9.2:

- eliminar interpolación `%(xmlid)d` del botón;
- usar `type="object"`;
- abrir el `TransientModel` desde método Python;
- eliminar la acción XML redundante.

Así la vista ya no depende de que un `ir.actions.act_window` exista durante
su conversión XML.


## Total actual de cotización permanecía en 0

Las páginas Website/Portal no ejecutan onchange ORM para inputs HTML
personalizados. Se añadió cálculo frontend en 19.0.8.9.3; el servidor conserva
su cálculo almacenado como valor definitivo después de enviar la propuesta.


## 500 en páginas de propuesta tras 19.0.8.9.3

La generación del hotfix del total dinámico escapó incorrectamente las
comillas de dos expresiones `t-att-name`. QWeb requiere expresiones Python
normales, sin los backslashes introducidos.

Solución 19.0.8.9.4: restaurar las expresiones QWeb correctas y mantener el
asset JavaScript de cálculo dinámico.


## El addon no actualiza: dependencia externa boto3 sin resolver

Síntoma:

```text
No es posible actualizar el módulo "cun_erp_provider_management".
Hay una dependencia externa sin resolver: boto3
```

Causa:

`boto3` y `cryptography` estaban declaradas en
`external_dependencies` del manifest. Odoo valida esas librerías antes de
permitir el upgrade.

Solución `19.0.8.11.1`:

- retirar la dependencia dura del manifest;
- conservar validación runtime segura;
- documentar instalación explícita en el Python/venv de Odoo;
- producción soportada mediante script `.sh` y secreto externo.


## S3: “sin nombre” / faltan campos obligatorios

Causa: uso incorrecto de `display_name` como campo persistente obligatorio.

Solución `19.0.8.11.3`: usar `name` como `_rec_name` y dejar `display_name`
al mecanismo estándar de Odoo.


## Tabla de documentos cambiaba de tamaño al usar “Ver PDF”

La tabla one2many de documentos pendientes estaba dentro de un `group`
sin ocupar explícitamente las dos columnas. Además, el renderer podía
recalcular anchos a partir de nombres de archivo largos después de acciones.

Solución `19.0.8.11.4`:

- `colspan="2"` para la tabla pendiente;
- clase CSS específica `cun_provider_document_table`;
- ancho estable y `table-layout: fixed`;
- widths de columnas documentales;
- elipsis para textos largos.

El botón `Ver PDF` conserva la misma acción S3/presigned URL.


## OwlError: proposal_storage_key field is undefined

Afectaba principalmente al Cotizador CUN.

Causa:

`proposal_storage_key` está restringido a `base.group_system`, pero la vista
backend lo utilizaba en una expresión `invisible`. Para un usuario sin ese
grupo Odoo elimina el campo del descriptor enviado al cliente y Owl no puede
parsear la vista.

Solución `19.0.8.12.0`:

```text
proposal_storage_key
→ permanece técnico/restringido

proposal_pdf_available
→ boolean calculado con compute_sudo
→ disponible para la vista
→ controla visibilidad del botón Ver PDF
```

No se expone la key física de S3 al Cotizador.


## AccessError al crear una requisición como solicitante

Síntoma:

```text
Failed to read field approval.request.cun_quotation_vendor_ids
No puede acceder a cun.requisition.quotation.vendor
```

Causa:

La pestaña Cotización estaba marcada solo como `invisible` por estado.
En Odoo, un nodo invisible puede seguir formando parte del `arch` y provocar
la lectura de su one2many. El solicitante no debe tener ACL del modelo
`cun.requisition.quotation.vendor`, por diseño.

Solución `19.0.8.12.1`:

```text
pestaña Cotización
→ groups = Cotizador CUN / Compras Administrador
```

Odoo elimina ese nodo del `arch` para solicitantes/aprobadores, por lo que
no intenta leer el modelo restringido. No se amplían permisos.

## “PDF disponible” aparecía como columna

`invisible="1"` no ocultaba correctamente el encabezado técnico del listado.
Se cambia a:

```xml
column_invisible="1"
```

El boolean sigue presente para controlar el botón `Ver PDF`, pero no aparece
como dato funcional.

## Auditoría de invitaciones por correo

Cada envío NUEVO confirmado por `mail.mail.send()` publica una nota interna
en el chatter con destinatario, correo, asunto, fecha límite, ítems y referencia
técnica del correo Odoo. El token/URL personal nunca se publica.


## Chatter mostraba `<br/>` y `<b>` literalmente

El mensaje de radicación se enviaba como texto normal a `message_post`.
Desde `19.0.8.12.3` se construye con `Markup` y valores escapados con `escape`.


## Más mensajes del chatter mostraban etiquetas HTML literalmente

Tras el fix inicial de radicación se identificaron tres mensajes adicionales
en `approval_cpefo02.py` que todavía enviaban HTML dentro de `str` normal:

- asignación a Cotizador;
- ausencia de Cotizador disponible;
- devolución para corrección.

Desde `19.0.8.12.4` todos se construyen con `markupsafe.Markup` y valores
dinámicos escapados con `escape()`.


## Cotización — estados demasiado textuales y chatter inconsistente

Se reemplazó la presentación de Invitación/Correo/Propuesta por semáforos.
Los estados técnicos permanecen intactos para lógica.

El chatter de envío a proveedores ahora utiliza una tarjeta visual CUN por
destinatario, sin exponer el token seguro. Se eliminó el resumen duplicado.


## PDF de propuesta: 404 Portal + AccessError Cotizador

### 404 en proveedor/candidato

La URL AWS S3 presignada era tratada como redirección local por el endpoint
Website. El navegador terminaba en `localhost:1869/<key-s3>?...`.

Solución:
`request.redirect(url, code=302, local=False)`.

### AccessError del Cotizador

El método `_cun_get_proposal_pdf_url()` leía directamente
`proposal_storage_key`, campo restringido a `base.group_system`.

Solución:
la autorización funcional sigue verificándose con
`_cun_check_can_manage_quotation()`, pero los metadatos técnicos de S3 se leen
servidor-side mediante `self.sudo()`. No se relajan ACL ni grupos del campo.


## Q2C — control de adjudicación

No se reutiliza el flujo estándar de aprobación original para adjudicar:
esa aprobación ya certifica la Requisición CPE-FO02. La adjudicación tiene su
propia segregación Cotizador → Validador para no alterar los aprobadores
originales ni reabrir la aprobación presupuestal.

Los precios no provienen del Portal; el Cotizador los transcribe del PDF
seleccionado y los impuestos se relacionan con `account.tax` estándar.


## Requisición no continuaba tras aprobar al proveedor ganador

La liberación automática exigía que el proveedor aprobado coincidiera con la
identidad de la candidatura. En pruebas manuales era posible escribir un NIT
diferente al abrir `/proveedores/registro`, rompiendo la continuidad.

Corrección:
- enlace de onboarding adjudicado con token;
- NIT/correo precargados;
- NIT con DV obligatorio;
- match por NIT como identidad legal principal;
- acción manual de revalidación para diagnóstico/recuperación.


## Solicitud aprobada y Proveedor Odoo mostraban datos diferentes

Ejemplo detectado:
la solicitud CUN-PROV podía mostrar nombre/correo nuevos mientras el contacto
estándar continuaba con los valores antiguos.

Causa:
el onboarding sincronizaba al aprobar, pero `write()` de una solicitud ya
aprobada no propagaba cambios básicos a `res.partner`.

Solución:
- relación `approved_partner_id`;
- sincronización básica bidireccional;
- contexto anti-recursión;
- trazabilidad en ambos chatter;
- botón manual de reparación para registros históricos.


## Adjudicación: Validador y control desalineado

Causa: un `<div>` descriptivo dentro del `group` de Odoo ocupaba celdas de la
matriz del formulario.

Solución: el grupo conserva únicamente campos estándar label/value y el texto
de ayuda pasa a un panel independiente de ancho completo.


## Registro público: ayuda de NIT alteraba el diseño

Incidencia:
la ayuda del dígito de verificación se mostraba como texto permanente debajo
del campo Número de documento, ocupando espacio y desalineando el formulario.
Además el placeholder decía NIT incluso cuando el tipo seleccionado era
Cédula de ciudadanía.

Corrección en `19.0.8.14.5`:
- se restaura el placeholder neutro `Ingresa tu número de documento`;
- se elimina la ayuda permanente debajo del campo;
- se agrega un icono compacto `?` al lado del label;
- al pasar el mouse o enfocar el icono aparece un tooltip flotante;
- el tooltip no modifica alturas ni columnas del formulario.


## CPE quedaba esperando si el proveedor ganador era rechazado

Riesgo:
una Requisición en `Pendiente de registro de proveedor` podía quedar bloqueada
si la solicitud CUN-PROV del ganador era rechazada.

Solución:
`cun.erp.provider.application.action_reject()` notifica al flujo de
adjudicación. La CPE vuelve a Preparación, conserva propuestas PDF, limpia la
decisión vigente y crea actividad para el Cotizador.

## Regresión de acceso del solicitante al campo de cotización (19.0.8.19.2)

Síntoma observado con perfil **Solicitante** al crear/radicar una CPE:

```text
You do not have enough rights to access the field
approval.request.cun_quotation_vendor_ids
```

La pestaña **Cotización** ya estaba correctamente aislada por grupos desde
`19.0.8.12.1`. La regresión se introdujo al agregar además restricción
`groups` directamente sobre el campo `cun_quotation_vendor_ids`. Esa
restricción de campo provoca un `AccessError` técnico durante la lectura del
`approval.request`, aunque el solicitante no tenga ni deba tener acceso a la
pestaña de cotización.

Corrección:

```text
cun_quotation_vendor_ids
→ sin groups a nivel de definición del campo approval.request

pestaña / widget Cotización
→ permanece restringida por groups a roles de Compras autorizados

cun.requisition.quotation.vendor
→ conserva sus ACL; no se otorgan permisos al Solicitante
```

Principio de UX y seguridad:

- un Solicitante no debe leer ni gestionar proveedores invitados, propuestas,
  comparador o adjudicación;
- esa separación se implementa eliminando el nodo de Cotización del `arch` y
  manteniendo ACL en los modelos de cotización;
- los errores funcionales esperados del formulario deben mostrarse como
  validaciones de negocio comprensibles, no como `Error de acceso` técnico.

