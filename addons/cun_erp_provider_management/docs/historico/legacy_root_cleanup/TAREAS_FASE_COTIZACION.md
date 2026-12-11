# Tareas internas — Fase Cotización y Compras

Estado de gate: **CERRADO**

No implementar funcionalmente hasta resolver la única decisión pendiente marcada al final.

## Objetivo

Mantener una única Requisición de compras desde su creación hasta la preparación de la compra, reutilizando:

```text
approval.request
hr.employee / hr.department
mail.activity
mail.thread
Portal
Proveedores CUN
S3
purchase.order
```

Sin crear otra aplicación ni otro addon.

## Decisiones confirmadas

### Rol

```text
Cotizador CUN
```

- será un `res.groups` configurable;
- no se queman usuarios ni IDs;
- una requisición tendrá un solo Cotizador responsable.

### Asignación

Confirmado:

```text
al completar la aprobación estándar
→ asignación automática de Cotizador
```

Si no existe Cotizador elegible, la requisición debe quedar en un estado de excepción:

```text
Pendiente de asignación de cotizador
```

y generar actividad/alerta para un Gerente de Compras.

**Pendiente:** regla exacta para elegir automáticamente entre varios Cotizadores.

### Estado estándar vs estado Compras

No modificar:

```text
approval.request.request_status
```

Después de aprobación se agrega un estado operativo CUN independiente.

Propuesta de estados UI:

```text
Pendiente de asignación de cotizador
En gestión de cotización
Solicitud de cotización enviada
En recepción de propuestas
En evaluación de ofertas
Pendiente de registro de proveedor
Lista para generar RFQ
RFQ generada
Orden de compra confirmada
```

La aprobación estándar sigue mostrando:

```text
Por enviar
Enviado
Aprobado
Rechazado
```

solo donde corresponda al flujo de Approvals.

### Notificaciones al Cotizador

Al asignar:

```text
- actividad Odoo;
- notificación Inbox;
- correo;
- chatter.
```

### Vista única en Compras

Debe existir solamente:

```text
Compras
→ Requisiciones de compras
```

No mantener como menú separado:

```text
Aprobaciones de requisiciones
```

La misma acción debe permitir filtros:

```text
Mis solicitudes
Por aprobar
Asignadas a mí
Pendientes de asignación
En cotización
Pendientes de registro de proveedor
Listas para compra
Todas
```

Permisos confirmados:

```text
Gerente de Compras:
- Pendientes de asignación
- Todas

Usuario normal:
- lo solicitado por él
- lo que debe aprobar
- lo asignado a él
```

Columnas objetivo:

```text
Requisición
Fecha de solicitud
Solicitante
Vicerrectoría
Estado de aprobación
Estado de compras
Cotizador
Presupuesto
```

### Proveedores para cotización

La Requisición tendrá una sección/pestaña dentro del mismo formulario:

```text
PROVEEDORES / COTIZACIÓN
```

Se podrán seleccionar varios destinatarios.

Dos clases:

```text
Proveedor CUN existente/aprobado
Proveedor candidato no registrado
```

El candidato no registrado:

```text
NO crea res.partner
NO aparece en Contactos
NO es proveedor oficial
```

hasta completar onboarding si resulta ganador.

### Comunicación proveedor ↔ Cotizador

Confirmado:

- debe realizarse dentro de Odoo;
- proveedor existente: Portal;
- candidato no registrado: acceso seguro mediante enlace/token público;
- todo acompañado por correo;
- Cotizador conserva chatter, actividades y trazabilidad.

Arquitectura propuesta:

```text
Proveedor Portal
→ espacio de cotización de la Requisición

Candidato externo
→ enlace seguro con token
→ formulario de cotización sin crear usuario/contacto
```

### Propuesta de cotización

Campos confirmados:

```text
Proveedor/candidato
Archivo PDF
Valor total
Impuestos
Moneda
Vigencia
Tiempo de entrega
Observaciones
Estado
Ganador
```

Archivos:

```text
S3
```

No guardar PDFs permanentes en PostgreSQL.

### Ganador

Confirmado:

```text
un único proveedor ganador por Requisición
```

### Ganador no registrado

Identidad:

```text
NIT/documento = principal
correo = validación adicional
```

Flujo:

```text
ganador externo
→ Pendiente de registro de proveedor
→ correo con enlace al registro público
→ onboarding Proveedores CUN
→ aprobación del proveedor
→ vinculación con Requisición
→ Lista para generar RFQ
```

### Documento de Compras

Confirmado:

```text
crear RFQ estándar Odoo primero
→ después Confirmar
→ Orden de compra estándar
```

No crear directamente una OC custom.

Información a transportar:

```text
Referencia CPE
Producto/Descripción
Cantidad
UoM
Centro de costo / Analítica
Código presupuestal
Presupuesto aprobado como control/referencia
Proveedor ganador
```

## Diseño de modelos previsto

Sin implementar aún:

```text
approval.request
+ cun_procurement_state
+ cun_quoting_user_id
+ relaciones de cotización

cun.requisition.vendor
- request_id
- partner_id opcional
- nombre candidato
- identificación
- correo
- token
- estado invitación
- estado propuesta
- propuesta económica
- S3 key
- ganador

purchase.order
+ referencia a requisición CPE

purchase.order.line
+ código presupuestal CUN
+ analítica desde CeCo
```

Los nombres finales pueden ajustarse durante implementación.

## Subfases de implementación

```text
FASE Q1 — IMPLEMENTADA / PENDIENTE VALIDACIÓN RUNTIME
[x] grupo Cotizador CUN
[x] estado operativo CUN
[x] asignación automática Round-Robin al aprobar
[x] actividad/notificación/correo
[x] excepción sin Cotizador + reintento
[x] vista única Requisiciones en Compras
[x] filtros por relación/estado
[x] menú separado Aprobaciones de requisiciones desactivado
[ ] crear usuarios demo Cotizador por ORM
[ ] validar Round-Robin con dos requisiciones aprobadas
[ ] validar correo/actividad/notificación
[ ] validar visibilidad Gerente de Compras / usuario normal

FASE Q2
[ ] tabla Proveedores/Cotización
[ ] proveedor existente
[ ] candidato externo
[ ] botón Enviar solicitud de cotización
[ ] invitaciones correo
[ ] Portal proveedor existente
[ ] enlace seguro candidato externo

FASE Q3
[ ] recepción de propuestas
[ ] PDF a S3
[ ] valor/impuestos/moneda/vigencia/entrega
[ ] evaluación
[ ] ganador único

FASE Q4
[ ] ganador externo → onboarding
[ ] vincular proveedor aprobado
[ ] estado Lista para generar RFQ

FASE Q5
[ ] crear RFQ estándar
[ ] transportar CPE / CeCo / código presupuestal
[ ] confirmar OC estándar
[ ] pruebas de trazabilidad
```

## Decisión final de asignación

Confirmado:

```text
Round-Robin
```

Regla:

```text
Cotizadores activos ordenados de forma estable
+ secuencia Odoo
→ una requisición por turno
→ un solo Cotizador por requisición
```

Si no existe Cotizador activo:

```text
Pendiente de asignación de cotizador
→ alerta/actividad a Administradores de Compras
→ botón Reintentar asignación
```


## Hotfix 19.0.8.7.1

Incidencia durante upgrade:

```text
purchase_requisition_views.xml
approval.request.cun.purchase.requisition.search
→ vista search inválida
```

Causa confirmada:

```xml
<group expand="0" string="Agrupar por">
```

En Odoo 19 el nodo `group` de una search view ya no admite esos atributos
legacy. Se reemplaza por:

```xml
<group>
```

Sin cambios funcionales a Round-Robin, permisos, estados ni filtros.


## Ajuste de flujo 19.0.8.7.2

Decisiones cerradas:

```text
[x] una sola bandeja en Compras
[x] filtros Por aprobar / Aprobadas por mí
[x] primer estado posterior a aprobación = Asignada a cotizador
[x] Cotización vive en una pestaña del mismo formulario
[x] no generar RFQ al aprobar
[x] RFQ se genera solo después de proveedor ganador
[x] RFQ estándar Odoo → Confirmar → misma purchase.order pasa a Orden de compra
[x] no reenviar automáticamente una segunda solicitud al proveedor ganador
```

Cambio técnico clave:

```text
approval_type de la categoría CPE
purchase → False
```

Motivo:

La integración estándar `approvals_purchase` mostraba el botón prematuro
"Crear solicitudes de cotización" y permitía crear `purchase.order` antes de
la evaluación de proveedores.

La Requisición mantiene sus productos mediante `has_product`, pero el puente a
Compras se controlará desde el flujo CUN después de seleccionar ganador.

Validación pendiente:

```text
[ ] botón estándar Crear solicitudes de cotización ya no aparece en CPE
[ ] otras categorías Approval tipo purchase conservan su botón estándar
[ ] filtro Por aprobar exacto
[ ] filtro Aprobadas por mí exacto
[ ] pestaña Cotización visible al aprobar
[ ] estado Asignada a cotizador
[ ] Round-Robin visible en pestaña Cotización
```


## Hotfix 19.0.8.7.3 — Cotizador no veía Productos

Evidencia:

```text
Administrador
→ abre Requisición
→ ve líneas de Productos

Cotizador asignado
→ abre la misma Requisición
→ pestaña Productos vacía
```

Causa:

Odoo Approvals aplica seguridad independiente a:

```text
approval.request
approval.product.line
```

Q1 había habilitado al Cotizador para leer/escribir la Requisición asignada,
pero no había ampliado de forma controlada la lectura de sus líneas.

Corrección:

```text
Cotizador CUN
→ approval.request asignada: acceso existente

Cotizador CUN
→ approval.product.line:
   READ = sí, solo si
   approval_request_id.cun_quoting_user_id == usuario actual

WRITE = no
CREATE = no
UNLINK = no
```

El Cotizador puede consultar exactamente lo aprobado por el solicitante, pero
no puede alterar productos, cantidades o presupuesto de la Requisición.

### Gate Q2 recibido

Confirmado por usuario:

```text
[x] solo Cotizador asignado / Gerente de Compras gestiona Cotización
[x] proveedores existentes: usar proveedores CUN aprobados y elegibles
[x] candidato externo: nombre, NIT/documento, correo, teléfono
[x] uno o más proveedores por solicitud de cotización
[x] propuesta económica por líneas
[x] proveedor existente vía Portal / externo vía enlace seguro
[x] PDF de propuesta en S3
[x] ganador único
[x] justificación obligatoria de selección
```

Pendiente antes de implementar Q2:

```text
[ ] fecha límite obligatoria para recibir propuestas
[ ] permitir reemplazar/modificar propuesta hasta fecha límite y bloquear
    después, salvo reapertura por Gerente de Compras
```


## Q2A — Implementada en 19.0.8.8.0 / pendiente validación runtime

Incluido:

```text
[x] Fecha límite obligatoria antes de enviar.
[x] Tabla Proveedores / candidatos dentro de Cotización.
[x] Proveedor CUN existente.
[x] Selector bloquea creación rápida de res.partner.
[x] Validación servidor: proveedor existente debe ser CUN aprobado.
[x] Candidato externo temporal.
[x] Candidato NO crea res.partner.
[x] Datos candidato: nombre, NIT/documento, correo, teléfono.
[x] Uno o más invitados.
[x] Solo Cotizador asignado / Gerente de Compras gestiona.
[x] Botón Enviar solicitud de cotización.
[x] No crea RFQ / purchase.order.
[x] Estado invitación.
[x] Estado correo.
[x] Token seguro aleatorio.
[x] En PostgreSQL solo se conserva SHA-256 del token, no el token plano.
[x] Reintento rota/invalida token anterior.
[x] Proveedor CUN existente requiere autenticación Portal para abrir enlace.
[x] Candidato externo abre mediante token sin crear usuario/contacto.
[x] Al consultar invitación: estado Invitación consultada.
[x] Requisición pasa a En recepción de propuestas al primer acceso.
[x] Página Q2A muestra Requisición, fecha límite e ítems.
```

Pendiente Q2B:

```text
[ ] captura económica por líneas.
[ ] impuestos/subtotales/total.
[ ] PDF obligatorio a S3.
[ ] edición/reemplazo hasta fecha límite.
[ ] bloqueo al vencer.
[ ] reapertura por Gerente con nueva fecha.
[ ] Portal completo del proveedor existente.
[ ] formulario completo candidato externo.
```

Pruebas Q2A:

```text
[ ] Cotizador ve Productos luego del hotfix 19.0.8.7.3.
[ ] Cotizador puede agregar proveedor CUN aprobado.
[ ] Cotizador no puede crear res.partner desde selector.
[ ] Cotizador puede crear candidato temporal.
[ ] candidato no aparece en Contactos.
[ ] sin fecha límite no permite Enviar.
[ ] fecha pasada no permite Enviar.
[ ] sin invitados no permite Enviar.
[ ] Enviar genera correos y cambia estado a Solicitud de cotización enviada.
[ ] botón no genera purchase.order.
[ ] candidato puede abrir enlace seguro.
[ ] proveedor existente solicita login Portal.
[ ] abrir enlace cambia a Invitación consultada / En recepción de propuestas.
```


## Hotfix 19.0.8.8.1 — Cotizador sin acceso a approval.approver

Síntoma:

```text
Cotizador CUN
→ abre Requisición asignada
→ agrega/selecciona proveedor
→ Error de acceso:
  no tiene acceso 'leer' a approval.approver
```

Causa:

La Requisición usa `approver_ids` para:

```text
- mostrar pestaña Aprobadores;
- calcular usuarios Por aprobar;
- calcular Aprobadas por mí;
- recomputar helpers de bandeja.
```

El Cotizador ya tenía acceso a:

```text
approval.request
approval.product.line
```

pero faltaba lectura controlada sobre:

```text
approval.approver
```

Corrección:

```text
Cotizador CUN
→ approval.approver READ solamente
→ únicamente cuando:
   request_id.cun_quoting_user_id == usuario actual

WRITE = no
CREATE = no
UNLINK = no
```

No se amplían permisos sobre aprobaciones de otras requisiciones.


## Hotfix 19.0.8.8.2 — correos de cotización quedaban en cola

Evidencia runtime:

```text
Ajustes → Correos electrónicos
Solicitud de cotización CUN - CPE00012
Estado: Saliente
Acción disponible: Enviar ahora
```

La invitación mostraba `Encolado`, pero no existía intento de entrega inmediata.

Causa:

```text
_cun_send_invitation_email()
→ creaba mail.mail
→ marcaba invitación como enviada
→ NO ejecutaba mail.mail.send()
```

Corrección:

```text
crear mail.mail
→ guardar mail_id técnico
→ mail.send(raise_exception=True)
→ si mail.state == sent:
     email_state = Enviado
     invitation_state = Invitación enviada
→ si SMTP falla:
     email_state = Error
     invitation_state = Por enviar
     guardar error
     no revertir aprobación ni Requisición
```

Compatibilidad con registros Q2A anteriores:

```text
email_state = sent
→ sigue mostrando "Encolado"
```

No se cambia automáticamente a "Enviado" porque esos correos antiguos todavía
pueden estar realmente en la cola de Odoo.

Para los dos correos de la prueba CPE00012 creados antes de este hotfix:
usar `Enviar ahora` una vez desde Ajustes, o dejar que el cron de correo los
procese. No generar invitaciones duplicadas.


## Hotfix 19.0.8.8.3 — acceso externo y Portal de Cotizaciones

### Candidato externo

Síntoma:

```text
/proveedores/cotizacion/<token>
→ Forbidden
→ "Solo el Cotizador CUN asignado o un Gerente de Compras..."
```

Causa:

El controlador público validaba correctamente el token, pero al marcar la
invitación como `opened`, el método `write()` volvía a exigir permisos de
Cotizador/Gerente.

Corrección:

```text
cun_invitation_system_write=True
→ permite únicamente escrituras técnicas de estado desde controladores
→ no habilita edición funcional por el candidato
→ identidad/invitación sigue protegida para usuarios internos
```

### Proveedor CUN existente

Q2A enviaba el enlace y exigía login, pero no existía todavía una bandeja
visible de Cotizaciones en `/my`.

Se agrega:

```text
Portal / Mi cuenta
→ Cotizaciones CUN
→ lista de invitaciones del proveedor autenticado
→ detalle de Requisición + fecha límite + ítems
```

El enlace recibido por correo:

```text
proveedor existente
→ login Portal
→ validación partner
→ /my/cotizaciones/<id>
```

El candidato externo continúa usando el enlace/token sin crear usuario ni
`res.partner`.

Q2B seguirá agregando en esas mismas pantallas la captura económica y PDF S3.


## Hotfix 19.0.8.8.4 — QWeb 500 Portal / candidato externo

Error runtime:

```text
QWebError
AssertionError:
QWeb widgets do not work correctly on 'td' elements

Template:
cun_erp_provider_management.portal_cun_quotation_list
```

Causa:

La vista QWeb tenía:

```xml
<td t-field="invitation.request_id.cun_quotation_deadline"/>
```

En Odoo 19 `t-field` activa widgets QWeb y no debe aplicarse directamente a
elementos estructurales de tabla como `<td>`.

Corrección:

```xml
<td>
    <span t-field="invitation.request_id.cun_quotation_deadline"/>
</td>
```

También se normalizaron las fechas en:

```text
- página pública del candidato externo;
- detalle Portal del proveedor;
```

para usar `span t-field` y evitar el mismo problema de renderización.

No se cambió:
- tokens;
- permisos;
- Portal authorization;
- invitaciones;
- estados;
- Round-Robin;
- correos.


## Hotfix 19.0.8.8.5 — KeyError `website` en candidato externo

Traceback runtime:

```text
QWebError
KeyError: 'website'
Template: web.frontend_layout
GET /proveedores/cotizacion/<token>
```

Causa:

La ruta pública renderizaba una página Website sin declarar `website=True`.

Corrección:

```python
@http.route(
    "/proveedores/cotizacion/<string:token>",
    ...
    website=True,
)
```

y la plantilla pública usa:

```xml
<t t-call="website.layout">
```

No cambia tokens, permisos, Portal, estados, correos ni Round-Robin.


## Q2A — CERRADA FUNCIONALMENTE

Validado visualmente:

```text
[x] candidato externo abre enlace seguro
[x] proveedor CUN autentica y abre detalle desde Portal
[x] ambos visualizan Requisición, fecha límite e ítems
[x] no se crea RFQ ni Orden de compra
```

## Q2B — Implementada 19.0.8.9.0 / pendiente validación runtime

Incluido:

```text
[x] propuesta económica por cada línea
[x] cantidad/UoM conservadas desde Requisición
[x] precio unitario
[x] impuesto %
[x] subtotal/impuesto/total calculados
[x] moneda activa seleccionable
[x] vigencia obligatoria
[x] tiempo de entrega obligatorio
[x] observaciones
[x] PDF obligatorio por cada envío/reemplazo
[x] PDF físico en S3
[x] Odoo conserva solamente metadata/key S3
[x] reemplazo de propuesta hasta fecha límite
[x] versión de propuesta
[x] PDF anterior se intenta limpiar de S3
[x] vencimiento bloquea envío/reemplazo
[x] Gerente de Compras puede reabrir con nueva fecha + motivo
[x] reapertura rota tokens y reenvía invitaciones
[x] propuesta recibida genera chatter + actividad al Cotizador
[x] intento de correo inmediato al Cotizador
[x] Cotizador/Gerente pueden revisar propuesta dentro de la misma Requisición
[x] Cotizador no puede modificar económicamente la propuesta del proveedor
```

Pendiente Q2C:

```text
[ ] comparación de propuestas
[ ] seleccionar ganador único
[ ] justificación obligatoria
[ ] marcar demás ofertas No seleccionadas
[ ] ganador candidato → onboarding Proveedores CUN
[ ] ganador aprobado → Lista para generar RFQ
```


## Hotfix 19.0.8.9.1 — orden de carga del wizard de reapertura

Error durante upgrade de Q2B:

```text
ValueError: External ID not found in the system:
cun_erp_provider_management.action_cun_requisition_quotation_reopen_wizard
```

La vista:

```text
views/approval_cpefo02_views.xml
```

usa el botón:

```xml
<button
    name="%(cun_erp_provider_management.action_cun_requisition_quotation_reopen_wizard)d"
    type="action"
    string="Reabrir recepción"
/>
```

pero el archivo que crea esa acción se estaba cargando DESPUÉS de la vista.

Orden incorrecto:

```text
views/approval_cpefo02_views.xml
wizard/cun_requisition_quotation_reopen_wizard_views.xml
```

Orden corregido:

```text
wizard/cun_requisition_quotation_reopen_wizard_views.xml
views/approval_cpefo02_views.xml
```

No se cambia la lógica Q2B, S3, Portal, propuesta económica, permisos ni estados.


## Hotfix 19.0.8.9.2 — eliminación definitiva de dependencia XMLID en Reabrir recepción

El error continuó incluso después de reordenar el `__manifest__.py`:

```text
External ID not found:
cun_erp_provider_management.action_cun_requisition_quotation_reopen_wizard
```

El traceback confirma que el fallo ocurre mientras Odoo evalúa el atributo
`name` del botón dentro de `approval_cpefo02_views.xml`.

Para eliminar la dependencia de carga entre archivos XML se cambia:

```xml
<button
    name="%(cun_erp_provider_management.action_cun_requisition_quotation_reopen_wizard)d"
    type="action"
/>
```

por:

```xml
<button
    name="action_cun_open_quotation_reopen_wizard"
    type="object"
/>
```

El método de `approval.request` devuelve directamente:

```python
{
    "type": "ir.actions.act_window",
    "res_model": "cun.requisition.quotation.reopen.wizard",
    "view_mode": "form",
    "target": "new",
    "context": {"default_request_id": self.id},
}
```

La acción XML redundante fue retirada. El wizard sigue siendo un
`TransientModel` estándar y conserva su vista/formulario.

Resultado esperado:

```text
upgrade del addon
→ no intenta resolver XMLID del wizard dentro de la vista
→ vista Approval carga
→ botón Reabrir recepción abre modal por método Python
```


## Hotfix 19.0.8.9.3 — Total actual en vivo

Síntoma:

```text
Cantidad × Precio unitario + Impuesto
→ Total actual seguía mostrando 0.0
```

Afectaba a candidato externo y proveedor Portal.

Causa:

Los inputs de la página pública/Portal son HTML normal. No ejecutan el
`@api.depends` del ORM mientras el usuario está escribiendo. El cálculo
backend existía y se aplicaba al guardar, pero faltaba la previsualización
frontend.

Corrección visual:

```text
Subtotal = Cantidad × Precio unitario
Impuesto = Subtotal × (Impuesto % / 100)
Total actual = Subtotal + Impuesto
```

También se muestra:

```text
Total propuesta = suma de los totales de todas las líneas
```

El JavaScript acepta decimal con punto o coma y actualiza al escribir.
El cálculo ORM existente continúa siendo la fuente definitiva al registrar.


## Hotfix 19.0.8.9.4 — 500 después de agregar total dinámico

Al revisar el XML generado en 19.0.8.9.3 se encontró un error introducido por
el reemplazo automático de QWeb.

Expresión incorrecta:

```xml
t-att-name="\'price_unit_%s\' % line.id"
t-att-name="\'tax_percent_%s\' % line.id"
```

Los backslashes pasan a formar parte de la expresión QWeb y pueden romper la
compilación/render del template.

Expresión corregida:

```xml
t-att-name="'price_unit_%s' % line.id"
t-att-name="'tax_percent_%s' % line.id"
```

Se conserva el cálculo JavaScript en vivo de:

```text
subtotal
impuesto
total por línea
total general
```

y el cálculo ORM sigue siendo la fuente definitiva al guardar.
\n\n## Refactor técnico 19.0.8.10.0 — AWS S3 directo\n\nGate confirmado:\n\n```text\n[x] un solo bucket CUN con prefijos\n[x] eliminar API intermedia /api/v1/s3/*\n[x] credenciales solo en variables de entorno del servidor\n```\n\nQ2B queda pausada funcionalmente hasta validar runtime del refactor S3 directo.\n

## Subfase técnica S3 — 19.0.8.11.0

Esta subfase NO cambia el objetivo principal Q2B/Q2C.

Implementado:

```text
[x] AWS S3 directo mediante boto3
[x] configuración central Almacenamiento AWS S3 CUN
[x] rol Administrador AWS S3 CUN
[x] credenciales cifradas con Fernet
[x] CUN_CREDENTIALS_MASTER_KEY fuera de PostgreSQL
[x] formulario seguro de reemplazo de credenciales
[x] secretos no se vuelven a mostrar
[x] modo IAM Role / cadena estándar boto3
[x] botón Probar conexión
[x] prueba real PUT / GET / DELETE
[x] acceso desde Ajustes para administradores autorizados
[x] acceso operativo desde Proveedores CUN → Configuración
[x] documentación local y producción
```

Pruebas runtime pendientes antes de volver a Q2B/Q2C:

```text
[ ] asignar rol Administrador AWS S3 CUN
[ ] confirmar que usuario sin rol no ve la configuración
[ ] confirmar master key detectada
[ ] guardar bucket/región
[ ] cifrar Access/Secret
[ ] Probar conexión = OK
[ ] onboarding subir/ver PDF
[ ] cambio proveedor subir/ver PDF
[ ] candidato externo subir propuesta PDF
[ ] proveedor Portal subir propuesta PDF
[ ] Cotizador abrir PDF
[ ] reemplazar PDF y confirmar continuidad
```

Después de estas pruebas:

```text
retomar Q2B/Q2C
→ comparación
→ ganador
→ onboarding si aplica
→ RFQ
→ Orden de compra
```


## Hotfix 19.0.8.11.1 — dependencias S3 no bloqueantes

```text
[x] quitar external_dependencies del manifest
[x] mantener import/validación runtime
[x] documentar instalación local Windows
[x] documentar producción con .sh/venv
[x] conservar CUN_CREDENTIALS_MASTER_KEY externa
[x] sin cambios al flujo Requisición/Cotización
```

La subfase S3 sigue pendiente únicamente de pruebas runtime.


## Ajuste visual 19.0.8.11.2 — icono en Ajustes / Integraciones CUN

Se conserva la sección:

```text
Ajustes
→ Integraciones CUN
→ Almacenamiento AWS S3 CUN
```

El identificador técnico del `<app>` de `res.config.settings` ahora usa:

```text
cun_erp_provider_management
```

para que Odoo resuelva el icono estándar del addon desde:

```text
/cun_erp_provider_management/static/description/icon.png
```

No se cambia:

```text
- configuración AWS S3;
- credenciales;
- cifrado;
- permisos;
- Requisiciones;
- Cotización;
- Round-Robin;
- Q2B/Q2C.
```


## Hotfix 19.0.8.11.3 — configuración S3 aparecía “sin nombre”

El modelo `cun.s3.configuration` redefinía `display_name`, que es un campo
especial de Odoo. Esto podía provocar auto-guardado inválido al pulsar botones
y el mensaje “Faltan algunos campos obligatorios”.

Se reemplaza por un campo normal `name` y se repara el registro existente.

No cambia el flujo de Requisiciones, Cotización ni Q2B/Q2C.


## Hotfix visual 19.0.8.11.4 — tablas de documentos estables

Validación previa confirmada:

```text
[x] Conexión AWS S3 correcta
[x] escritura S3
[x] lectura S3
[x] eliminación S3
[x] Ver PDF en documentos oficiales
[x] Ver PDF en documentos pendientes de solicitud de cambio
```

Incidencia visual detectada:

```text
Solicitud de cambio
→ Documentos pendientes
→ tabla cambia de ancho después de pulsar Ver PDF
→ el ancho se recalcula progresivamente
```

Corrección:

```text
- pending_document_ids ocupa las dos columnas del grupo;
- layout CSS aplicado únicamente a tablas documentales CUN;
- ancho de tabla estable al 100 %;
- table-layout fijo;
- columnas documentales con anchos previsibles;
- nombres largos usan elipsis;
- la tabla conserva scroll horizontal solo si la pantalla es estrecha.
```

El mismo comportamiento estable se aplica a:

```text
- documentos de solicitud de proveedor;
- documentos pendientes de solicitud de cambio;
- documentos CUN visibles desde el contacto/proveedor.
```

No se modifica:

```text
S3
cifrado
credenciales
aprobaciones
Requisiciones
Cotización
Q2B/Q2C
```

Después de validar este ajuste se retoma la tarea principal.


## Validación S3 cerrada — 02/09/2026

Validado manualmente:

```text
[x] rol Administrador AWS S3 CUN
[x] CUN_CREDENTIALS_MASTER_KEY detectada
[x] credenciales AWS cifradas
[x] Bucket cun-experience
[x] región us-east-1
[x] Probar conexión
[x] escritura
[x] lectura
[x] eliminación
[x] Ver PDF
[x] documentos de solicitud de cambio
```

La subfase técnica AWS S3 queda cerrada y el desarrollo vuelve al flujo
principal de Requisiciones/Cotización.

## Ajuste Q2B — 19.0.8.12.0

Decisión funcional:

```text
La CUN no normalizará precio, impuestos, moneda, vigencia ni tiempo de entrega
en el formulario Portal, porque cada proveedor administra su propuesta en un
formato comercial diferente.
```

El proveedor/candidato recibe:

```text
- requisición
- fecha límite de recepción
- bienes/servicios solicitados
- descripción
- unidad
- cantidad
```

Y responde únicamente con:

```text
- PDF obligatorio de propuesta
- observaciones opcionales
```

La evaluación posterior se realiza sobre el PDF.

Ajustes adicionales:

```text
[x] corregir OwlError proposal_storage_key para Cotizador
[x] botón Ver PDF directamente en Proveedores / candidatos
[x] Invitación / Correo / Propuesta con badges de estado
[x] correo exitoso de invitación deja trazabilidad en chatter
[x] token seguro NO se copia al chatter
[x] estados técnicos internos de cotización se conservan para lógica
[x] estado visible consolidado: Gestión de cotización
[x] retirar captura estructurada de moneda
[x] retirar vigencia de propuesta
[x] retirar tiempo de entrega
[x] retirar precio unitario
[x] retirar impuesto
[x] retirar total calculado
[x] conservar versionamiento PDF y reemplazo seguro en S3
```

Siguiente prueba:

```text
Cotizador abre requisición
→ sin OwlError
→ revisa proveedores/candidatos
→ envía invitación
→ chatter muestra auditoría del correo
→ proveedor abre invitación
→ ve ítems
→ adjunta PDF + observaciones
→ cotizador ve Propuesta recibida + Ver PDF
```


## Hotfix 19.0.8.12.1 — acceso de solicitante + limpieza de pruebas

Decisiones confirmadas:

```text
- ChatGPT continúa desarrollando/manteniendo el addon.
- Codex NO modifica código del addon.
- Codex solo apoya datos/SQL cuando se solicite expresamente.
- La limpieza elimina únicamente Requisiciones de compras CUN y sus
  registros técnicos dependientes.
- No se eliminan proveedores ni maestros.
```

Correcciones:

```text
[x] solicitante/aprobador ya no debe leer cun_quotation_vendor_ids
[x] pestaña Cotización restringida a Cotizador CUN / Gerente de Compras
[x] seguridad ACL original de cotización se conserva
[x] proposal_pdf_available permanece técnico
[x] column_invisible evita mostrar “PDF disponible”
[x] Ver PDF sigue condicionado al boolean seguro
[x] nuevos correos exitosos dejan auditoría visible en chatter
[x] chatter no expone URL/token seguro
[x] script ORM de limpieza exclusiva de requisiciones
```

Prueba requerida después de actualizar:

```text
1. usuario solicitante normal:
   crear requisición → agregar producto → guardar → enviar

2. aprobadores:
   abrir/aprobar sin AccessError

3. Cotizador:
   abrir requisición aprobada → pestaña Cotización visible

4. Proveedores/candidatos:
   NO debe aparecer columna “PDF disponible”

5. enviar una invitación NUEVA:
   chatter debe mostrar la evidencia del correo

6. ejecutar cleanup únicamente cuando se quiera reiniciar las pruebas
```


## Ajuste 19.0.8.12.2 — Fecha de solicitud y Fecha de radicación

Definición funcional:

```text
Fecha de solicitud
= fecha/hora automática de creación de la Requisición.

Fecha de radicación
= fecha/hora de la primera acción Enviar exitosa.
```

Reglas:

```text
[x] el solicitante NO selecciona manualmente Fecha de solicitud
[x] Fecha de solicitud aparece desde el borrador
[x] el campo nativo `date` de Approvals permanece oculto
[x] al Enviar, Odoo completa internamente `date` para conservar estándar
[x] Fecha de radicación se registra solo después de Submit exitoso
[x] si se devuelve para corrección y se reenvía, conserva la radicación original
[x] ambas fechas quedan en chatter al radicar
[x] listado de Compras muestra Fecha de solicitud y Fecha de radicación
```

No cambia la lógica de aprobadores, devolución, Round-Robin o cotización.


## Hotfix 19.0.8.12.3 — formato HTML del chatter de radicación

Síntoma:

```text
CPE-FO02 radicado.<br/><b>Fecha de solicitud:</b> ...
```

El chatter mostraba las etiquetas HTML como texto.

Causa: `message_post()` recibía una cadena normal; Odoo escapaba el HTML.

Corrección: `Markup` + `escape()` para HTML seguro.

No cambia la lógica de fechas, aprobaciones, cotización ni S3.


## Hotfix 19.0.8.12.4 — normalización completa de HTML en chatter

Después de corregir el mensaje de radicación se detectó el mismo patrón en
otros mensajes del flujo CPE-FO02.

Mensajes corregidos:

```text
[x] Requisición asignada a Cotizador CUN
[x] Requisición aprobada pendiente de Cotizador
[x] Solicitud devuelta para corrección
```

Todos usan `Markup` para HTML seguro y `escape()` para valores dinámicos.

Además, el mensaje de asignación ya muestra el estado funcional visible:

```text
Estado de compras: Gestión de cotización
```

en lugar del antiguo texto técnico:

```text
Asignada a cotizador
```

No cambia la lógica de aprobación, Round-Robin, cotización ni S3.


## Ajustes finales de Gestión de cotización — 19.0.8.13.0

Gate confirmado por el usuario:

```text
1. Cotizador asignado puede cancelar.
2. Gerente/Administrador de Compras puede cancelar y eliminar definitivamente.
3. Semáforos confirmados: verde / amarillo / rojo / neutro.
4. Una sola tarjeta CUN por correo enviado a cada proveedor/candidato.
```

### Cancelación

Durante Gestión de cotización:

```text
Cotizador asignado o Gerente/Admin
→ Cancelar requisición
→ motivo obligatorio
→ Estado de compras = Cancelada
→ invitaciones técnicas = Canceladas
→ tokens de acceso invalidados
→ actividades pendientes de cotización eliminadas
→ recepción de propuestas cerrada
→ trazabilidad en chatter
```

El Gerente/Admin puede eliminar definitivamente SOLO si:

```text
Estado de compras = Cancelada
y no existe RFQ/Orden de compra relacionada.
```

Al eliminar definitivamente se eliminan únicamente los PDFs de propuesta de
esa Requisición y sus datos técnicos. No se eliminan proveedores ni documentos
de onboarding/cambios.

### Semáforos

```text
Invitación ?
🟢 enviada / consultada
🟡 pendiente
🔴 cancelada / vencida

Correo ?
🟢 enviado correctamente
🟡 pendiente / en proceso
🔴 error / cancelación

Propuesta ?
🟢 recibida / ganadora
🟡 esperando propuesta
🔴 vencida sin propuesta / Requisición cancelada
⚪ no seleccionada
```

Los estados técnicos siguen existiendo en backend.

### Chatter de correos

Por cada proveedor/candidato enviado se muestra una tarjeta CUN con branding,
requisición, proveedor/candidato, correo, asunto, fecha límite, ítems y estado.

El token/enlace seguro no se publica en chatter.
Se elimina el resumen duplicado “Solicitudes de cotización enviadas”.


## Hotfix 19.0.8.13.1 — acceso al PDF de propuesta

Se detectaron dos incidencias diferentes durante la prueba CPE00017.

### Proveedor Portal / candidato externo: 404 al abrir PDF

Síntoma observado:

```text
localhost:1869/cotizaciones/CPE00017/...pdf?AWSAccessKeyId=...
→ 404 Website
```

La URL presignada de AWS S3 es externa. Los endpoints intermedios de
Requisición utilizaban `request.redirect(url)` sin indicar explícitamente que
el destino era externo.

Corrección:

```python
request.redirect(url, code=302, local=False)
```

aplicada tanto a:

```text
/proveedores/cotizacion/<token>/pdf
/my/cotizaciones/<id>/pdf
```

### Cotizador CUN: AccessError sobre proposal_storage_key

`proposal_storage_key` y `proposal_s3_bucket` continúan restringidos a
Administradores del sistema. Eso es correcto y NO se abrió el permiso.

La acción funcional `Ver PDF` ahora:

```text
Cotizador autorizado
→ acción Ver PDF
→ método servidor valida permiso funcional
→ servidor lee key/bucket con sudo
→ genera presigned URL
→ navegador abre S3
```

El Cotizador nunca recibe ni necesita acceso ORM directo a la key técnica.

Además los templates y controladores usan `proposal_pdf_available` para
decidir si existe propuesta, evitando depender de `proposal_storage_key`.

Prueba requerida:

```text
1. Proveedor CUN Portal:
   Ver PDF actualmente registrado → abre PDF S3.

2. Candidato externo:
   Ver PDF actualmente registrado → abre PDF S3.

3. Cotizador CUN:
   Ver PDF → no AccessError → abre PDF S3.

4. Confirmar que el navegador ya NO navega a:
   localhost:1869/cotizaciones/<key-s3>?AWSAccessKeyId=...

5. Confirmar que no se amplió acceso al campo proposal_storage_key.
```


## Q2C — Adjudicación con validación superior — 19.0.8.14.0

Gate funcional confirmado:

```text
[x] un solo Validador por Requisición
[x] rol: Validador de adjudicación CUN
[x] Cotizador elige el Validador entre usuarios de la compañía con ese rol
[x] solo proveedor con propuesta recibida/PDF válido puede proponerse
[x] propuesta debe haberse recibido dentro de la fecha límite
[x] justificación de selección obligatoria
[x] Cotizador captura datos económicos desde el PDF ganador
[x] estándar Odoo para impuestos: account.tax de compra
[x] total adjudicado no puede superar presupuesto aprobado
[x] Validador aprueba o devuelve al Cotizador
[x] devolución requiere motivo y NO rechaza la Requisición
[x] único ganador
[x] no se envían correos a proveedores no seleccionados
[x] candidato externo ganador debe registrarse como proveedor CUN
[x] proveedor CUN aprobado queda Lista para compra
[x] aprobación posterior del onboarding libera automáticamente la Requisición
```

Flujo:

```text
Gestión de cotización
→ Cotizador revisa PDFs
→ Proveedor propuesto
→ Justificación
→ Precio unitario + impuestos por línea
→ Total adjudicado <= presupuesto
→ Seleccionar Validador
→ Enviar a validación
→ Validador:
   ├─ Devolver al Cotizador → Corrección requerida → reenvío
   └─ Aprobar adjudicación
        ├─ proveedor CUN aprobado → Lista para compra
        └─ candidato externo → Pendiente de registro de proveedor
                              → correo /proveedores/registro
                              → onboarding
                              → aprobación proveedor
                              → Lista para compra
```

Seguridad:

```text
Cotizador:
- puede modificar exclusivamente precio/impuestos de adjudicación en sus líneas;
- no obtiene permisos generales para editar la Requisición.

Validador:
- solo ve Requisiciones donde está seleccionado;
- ve propuesta PDF, datos económicos y justificación;
- no modifica la cotización;
- puede Aprobar o Devolver.

S3:
- el Validador abre PDF por acción funcional;
- storage_key/bucket siguen restringidos.
```

Esta versión NO genera todavía la RFQ. La próxima fase parte del estado:

```text
Lista para compra
```


## Hotfix UX 19.0.8.14.1 — transición formal a adjudicación

Ajustes solicitados tras prueba visual de v103:

```text
[x] Estado de adjudicación deja de mostrarse como campo aislado.
[x] Adjudicación entra al Estado de compras principal.
[x] Se elimina el botón duplicado "Ver PDF propuesto".
[x] PDF se consulta únicamente en Proveedores / candidatos.
[x] Se agrega transición explícita:
    Gestión de cotización
    → Cerrar recepción y preparar adjudicación
    → Preparación de adjudicación
    → Enviar a validación
    → Validación de adjudicación
[x] La preparación de adjudicación no aparece mientras la recepción sigue activa.
[x] Al cerrar recepción, Portal/candidato ya no puede cargar/reemplazar PDF.
[x] Reabrir recepción aparece en Preparación, antes de enviar a validación.
[x] Reabrir limpia selección/precios preliminares para forzar nueva revisión.
[x] Validador queda mejor ubicado junto a la selección del proveedor.
[x] Explicaciones de cada fase ampliadas.
```

Estados visibles de compras:

```text
Pendiente de asignación
→ Gestión de cotización
→ Preparación de adjudicación
→ Validación de adjudicación
→ Pendiente de registro de proveedor / Lista para compra
→ RFQ generada
→ Orden de compra confirmada
```

El campo técnico `cun_adjudication_state` se mantiene para lógica, pero ya no
se presenta al usuario como un segundo estado paralelo.


## Hotfix 19.0.8.14.2 — continuidad candidato ganador → proveedor CUN

Ajustes validados funcionalmente como necesarios:

```text
[x] botones de cotización/adjudicación recargan la vista tras cambiar estado
[x] candidato externo usa el mismo validador de NIT del registro de proveedores
[x] NIT sin dígito de verificación queda rechazado
[x] correo de registro del ganador usa enlace seguro precargado
[x] registro adjudicado precarga razón social, NIT, correo y teléfono
[x] NIT y correo de identidad se protegen durante el registro adjudicado
[x] NIT es la identidad principal para liberar la Requisición
[x] botón manual "Verificar registro del ganador"
```

### Regla NIT

```text
Formato obligatorio: 9-10 dígitos base + "-" + DV
Ejemplo: 213123432-1

NO permitido:
213123432
1026295690
```

El sistema valida además que el DV sea matemáticamente correcto según Colombia.

### Continuidad del ganador externo

```text
Adjudicación aprobada
→ se genera token seguro nuevo
→ correo al ganador
→ /proveedores/registro?adjudicacion=<token>
→ Persona jurídica + NIT precargados
→ Razón social/correo/teléfono precargados
→ NIT/correo protegidos
→ solicitud CUN-PROV...
→ aprobación
→ match por NIT
→ Requisición = Lista para compra
```

El token de registro reemplaza el token anterior de cotización, cerrando el
acceso anterior después de la adjudicación.

### Diagnóstico de registros previos

Si una Requisición quedó en `Pendiente de registro de proveedor`, el Cotizador
puede pulsar:

```text
Verificar registro del ganador
```

Si no existe coincidencia, Odoo muestra el NIT esperado. Nunca vincula un
proveedor con NIT distinto.


## Hotfix 19.0.8.14.3 — sincronización simbiótica Proveedores CUN ↔ Odoo

Incidencia:
una Solicitud de proveedor CUN aprobada podía editarse en datos básicos sin
reflejar esos cambios en `res.partner`. Esto generaba dos versiones distintas
del mismo proveedor.

Corrección:

```text
Solicitud de proveedor CUN aprobada
        ↕
Proveedor estándar Odoo (res.partner)
```

Datos básicos sincronizados en ambos sentidos:

```text
Nombre / razón social
Correo
Teléfono
Dirección
Complemento
Código postal
País
Departamento
Ciudad
Sector económico CUN
```

Cada sincronización genera traza en:

```text
- chatter de CUN-PROV-xxxxx
- chatter del proveedor res.partner
```

La relación queda reforzada con `approved_partner_id`, manteniendo fallback por
NIT/documento para registros históricos.

La identidad legal queda inmutable después de aprobar:

```text
Tipo de identificación
NIT/documento
Tipo de persona
Compañía
```

Categorías, tributaria, banco y documentos continúan gobernados por
`Solicitudes de cambio`, que ya actualizan ambas caras y generan trazabilidad.

Se agrega botón de recuperación para registros existentes:

```text
Sincronizar con proveedor Odoo
```

Esto permite corregir, por ejemplo, una solicitud aprobada que ya fue editada
antes de instalar este hotfix.


## Hotfix UX 19.0.8.14.4 — alineación de Validador y control

Se corrige la desalineación visual detectada en Preparación de adjudicación.

Antes, un bloque de texto libre estaba dentro del `group` estándar de Odoo y
rompía la cuadrícula etiqueta/valor. Desde esta versión la columna queda:

```text
VALIDADOR Y CONTROL

Validador de adjudicación   [usuario seleccionado]
Presupuesto aprobado        $ ...
Total adjudicado            $ ...
```

La explicación del rol se muestra en un panel de ancho completo encima de
Proveedor propuesto / Validador y control, sin alterar la cuadrícula del
formulario.


## Hotfix UX 19.0.8.14.5 — ayuda contextual sin alterar registro

Se restaura el diseño original del formulario público de proveedores.

```text
Número de documento *  ?
[ Ingresa tu número de documento ]
```

El `?` muestra ayuda únicamente al pasar el mouse o recibir foco:

```text
Si selecciona NIT, debe incluir el dígito de verificación
separado por guion. Ejemplo: 213123432-1.
```

La validación funcional de DV obligatorio permanece intacta.


## 19.0.8.15.0 — rechazo del proveedor ganador durante onboarding

Gate funcional confirmado:

```text
Adjudicación aprobada
→ Pendiente de registro de proveedor
→ CUN-PROV-xxxxx
→ si se APRUEBA:
     Lista para compra
→ si se RECHAZA:
     Preparación de adjudicación
```

Cuando el onboarding del ganador es rechazado:

```text
[x] NO se cancela la Requisición.
[x] NO se genera RFQ.
[x] NO se elimina ningún PDF.
[x] Se invalida el token de onboarding rechazado.
[x] Propuestas Ganadora / No seleccionadas vuelven a Propuesta recibida
    si conservan PDF, para permitir una nueva adjudicación.
[x] Se limpia la decisión comercial vigente:
    proveedor propuesto, justificación, Validador, precios e impuestos.
[x] Estado de compras vuelve a Preparación de adjudicación.
[x] Chatter registra solicitud CUN-PROV, NIT y motivo del rechazo.
[x] Se crea actividad al Cotizador.
[x] Puede escogerse otro proveedor o el mismo.
[x] Incluso si se escoge el mismo, debe pasar nuevamente por Validador.
```

Los nuevos onboardings originados por adjudicación guardan relación explícita:

```text
CUN-PROV-xxxxx
→ cun_adjudication_request_id
→ CPE000xx

CUN-PROV-xxxxx
→ cun_adjudication_invitation_id
→ candidato/propuesta origen
```

Para registros históricos sin esta relación, se mantiene fallback seguro por NIT.

## 19.0.8.18.3 - comparador PDF sin dependencia de códigos internos Odoo

Corrección funcional del comparador de precios:

```text
Proveedor recibe descripción comercial del bien/servicio
→ proveedor entrega su PDF en su propio formato
→ el PDF NO necesita incluir default_code / referencia interna de Odoo
→ Odoo normaliza la descripción del ítem
→ compara por nombre/descripción comercial
→ extrae precio unitario + IVA + total
→ Cotizador revisa y selecciona el proveedor a precargar
```

Reglas:

- `product.product.default_code` es una referencia interna de cada base Odoo; no es global.
- Valores como `DESK0005`, `DESK0006` o `E-COM08` son ejemplos internos y no deben exigirse al proveedor.
- En correos, portal de cotización y comparador se usa la descripción destinada al proveedor sin el prefijo `[default_code]`.
- El comparador no utiliza el código interno como requisito ni como clave principal de emparejamiento.
- La asociación se realiza por descripción/nombre normalizado y similitud de términos significativos.
- Si la descripción del PDF no puede asociarse con suficiente confianza, el ítem queda como `No detectado` y requiere revisión manual.
- El comparador sigue siendo asistido: nunca aprueba ni adjudica automáticamente.
- El Cotizador puede corregir precio e impuestos antes de enviar a validación.

Prueba recomendada:

1. Crear una CPE con tres productos y presupuesto aprobado válido.
2. Enviar invitaciones sin exponer referencias internas de Odoo al proveedor.
3. Cargar propuestas PDF que contengan únicamente nombres/descripciones comerciales.
4. Cerrar recepción y abrir `Comparación de precios`.
5. Confirmar extracción de precio unitario, IVA y total por proveedor.
6. Seleccionar un proveedor y verificar la precarga de la adjudicación.
7. Confirmar que ningún PDF necesita conocer el `default_code` interno de Odoo.

## Hotfix 19.0.8.19.2 — aislamiento del Solicitante restaurado

```text
[x] Solicitante crea/radica CPE sin leer cun_quotation_vendor_ids
[x] no se amplían ACL de cun.requisition.quotation.vendor al Solicitante
[x] Cotización sigue disponible solo para roles autorizados de Compras
[x] se elimina groups del campo One2many que provocaba AccessError técnico
[x] validaciones funcionales siguen usando mensajes de negocio
```

