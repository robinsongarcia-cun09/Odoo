# CUN Provider Management

## Objetivo

Núcleo backend de la Fase 1 para registrar y revisar solicitudes de proveedores de la Corporación Unificada Nacional de Educación Superior - CUN.

## Arquitectura actual

El módulo usa `cun.erp.provider.application` como solicitud previa. `res.partner` continúa siendo el maestro definitivo, pero Fase 1 no crea ni actualiza proveedores al aprobar. No hay portal, clientes HTTP, cron, S3 ni servicios de integración.

## Workflow

Las transiciones habilitadas son `draft -> sent`, `sent -> under_review` y `under_review -> rejected`. Existen los estados `approved` y `sync_error` para fases posteriores, pero no tienen botones ni transiciones habilitadas. El rechazo exige motivo y queda cerrado.

## Modelos

- `cun.erp.provider.application`: identificación, datos básicos, dirección, compañía, sector, categorías, auditoría y estado de notificación.
- `cun.erp.economic.sector`: catálogo CUN S1 a S4.
- `res.partner`: campos técnicos de coexistencia con Portal Financiero.
- `res.partner.category`: metadatos CUN para categorías reutilizadas.

## Datos y categorías

Se cargan los sectores S1, S2, S3 y S4 con sus actividades. Se reutiliza `res.partner.category` y se cargan TEC, EDU, INF, OFI, SER y SAL mediante XML IDs idempotentes. No se crean subcategorías.

## Duplicados

Las solicitudes activas (`draft`, `sent`, `under_review`, `approved`, `sync_error`) con el mismo tipo de identificación, documento normalizado y país bloquean duplicados. Una solicitud `rejected` no bloquea una nueva. Un `res.partner` existente por sí solo tampoco bloquea una solicitud.

## Seguridad

El grupo `Aprobador de proveedores` tiene acceso funcional a la aplicación, solicitudes, sectores y categorías. No existe permiso de aprobación porque esa transición pertenece a fases posteriores. Los administradores técnicos conservan el bypass administrativo estándar de Odoo.

## Correo de rechazo

La plantilla usa identidad de compañía, asunto dinámico, logo local del módulo y el footer CUN definido. El rechazo se conserva aunque SMTP falle: el error se guarda en la solicitud y el botón de reintento vuelve a enviar la notificación sin modificar el estado.

## Pendiente fuera de Fase 1

No están implementados: aprobación, creación automática de `res.partner`, datos tributarios completos, información bancaria, documentos S3, API Portal Financiero, sincronización, logs REST, portal público, portal privado y migración masiva.

## Fase 3 — Documentos + S3

- RUT actualizado, Documento de identidad y Referencia bancaria son obligatorios.
- Solo PDF.
- Referencia bancaria: fecha de expedición obligatoria, máximo 30 días.
- Los binarios se cargan mediante wizard temporal y se envían a S3.
- Odoo conserva únicamente metadata/referencia del archivo.
- La aprobación sigue bloqueada.

### Contrato S3 confirmado

Upload:

```text
POST /api/v1/s3/upload
multipart/form-data:
- customName
- file
```

Respuesta:

```json
{
  "message": "Archivo subido correctamente",
  "fileName": "PRUEBA_20260820_212437.PDF",
  "bucket": "cun-experience"
}
```

`fileName` es la clave real que debe guardarse para posteriores descargas.

Download:

```text
GET /api/v1/s3/download?key=<fileName>&expiresIn=360
```

La respuesta devuelve una URL prefirmada temporal que Odoo abre en otra pestaña.

## Fase 4 — Hotfix schema-safe

Versión 19.0.4.0.1.

Esta revisión evita que el código de Fase 4 rompa el webclient si se copia el módulo
antes de ejecutar un upgrade de esquema. No introduce nuevas columnas persistentes
en modelos globales como `res.partner`.

La aprobación usa:
- `vat` para reutilizar/crear proveedor;
- campos CUN ya existentes de Fases 1-3;
- `cun_financial_portal_source_data` para snapshot tributario/bancario/documental;
- `res.partner.bank` estándar;
- Portal estándar de Odoo;
- chatter para trazabilidad de aprobación/errores.

### Fase 4 — Validación CC/NIT

Versión 19.0.4.0.2.

Antes de Enviar y antes de Aprobar:
- NIT requiere Persona jurídica.
- NIT valida formato y dígito de verificación.
- Si el NIT base llega sin DV (9-10 dígitos), se calcula y normaliza.
- Cédula de ciudadanía valida formato numérico.
- Los errores funcionales de identificación no se convierten en fallos técnicos de sincronización.

## Fase 5A — Registro público CUN

Versión 19.0.5.0.0.

- `/proveedores/registro`
- link desde `/web/login`
- validación pública CC/NIT
- creación inmediata de Borrador
- reemplazo de borrador público abandonado
- no se reanuda un registro desde la pantalla inicial
- el formulario interno y `Enviar solicitud` conservan sus validaciones

### Hotfix 19.0.5.0.1

Corrige únicamente la herencia QWeb del login de Odoo 19. El enlace
`¿Quieres registrarte como proveedor? Regístrate aquí` se inserta antes de
`oe_structure_login_bottom`, evitando depender del atributo dinámico
`t-attf-class` del formulario de acceso.

## Fase 5B — Datos básicos

Versión 19.0.5.1.0.

Flujo actual:
`/proveedores/registro`
→ Validación
→ crea Borrador
→ `/proveedores/registro/datos-basicos`
→ guarda información básica.

El siguiente bloque será Categorías. Website continúa siendo opcional.

### Hotfix 19.0.5.1.1 — Website

Las rutas públicas del registro se ejecutan ahora con `website=True`. Cuando
Website está instalado esto inicializa correctamente el contexto Website antes
de renderizar las plantillas frontend. El módulo `website` continúa sin ser una
dependencia obligatoria del módulo CUN.

## Fase 5 — Wizard público completo sin Borrador en BD

Versión 19.0.5.2.0.

El registro público ahora mantiene los pasos 1-5 únicamente en sesión HTTP.
No crea `cun.erp.provider.application` hasta el paso final Documentos.

Flujo:
Validación → Datos básicos → Categorías → Tributaria → Bancaria → Documentos
→ Enviar solicitud → crear solicitud + documentos → estado Enviada.

El proveedor operativo y el usuario Portal continúan dependiendo de la aprobación
interna de Fase 4.

### 19.0.5.2.1 — Schema-safe

Mantiene los campos básicos sin `required=True` a nivel ORM para que el upgrade
no intente aplicar restricciones NOT NULL sobre datos históricos de pruebas.
La obligatoriedad continúa controlada por UI y validación funcional.

### 19.0.5.2.2 — Session API hotfix

Corrige el error `AttributeError: 'Session' object has no attribute 'modified'`.
Odoo persiste las mutaciones de `request.session` directamente, por lo que el
wizard ya no intenta usar el atributo `modified`.

## 19.0.5.3.0 — Cierre de registro público

- séptimo paso Finalización del registro;
- aceptación de política CUN;
- 24-48 horas hábiles;
- email duplicado en solicitudes activas/proveedor aprobado;
- documentos temporales S3 con ver/eliminar/reemplazar;
- DELETE `/api/v1/s3/delete`;
- la solicitud solo se crea al pulsar `Enviar solicitud de registro`;
- confirmación segura: no se envían contraseñas por correo.

### 19.0.5.3.1 — UX Documentos

El paso Documentos adopta una interacción de un solo clic: el botón de carga
abre el selector de PDF y, al elegir el archivo, se sube automáticamente.
La pantalla usa filas similares al Portal Financiero anterior y mantiene
Ver/Eliminar/Reemplazar.

### 19.0.5.3.2 — Hotfix continuar desde Documentos

Corrige el desajuste entre `documents_ready` (controller) y
`documents_complete` (QWeb). Con los tres documentos realmente cargados en S3
y la fecha de referencia bancaria presente, el botón
`Siguiente: Finalización` queda habilitado.

## Portal proveedor — Mi cuenta

Versión 19.0.6.0.0.

Se extiende `/my/account` estándar de Odoo:
- Sector económico CUN editable;
- Ciudad desde `res.city` para proveedores colombianos;
- identificación bloqueada;
- trazabilidad de cambios en chatter del contacto;
- NIT siempre se materializa como Empresa al aprobar.

### 19.0.6.0.1 — Hotfix /my/account

Corrige el error de campos obligatorios al guardar Mi cuenta. Los campos de
identificación continúan bloqueados: antes de llamar al controlador estándar,
el módulo fuerza en el POST el VAT y el tipo de identificación actuales del
contacto, en vez de eliminarlos.

### 19.0.6.0.2 — Hotfix interacción estándar `/my/account`

Corrige la pantalla JSON posterior a Guardar. El selector CUN de `res.city`
ya no elimina el input estándar `city` de Odoo; lo mantiene oculto y
sincronizado para que la interacción estándar `portal.customer_address`
pueda interceptar el guardado y ejecutar el redirect de `/my/address/submit`.

### 19.0.6.0.3 — Ciudad + email en `/my/account`

- Corrige el error nativo `city is not focusable`.
- El campo estándar `city` permanece focusable fuera de pantalla y sincronizado
  con el selector CUN `res.city`.
- El correo del proveedor queda bloqueado en UI y backend.
- Identificación sigue bloqueada.

## Portal proveedor — Dashboard + Perfil

Versión 19.0.6.1.0.

- Mantiene `/my` estándar de Odoo y agrega resumen CUN.
- Agrega `/my/proveedor`.
- Perfil de solo lectura para categorías, tributaria, bancaria y documentos.
- Datos básicos continúan editándose en `/my/account`.
- Tarjetas financieras provisionales visibles en cero.
- No se implementa aún el workflow de solicitud de cambios controlados.

### 19.0.6.1.1 — Acceso exclusivo proveedor CUN

El dashboard especializado y `/my/proveedor` solo están disponibles para un
usuario `base.group_portal` cuyo `res.partner` esté vinculado mediante
`partner_id` a una solicitud CUN en estado `approved`.

Clientes Portal y proveedores Odoo ajenos al onboarding CUN conservan
exclusivamente el Portal estándar.

### 19.0.6.1.2 — Fix crítico acceso Portal

Corrige el 500 introducido en 19.0.6.1.1 por una búsqueda sobre el campo
inexistente `cun.erp.provider.application.partner_id`.

El control de acceso sigue siendo exclusivo para proveedor CUN aprobado,
pero sin cambios de esquema: se valida solicitud `approved` por VAT + email,
más `supplier_rank`.

## Solicitudes de modificación del perfil

Versión 19.0.6.2.0.

- CUN-CAMB-00001...
- varios bloques por solicitud;
- una activa por proveedor;
- aprobador actual de proveedores;
- email + actividad;
- rechazo con motivo;
- aprobación automática y trazabilidad en `res.partner`;
- documentos pendientes S3 con reemplazo solo al aprobar;
- historial visible en `/my/proveedor`.

### 19.0.6.2.1 — Hotfix solicitudes de cambio

- Detecta automáticamente qué bloques cambiaron.
- No se pierden Categorías/Tributaria/Bancaria por olvidar marcar el checkbox.
- Refuerza permisos internos al aplicar cambios aprobados.
- Si la aprobación falla, el mensaje identifica el bloque exacto.

### 19.0.6.2.2 — Hotfix aprobación CUN-CAMB

Corrige `KeyError: 'complete_name'` al pulsar `Aprobar y aplicar`.
La traza de categorías ahora genera `Categoría padre / Subcategoría`
sin depender de un campo inexistente en `res.partner.category`.


## Migración Excel/XML — 19.0.7.0.0

Menú `Proveedores CUN → Migraciones` con flujo `Validar / Simular → Importar válidos`.
Solo migra estado ACTIVO. Los históricos quedan como proveedores CUN aprobados con trazabilidad de lote.
Soporta plantilla XLSX de 4 hojas y XML validado contra XSD. Documentos continúan en S3.
Los usuarios Portal se crean sin correo de invitación; el acceso inicial/recuperación usa el restablecimiento estándar de Odoo.

### 19.0.7.0.1 — Recovery de migración

Corrige el fallo de arranque del addon al cargar Odoo 19.
El XSD se resuelve ahora mediante `odoo.tools.file_path`.
Este release es deliberadamente un hotfix de recuperación: no añade nuevas
reglas de migración.


## Regla de arquitectura del proyecto

Este proyecto se mantiene como **un único addon Odoo**:

```text
cun_erp_provider_management
```

Portal, migración, solicitudes de cambio, futuras adaptaciones de Aprobaciones/Compras y documentación permanecen dentro del mismo addon. La organización se realiza por carpetas y responsabilidades internas, no mediante addons dependientes adicionales.

## Documentación consolidada

La documentación viva del proyecto está incluida dentro de `docs/`:

- `docs/DOCUMENTACION_FUNCIONAL_TECNICA.md`
- `docs/ARQUITECTURA_Y_DECISIONES.md`
- `docs/MIGRACION_PROVEEDORES.md`
- `docs/PLAN_PRUEBAS_Y_EVIDENCIAS.md`
- `docs/INCIDENCIAS_Y_SOLUCIONES.md`
- `docs/ROADMAP_APROBACIONES_COMPRAS_PAGO.md`
- `docs/DOCUMENTACION_FUNCIONAL_TECNICA_PROVEEDORES_CUN_ODOO19.docx`
- `docs/sql/sql_preflight_demo_compras_cun.sql`
- `docs/evidencias/`

La documentación debe actualizarse junto con cada fase funcional.

### 19.0.7.0.3 — Hotfix migración de proveedor existente

La migración ya no depende del email para localizar una solicitud CUN aprobada
existente. Reutiliza la identidad funcional:

`tipo de identificación + VAT + país`.

Esto evita intentar crear una segunda solicitud activa para un proveedor
histórico ya aprobado.

### 19.0.7.0.4 — Unicidad de correo de proveedor

La migración aplica la regla CUN `un proveedor = un correo único`.
También valida `portal_login` y usuarios Odoo, tanto en Simular como al
Importar. La regla es funcional del proyecto CUN y no impone una restricción
SQL global sobre todos los contactos estándar de Odoo.


### 19.0.7.0.5 — Sincronización documental de Migración XLSX

Evidencia manual del lote `MIG-CUN-00002` después de instalar el control de
unicidad de correo (`19.0.7.0.4`):

```text
Estado: Validado
Total: 2
Válidos: 1
Advertencias: 1
Errores: 0
Omitidos: 0
```

Resultado actual de simulación:

```text
PF-000001
→ Acción: Actualizar
→ Resultado: Válido
→ Ya existe por la primera importación exitosa.

PF-000002
→ Acción: Actualizar
→ Resultado: Advertencia
→ Documentación histórica incompleta:
   bank_reference, identity, rut
```

La revalidación no detectó conflicto de correo/login en ninguno de los dos
registros, por lo que los correos de la plantilla no están chocando con otro
proveedor/usuario según las reglas actuales.

Historial visible en chatter del lote:

```text
Primera ejecución:
→ Importación parcial
→ Importados: 1
→ Errores: 1

Después de hotfix:
→ Revalidado
→ Válidos: 1
→ Advertencias: 1
→ Errores: 0
```

La siguiente prueba obligatoria es volver a ejecutar `Importar válidos` y
verificar que:

```text
PF-000001 → se reutilice/actualice de forma idempotente
PF-000002 → se actualice aunque conserve advertencia documental
```

No pasar todavía a XML hasta cerrar esta prueba XLSX.


### 19.0.7.0.6 — Cierre funcional de prueba XLSX

Evidencia manual del lote `MIG-CUN-00002`:

```text
Estado final: Importado
Importados: 0
Actualizados: 2
Errores: 0
Omitidos: 0
```

Resultado por proveedor:

```text
PF-000001
→ Actualizar
→ Actualizado
→ Proveedor existente actualizado correctamente.

PF-000002
→ Actualizar
→ Actualizado
→ Proveedor existente actualizado correctamente.
→ Conserva advertencia no bloqueante por documentos históricos faltantes:
   bank_reference, identity, rut
```

La prueba demuestra idempotencia:

- `PF-000001`, creado en una ejecución anterior, no se duplicó;
- la reejecución lo detectó y actualizó;
- `PF-000002` reutilizó proveedor/solicitud existentes;
- no hubo conflictos de correo/login;
- el lote terminó sin errores.

Evidencia:

`docs/evidencias/2026-08-24_migracion_xlsx_importada_mig-cun-00002.png`

Con esto queda cerrada la prueba funcional XLSX y se habilita la prueba XML/XSD.


### 19.0.7.0.7 — Validación XML/XSD completada

Evidencia manual del lote `MIG-CUN-00003`:

```text
Formato: XML (.xml)
Estado: Validado
Total: 2
Válidos: 1
Advertencias: 1
Errores: 0
Omitidos: 0
```

Resultado por proveedor:

```text
PF-000001
→ ACTIVO
→ Actualizar
→ Válido
→ Listo para actualizar proveedor

PF-000002
→ ACTIVO
→ Actualizar
→ Advertencia
→ Migración incompleta:
   bank_reference, identity, rut
```

La prueba confirma que:

- el XML se carga correctamente;
- el XML cumple el XSD;
- la misma lógica de negocio usada por XLSX se reutiliza para XML;
- detecta proveedores existentes sin duplicarlos;
- mantiene advertencias documentales no bloqueantes;
- la simulación no modifica proveedores;
- no existen errores estructurales del XML/XSD.

Evidencia:

`docs/evidencias/2026-08-24_migracion_xml_validada_mig-cun-00003.png`

Siguiente prueba: ejecutar `Importar válidos` sobre `MIG-CUN-00003`.


### 19.0.7.0.8 — Cierre funcional de Migración XML/XSD

Evidencia manual del lote `MIG-CUN-00003`:

```text
Estado final: Importado
Formato: XML (.xml)
Importados: 0
Actualizados: 2
Errores: 0
Omitidos: 0
```

Resultado por proveedor:

```text
PF-000001
→ Actualizar
→ Actualizado
→ Proveedor existente actualizado correctamente.

PF-000002
→ Actualizar
→ Actualizado
→ Proveedor existente actualizado correctamente.
→ Conserva advertencia histórica por documentos faltantes:
   bank_reference, identity, rut
```

La prueba XML confirma:

- validación XSD correcta;
- misma lógica de negocio que XLSX;
- actualización idempotente;
- reutilización de proveedor/solicitud;
- control de correo/login;
- advertencias no bloqueantes;
- cero errores finales.

Evidencia:

`docs/evidencias/2026-08-24_migracion_xml_importada_mig-cun-00003.png`

Con esto queda cerrada funcionalmente la fase de Migración XLSX + XML.


### 19.0.7.0.9 — Gate Catálogo + Aprobaciones CUN (parcialmente cerrado)

Decisiones confirmadas antes de desarrollar:

```text
1. Catálogo:
   [x] usar product.template estándar
   [x] extenderlo con clasificación/subcategoría CUN

2. Elegibilidad de proveedor:
   [x] inicialmente por subcategorías CUN aprobadas
   [x] product.supplierinfo queda como complemento futuro

3. Aprobaciones:
   [?] pendiente aclarar si se desea una categoría CUN aparte dentro de
       Aprobaciones o una sección visual separada dentro de la categoría actual

4. Líneas:
   [x] una solicitud puede contener varios bienes/servicios

5. Proveedor:
   [x] el requerimiento nace sin proveedor
   [x] Compras selecciona proveedor(es) después de aprobación

6. Varios proveedores:
   [x] se puede cotizar con varios proveedores elegibles
   [x] cada proveedor tendrá su RFQ estándar

7. Aprobadores:
   [x] Colaborador solicitante crea/envía
   [x] Jefe inmediato aprueba
   [x] Vicerrector aprueba

8. Validación técnica:
   [x] solo cuando el requerimiento lo necesite
   [x] se selecciona una o más áreas técnicas
   [x] un representante configurado por cada área seleccionada valida
   [x] se debe construir un escenario de prueba con representantes simulados
```

Diseño propuesto para validación técnica (pendiente cerrar orden exacto):

```text
Solicitante envía
→ Validadores técnicos requeridos (en paralelo)
→ Jefe inmediato
→ Vicerrector
→ Requerimiento aprobado
→ Compras selecciona proveedores elegibles
→ RFQ estándar
```

Áreas iniciales:

```text
Mercadeo
Tecnología
Infraestructura
```

Configuración propuesta:

```text
Área técnica
→ representante/usuario Odoo
→ activo
```

No se desarrolla todavía hasta cerrar:
- punto 3;
- orden exacto de la validación técnica;
- comportamiento cuando un validador técnico rechaza.


### 19.0.7.1.0 — Gate Catálogo + Aprobaciones CUN cerrado

Decisiones finales:

```text
[x] Crear categoría propia dentro del módulo estándar Aprobaciones:
    "Requerimiento de bienes y servicios CUN"

[x] No crear otro addon ni otra aplicación paralela.

[x] La categoría mostrará el formulario adaptado del CPE-FO02.

[x] Colaborador solicitante:
    crea y envía.

[x] Validación técnica:
    es condicional.
    Si aplica, se seleccionan una o varias áreas.
    Cada área seleccionada tiene un representante configurado.
    Los representantes validan antes de continuar.

[x] Áreas iniciales:
    Mercadeo
    Tecnología
    Infraestructura

[x] Observación/rechazo técnico:
    NO rechaza definitivamente.
    Devuelve el requerimiento al solicitante para corrección.

[x] Después de corregir:
    el solicitante vuelve a enviar
    y se repite la validación requerida.

[x] Después de validación técnica:
    Jefe inmediato
    → Vicerrector.

[x] Solo con aprobación completa pasa a Compras.

[x] El requerimiento nace sin proveedor.

[x] Compras selecciona uno o varios proveedores elegibles.

[x] Si se seleccionan varios proveedores:
    se genera una RFQ estándar por proveedor.

[x] Catálogo:
    product.template estándar + clasificación CUN.

[x] Proveedor elegible:
    inicialmente por subcategorías CUN aprobadas.
```

Flujo acordado:

```text
Solicitante crea
→ Envía
→ ¿requiere validación técnica?
   ├─ No
   │  → Jefe inmediato
   │  → Vicerrector
   │
   └─ Sí
      → áreas técnicas seleccionadas
      → representantes validan en paralelo
      → si alguno observa:
         Corrección requerida
         → vuelve al solicitante
         → corrige
         → reenvía
      → todos conformes
      → Jefe inmediato
      → Vicerrector
→ Aprobado
→ Compras
→ proveedores elegibles
→ RFQ estándar por proveedor
→ Orden de compra
```

Antes de desarrollar se ejecutará:

`docs/sql/sql_preflight_aprobaciones_cpefo02.sql`

para levantar la estructura REAL de Aprobaciones, productos, usuarios, jerarquía,
analítica/CeCo, impuestos y Compras del entorno.


### 19.0.7.1.1 — Pre-flight Aprobaciones simplificado

Los resultados reales permiten reducir el diagnóstico a dos consultas.

Hallazgo: `approval_category` 9 usa `approval_type=purchase`; `approval_product_line` ya posee `seller_id` y `purchase_order_line_id`. Por tanto, no se desarrollará generación paralela de RFQ antes de comprobar `APPR00003`.

SQL: `docs/sql/sql_preflight_minimo_aprobaciones_rfq.sql`.


### 19.0.7.1.2 — Pre-flight Aprobaciones -> RFQ cerrado

Caso real `APPR00003` confirmado:

```text
approval.request id=5
→ approval.product.line id=2
→ purchase.order.line id=27
→ purchase.order id=6 / P00006
→ state=draft
→ proveedor=Wood Corner
→ total=1550.20
```

Conclusión:

```text
[x] Odoo Aprobaciones ya genera/enlaza RFQ estándar
[x] no crear generador paralelo
[x] reutilizar purchase.order estándar
```

Aprobadores del caso:

```text
REQUEST
sequence=10
required=false
usuario=Empleado Horario Flexible - Prueb
status=approved
```

La categoría 9 no devolvió aprobadores fijos en
`approval_category_approver`, por lo que la lógica CUN de:

```text
Validadores técnicos
→ Jefe inmediato
→ Vicerrector
```

se resolverá explícitamente en nuestra categoría CUN.

Advertencia técnica:

`seller_id` no debe tratarse como `res.partner.id`; el join SQL de diagnóstico
mostró `Public user` mientras la RFQ real usa `Wood Corner`.


### 19.0.7.1.3 — Configuración organizacional sin usuarios quemados

Decisión definitiva:

```text
NO usar:
- user_id fijo
- email fijo
- nombre fijo
- IDs quemados en Python/XML
```

Los responsables se almacenan como configuración en base de datos y se
administran desde:

```text
Proveedores CUN
→ Configuración
→ Organización CUN
   → Vicerrectorías
   → Áreas técnicas
```

Vicerrectoría:

```text
Código
Nombre
Responsable (res.users)
Compañía
Activo
```

Área técnica:

```text
Código
Nombre
Representante (res.users)
Compañía
Activo
```

Jefe inmediato:

```text
hr.employee.parent_id
→ jefe.user_id
```

Vicerrectoría del solicitante:

```text
hr.employee.cun_vicerrectory_id
→ responsable de Vicerrectoría
```

Los grupos `Vicerrector CUN` y `Validador técnico CUN` controlan permisos;
la identidad del responsable se obtiene de los registros configurables.

Datos de simulación:

```text
NO se empaquetan como usuarios fijos del módulo.
Se crean únicamente en la base local por ORM/UI.
Producción usa los mismos modelos/pantallas con personas reales.
```


### 19.0.7.1.4 — Corrección: jerarquía HR 100% estándar

Se DESCARTA la rama experimental `19.0.8.0.0` / v46 para esta función.

No instalar v46.

La jerarquía organizacional CUN se modela exclusivamente con:

```text
hr.department.parent_id
hr.department.manager_id
hr.employee.parent_id
hr.job
```

No se añaden campos CUN a Empleados/Departamentos para representar
Presidencia/Vicepresidencia.

SQL de simulación:

`docs/sql/sql_jerarquia_hr_estandar_cun_demo.sql`

La producción administrará Presidente, Vicepresidentes, Direcciones y
responsables desde las pantallas estándar del módulo Empleados.


### 19.0.7.1.5 — SQL HR demo V2

Corrección del error:

```text
hr_job.alias_id NOT NULL
```

Causa:

```text
hr_recruitment
→ hr.job hereda mail.alias.mixin
→ alias_id obligatorio
```

Decisión:

```text
NO crear hr_job por SQL para esta simulación.
```

La jerarquía usa exclusivamente estándar Odoo:

```text
hr.department
hr.employee
hr.version.job_title
resource.resource
res.users
res.partner
```

Nuevo SQL:

`docs/sql/sql_jerarquia_hr_estandar_cun_demo_v2.sql`

El script crea por SQL:

```text
[x] departamentos
[x] usuarios internos demo
[x] recursos
[x] empleados
[x] versiones Odoo 19
[x] jefes
[x] gerentes de departamento
[x] jerarquía completa
```

Password común de prueba:

`Cun12345`

Reiniciar Odoo después del SQL para cifrar automáticamente las contraseñas.


### 19.0.7.1.6 — Alcance de Codex y continuidad del proyecto

Decisión de trabajo:

```text
ChatGPT:
→ mantiene cun_erp_provider_management
→ actualiza README
→ actualiza documentación
→ conserva decisiones
→ conserva evidencias
→ prepara entregables del módulo
→ controla el avance por fases

Codex:
→ apoyo puntual para preparar datos en la BASE LOCAL
→ crear/reutilizar usuarios demo
→ crear empleados demo
→ crear jerarquía demo
→ ejecutar/ajustar script ORM local
→ NO reemplaza la gestión del módulo
→ NO define arquitectura productiva por su cuenta
```

La preparación local de Empleados tiene como objetivo habilitar una simulación
completa del flujo:

```text
Presidencia
→ Vicepresidencias
→ Direcciones
→ Solicitante
→ Jefe inmediato
→ Validadores técnicos
→ Vicepresidente
→ Aprobaciones
→ RFQ estándar
```

La lógica productiva continúa diseñada y documentada dentro de este único addon.


### 19.0.7.1.7 — RR. HH. demo local cerrada

La preparación local de RR. HH. fue completada y validada mediante ORM estándar
de Odoo 19.

```text
Base real:
entrepite19_pruebas

Script:
D:\ODOOENTREPITE19\scripts\setup_hr_demo_cun.py
```

Resultados:

```text
[x] 7 departamentos
[x] 8 cargos
[x] 8 usuarios internos
[x] 8 empleados
[x] jerarquía completa
[x] gerentes de departamentos
[x] jefes de empleados
[x] usuarios asociados
[x] 8 autenticaciones OK
[x] segunda ejecución sin duplicados
[x] idempotencia OK
```

Jerarquía:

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

La evidencia visual confirma que Odoo muestra correctamente departamento,
puesto, gerente/jefe y organigrama.

No se modificó código HR, core ni lógica productiva del addon.

Siguiente fase:

```text
Aprobaciones CUN / CPE-FO02
```


### 19.0.8.0.0 — Aprobaciones CUN / CPE-FO02 (implementación inicial)

Gate funcional cerrado:

```text
[x] Vicepresidente derivado de la jerarquía estándar de Departamentos
[x] Validadores técnicos = Gerentes de los departamentos seleccionados
[x] CeCo = account.analytic.account
[x] Presidente fuera del workflow CPE-FO02
```

Se añade una categoría dentro del módulo estándar Aprobaciones:

```text
Requerimiento de bienes y servicios CUN
approval_type = purchase
```

La solicitud sigue usando:

```text
approval.request
approval.product.line
approval.approver
```

y se extiende únicamente para CPE-FO02.

Workflow:

```text
Solicitante
→ ¿validación técnica?
   ├─ NO → Jefe inmediato
   └─ SÍ → departamentos técnicos seleccionados
            → Gerentes validan en paralelo
            → si alguno solicita corrección:
                 request_status vuelve a new
                 solicitante corrige
                 vuelve a enviar
            → todos conformes
→ Jefe inmediato
→ Vicepresidente
→ Aprobado estándar
→ Compras/RFQ estándar
```

Resolución jerárquica:

```text
Jefe:
hr.employee.parent_id

Vicepresidencia:
departamento inmediatamente debajo del departamento raíz
en la rama organizacional del solicitante

Vicepresidente:
hr.department.manager_id de esa Vicepresidencia
```

No se buscan nombres como `Presidencia`, no se usan IDs y no se queman
usuarios.

Campos CPE-FO02:

```text
Bienes / Servicios
Fecha
Solicitante
Sede / CUNAD
Dirección / Departamento
Vicepresidencia
Teléfono / extensión
Justificación
Validación técnica
Áreas técnicas
Productos/servicios
Unidad
Cantidad
Presupuesto aprobado IVA incluido
Fondo
CeCo / Centro de costo
Función
Rubro
Secuencia
Código presupuestal
Observaciones
Condiciones comerciales especiales
```

El CeCo usa `account.analytic.account`.

Los campos financieros que todavía no tienen catálogo oficial CUN se conservan
como valores controlados por la solicitud y se validan antes de enviar.

Corrección técnica:

```text
Validador técnico
→ Solicitar corrección
→ motivo obligatorio
→ vuelve a estado editable estándar `new`
→ solicitante corrige
→ Submit
→ nueva ruta/intent de validación
```

Importante:

Esta versión pasó validación estática Python/XML. Falta instalación/upgrade y
prueba runtime en `entrepite19_pruebas` antes de cerrar la fase.


### 19.0.8.0.1 — Hotfix Approval Settings + Vicerrectoría

Error runtime recibido:

```text
ValueError:
Wrong value for approval.category.manager_approval: 'no'
```

Causa:

`manager_approval` no usa el mismo vocabulario que los campos
`has_*`. Para el comportamiento requerido por CUN se debe utilizar:

```text
manager_approval = required
```

Esto deja visible y funcional en la pantalla estándar:

```text
Gerente del empleado
→ Aprobador requerido
```

También se mantiene la tabla estándar:

```text
Aprobadores
→ Agregar una línea
→ Usuario
→ Requerido
```

Los aprobadores configurados allí se incorporan al CPE-FO02 como
`Aprobadores adicionales`.

Ruta ajustada:

```text
Validadores técnicos (si aplica, paralelos)
→ Gerente del empleado (obligatorio)
→ Aprobadores adicionales configurados
→ Vicerrector(a)
→ Aprobado
```

Los aprobadores adicionales marcados `Requerido` deben aprobar antes del
Vicerrector. Los no requeridos son opcionales.

Terminología CPE-FO02:

```text
Vicerrectoría
Vicerrector(a)
```

se conserva explícitamente en la solicitud, junto con fechas de aprobación
del jefe y del Vicerrector(a), siguiendo la evidencia del formato CPE-FO02.

No se hardcodean usuarios ni nombres de Vicerrectorías.


### 19.0.8.0.2 — Simplificación definitiva del flujo de aprobadores

Cambio funcional solicitado:

```text
El administrador decide quién aprueba.
```

Se elimina la generación CUN de rutas dinámicas de aprobación.

La categoría utiliza exclusivamente la configuración estándar:

```text
Aprobaciones
→ Configuración
→ Requerimiento de bienes y servicios CUN
→ Aprobadores
→ Agregar una línea
```

El administrador puede:

```text
- escoger usuarios;
- marcar cuáles son requeridos;
- definir la secuencia estándar si desea usarla;
- cambiar aprobadores posteriormente sin código.
```

El CPE-FO02 conserva información organizacional:

```text
Solicitante
Departamento
Jefe/Gerente del empleado
Vicerrectoría
Validación técnica
Áreas técnicas
```

pero esos campos YA NO crean aprobadores automáticamente.

La aprobación completa queda a cargo del comportamiento estándar de Odoo:

```text
approval.category.approver_ids
→ approval.approver
→ request_status
→ integración approvals_purchase
→ RFQ estándar
```

Antes de enviar un CPE-FO02 se valida que la categoría tenga por lo menos un
aprobador configurado.

Se retira de esta fase:

```text
- workflow CUN técnico/manager/vicerrector;
- creación dinámica de approval.approver;
- wizard de corrección técnica;
- estados CUN paralelos.
```

Esto reduce riesgo y mantenimiento para producción.


### 19.0.8.1.0 — Reorganización CPE-FO02 sobre UI estándar

Se descarta el bloque CPE-FO02 separado debajo del formulario.

Decisión:

```text
NO crear una segunda interfaz dentro de approval.request.
Extender exactamente las zonas estándar existentes.
```

Distribución:

```text
ENCABEZADO / SOLICITANTE
→ Bienes / Servicios
→ Fecha estándar
→ Solicitante estándar
→ Empleado solicitante
→ Jefe inmediato
→ Vicerrectoría
→ Sede / CUNAD / CeCo
→ Dirección
→ Teléfono / extensión
→ Requiere validación técnica
→ Áreas técnicas

PESTAÑA PRODUCTOS
→ Productos estándar
→ Descripción estándar
→ Unidad estándar
→ Cantidad estándar
→ Proveedores estándar
→ Presupuesto aprobado incluido IVA
→ Fondo
→ Centro de costo
→ Función
→ Rubro
→ Secuencia
→ Código presupuestal
→ Total presupuesto

PESTAÑA DESCRIPCIÓN
→ Justificación estándar
→ Observaciones del solicitante
→ Condiciones comerciales especiales

PESTAÑA APROBADORES
→ lista estándar approval.approver
→ aprobadores que configure el administrador
→ Jefe inmediato agregado automáticamente, Requerido=True
→ si hay validación técnica:
   Gerente de cada área seleccionada, Requerido=True
```

La selección de áreas técnicas admite una o varias áreas.

No se implementa una secuencia CUN paralela: todos los aprobadores requeridos
se procesan con el estándar de Odoo Approvals.

Corrección:

```text
Rechazar
→ sigue siendo rechazo estándar definitivo.

Devolver para corrección
→ botón CPE específico
→ motivo obligatorio
→ solicitud vuelve a `new`
→ solicitante corrige
→ vuelve a enviar
```

Esto conserva la semántica estándar de `Rechazar` y agrega explícitamente la
acción de corrección sin confundir ambos conceptos.

Datos presupuestales:

Los campos Fondo, Centro de costo, Función, Rubro y Secuencia se mantienen
opcionales porque la evidencia real suministrada contiene esas columnas vacías
en el ejemplo. No se inventan reglas de obligatoriedad no presentes en el
documento.

CeCo usa `account.analytic.account`.

Se incluye especificación:

`docs/DATOS_DEMO_CPEFO02.md`

para crear los datos de simulación local por ORM mediante Codex.


### 19.0.8.1.1 — Hotfix vista Productos Odoo 19

RPC recibido:

```text
El elemento:
 //field[@name='product_line_ids']/list/field[@name='quantity']
no se puede localizar en la vista principal.
```

Causa real:

`approval_request_view_form` sí contiene `product_line_ids`, pero la
arquitectura de la lista mostrada por ese x2many no está embebida como
`<list>...</list>` dentro del `arch` de la vista padre.

Por eso era incorrecto intentar heredar:

```text
product_line_ids/list/field
```

Corrección:

```text
//field[@name='product_line_ids']
→ position="replace"
→ mantener el x2many dentro de la misma pestaña Productos
→ definir allí columnas estándar + columnas CPE-FO02
```

Columnas estándar preservadas:

```text
Productos
Descripción
Unidad de compra
Cantidad
Proveedores
```

Columnas CPE agregadas:

```text
Presupuesto aprobado incluido IVA
Fondo
Centro de costo
Función
Rubro
Secuencia
Código presupuestal
```

También se retiró el XPath que intentaba entrar en la lista interna de
`approver_ids`.

La pestaña Aprobadores queda 100% nativa. Los aprobadores automáticos del CPE
son registros normales `approval.approver`, por lo que deben aparecer allí sin
modificar la lista estándar.


### 19.0.8.1.2 — Hotfix singleton al seleccionar validación técnica

Error runtime:

```text
ValueError:
Expected singleton:
approval.approver(<NewId ...>, <NewId ...>)
```

El traceback ocurre dentro del estándar Odoo:

```text
approval.request._compute_user_status
→ approver_ids.filtered(user == env.user).status
```

Causa:

El onchange CPE estaba creando líneas `approval.approver` temporales (`NewId`)
mientras el formulario todavía estaba en edición. Si un mismo usuario ya
existía como aprobador manual/de categoría y además era Jefe o Gerente técnico,
quedaban dos líneas para el mismo usuario.

Odoo estándar espera:

```text
1 request + 1 user = máximo 1 approval.approver
```

Corrección:

```text
- onchange NO crea approval.approver;
- selección técnica solo guarda áreas;
- al pulsar Enviar se agregan Jefe/Gerentes técnicos;
- antes y después de Submit se deduplican aprobadores por usuario;
- si el administrador ya configuró al mismo usuario, se reutiliza esa línea
  y se marca Requerido=True;
- nunca se crea una segunda línea para la misma persona.
```

La pestaña Aprobadores sigue siendo estándar.

Nota de UX:

Los aprobadores automáticos aparecen de forma persistente al enviar la
solicitud. Esto evita manipular registros virtuales `NewId` durante onchange.


### 19.0.8.1.3 — Decisión: catálogo presupuestal simulado

Como todavía no existe catálogo oficial disponible, la fase continúa con datos
DEMO explícitamente identificados como simulación.

La evidencia sí confirma la composición:

```text
[Vicerrectoría + Área]-[Proyecto]-[Grupo]-[Año]-[Número de registro]
```

Referencias:

```text
PACI-101-5195-2026-000053
CSCM-112-5195-2026-281016
```

Se prohíbe asumir el significado institucional de:

```text
CS
CM
PA
CI
```

Datos demo:

```text
CS | Vicerrectoría Demo CS
PA | Vicerrectoría Demo PA

CM | Área Demo CM
CI | Área Demo CI

101 | Proyecto Presupuestal 101 Demo
112 | Proyecto Presupuestal 112 Demo

5195 | Grupo 5195 Demo
```

Centro de costo:

```text
account.analytic.plan
→ Centros de costo CUN Demo

account.analytic.account
→ Bogotá / Medellín / Barranquilla / etc.
```

El catálogo demo no se carga por manifest.

Codex puede preparar estos registros locales mediante ORM y generar un JSON
de referencia. ChatGPT mantiene la arquitectura productiva del addon.


### 19.0.8.2.0 — Catálogo presupuestal CUN configurable

Con los datos demo locales ya preparados, el Código presupuestal deja de ser
un `Char` libre en los nuevos CPE-FO02.

Se agregan catálogos productivos configurables:

```text
cun.erp.budget.vicerrectory
cun.erp.budget.area
cun.erp.budget.project
cun.erp.budget.group
cun.erp.budget.code
```

Estructura:

```text
[Vicerrectoría + Área]-[Proyecto]-[Grupo]-[Año]-[Registro]
```

Ejemplo:

```text
CSCM-112-5195-2026-281016
```

La línea de `approval.product.line` usa ahora:

```text
cun_budget_code_id
→ Many2one a cun.erp.budget.code
```

El antiguo `cun_budget_code` se conserva oculto como campo legado para no
romper borradores/históricos de versiones anteriores.

Administración:

```text
Proveedores CUN
→ Configuración
→ Presupuesto CUN
   → Códigos presupuestales
   → Vicerrectorías
   → Áreas
   → Proyectos
   → Grupos
```

Los usuarios internos tienen lectura para poder seleccionar códigos en el CPE.
El grupo Aprobador de proveedores puede administrar el catálogo.

No se cargan registros DEMO por manifest.

Número de registro:

La guía indica que es consecutivo, pero NO se automatiza todavía. Se conserva
como valor explícito de 6 dígitos hasta conocer la política oficial de
asignación/reinicio.

Centro de costo continúa usando:

```text
account.analytic.account
```

Fondo / Función / Rubro / Secuencia continúan independientes.


### 19.0.8.3.0 — Código presupuestal amarrado al organigrama

Nueva evidencia confirma:

```text
Vicerrectoría
→ nomenclatura de 2 caracteres basada en organigrama

Área
→ nomenclatura de 2 caracteres ubicada después del código de Vicerrectoría
→ depende de la Vicerrectoría

Proyecto
→ código consecutivo de 3 dígitos

Grupo
→ primeros 4 dígitos de la cuenta contable

Año
→ año de ejecución o año de origen de la obligación

Número de registro
→ consecutivo de 6 dígitos
```

Cambios:

```text
[x] Vicerrectoría presupuestal exige hr.department
[x] Área presupuestal exige hr.department
[x] se valida que el Área sea descendiente de la Vicerrectoría en RR. HH.
[x] Vicerrectoría + Área se calculan como bloque organizacional
[x] Proyecto obtiene secuencia estándar de 3 dígitos al crear normalmente
[x] Número de registro obtiene secuencia estándar de 6 dígitos
[x] registro presupuestal es único por compañía
[x] CPE filtra códigos por Vicerrectoría del requerimiento
[x] Submit valida que el código pertenezca a la Vicerrectoría del CPE
```

No se fuerza Proyecto a pertenecer exclusivamente a un Área porque la evidencia
no establece esa relación como catálogo exclusivo. La relación completa queda
definida dentro de `cun.erp.budget.code`.

Demo Capital Social:

```text
CS + CM = CSCM

CSCM-112-5195-2026-281016
CSCM-113-5195-2026-281017
CSCM-114-5195-2026-281018
```

Los nombres y significados de códigos siguen marcados como DEMO hasta recibir
el catálogo oficial.


### 19.0.8.3.1 — Demo Capital Social validada + Constraints Odoo 19

La preparación local Capital Social quedó validada por ORM:

```text
[x] Vicerrectoría Capital Social
[x] Área CM
[x] empleados y jerarquía
[x] catálogo CS / CM
[x] proyectos 112, 113, 114
[x] grupo 5195
[x] 3 códigos presupuestales
[x] secuencias 115 / 281019
[x] autenticaciones
[x] idempotencia
```

Códigos:

```text
CSCM-112-5195-2026-281016
CSCM-113-5195-2026-281017
CSCM-114-5195-2026-281018
```

Odoo 19:

Los `_sql_constraints` agregados por el catálogo presupuestal se migran a:

```python
models.Constraint(...)
```

porque Odoo 19 marca `_sql_constraints` como no soportado.

PostgreSQL:

```text
Entorno local: PostgreSQL 12
Odoo 19: requiere PostgreSQL >= 13
```

No bloqueó la prueba local, pero debe corregirse en el entorno destinado a
producción.


### 19.0.8.3.2 — Compatibilidad completa de constraints con Odoo 19

Se revisó todo `cun_erp_provider_management`.

Migración completada:

```text
_sql_constraints
→ models.Constraint
```

Modelos ajustados:

```text
Proveedor solicitud
Sector económico
Documento proveedor
Documento pendiente de cambio
Catálogo presupuestal completo
```

Verificación estática:

```text
0 `_sql_constraints` restantes
Python compila
XML válido
```


### 19.0.8.4.0 — Claridad de Aprobadores y nombres de departamentos

Problemas visuales detectados en la prueba Capital Social:

```text
- el borrador solo mostraba el aprobador configurado por ADMIN;
- el Jefe y los validadores técnicos se agregaban únicamente al Enviar;
- Vicerrectoría podía conservar un valor anterior si cambiaba el solicitante;
- hr.department mostraba la ruta completa:
  Presidencia / Vicerrectoría / Dirección...
```

Correcciones:

```text
[x] Vicerrectoría se recalcula siempre desde el solicitante actual
[x] Vicerrectoría queda readonly
[x] Dirección muestra solo el nombre del departamento
[x] Áreas técnicas muestran solo el nombre
[x] buscador de Áreas técnicas muestra nombres simples
[x] vista previa segura del Jefe inmediato requerido
[x] vista previa segura de validadores técnicos requeridos
[x] vista previa de aprobadores configurados por ADMIN
```

Odoo 19 ya soporta el contexto:

```python
{'hierarchical_naming': False}
```

en `hr.department`, por lo que se utiliza únicamente en el CPE sin modificar
la visualización global del módulo Empleados.

Flujo:

```text
BORRADOR
→ muestra vista previa de:
   - Jefe inmediato
   - Gerentes de áreas técnicas seleccionadas
   - Aprobadores configurados por administrador

ENVIAR
→ crea/sincroniza approval.approver reales
→ Jefe = Requerido
→ cada Gerente técnico = Requerido
→ reglas ADMIN conservan su configuración

APROBACIÓN
→ estándar Odoo
→ todos los requeridos deben completar su aprobación
→ sin secuencia CUN forzada en esta fase

RECHAZAR
→ rechazo estándar definitivo

DEVOLVER PARA CORRECCIÓN
→ acción CUN separada
→ motivo obligatorio
→ vuelve a borrador
```


### 19.0.8.4.1 — Vicerrector dinámico por organigrama

Se elimina la dependencia funcional de un Vicerrector fijo configurado en la
categoría.

Para cada CPE:

```text
Solicitante
→ hr.employee

Jefe inmediato
→ employee.parent_id

Vicerrectoría
→ departamento inmediatamente debajo de la raíz organizacional
  dentro de la rama del solicitante

Vicerrector(a)
→ manager_id de esa Vicerrectoría

Validación técnica
→ manager_id de cada área técnica seleccionada
```

Ejemplo Capital Social:

```text
Profesional Capital Social 2 Demo CUN
→ Jefe:
   Director Área CM Capital Social Demo CUN
→ Vicerrectoría:
   Vicerrectoría de Capital Social - DEMO
→ Vicerrector(a):
   Vicerrector(a) Capital Social Demo CUN
```

Aprobadores automáticos requeridos:

```text
Jefe inmediato
Gerentes técnicos seleccionados
Vicerrector(a)
```

Los aprobadores configurados por administrador siguen disponibles únicamente
como aprobadores ADICIONALES.

No se hardcodea:

```text
usuario
ID
login
Vicerrector
Vicerrectoría
```

La regla local demo `vicepresidente.admin.demo@cun.local` debe retirarse de la
categoría mediante ORM, no mediante código productivo.


### 19.0.8.4.2 — Selector presupuestal + ítems no catalogados

Código presupuestal:

```text
- la columna NO se mueve;
- sigue en la posición existente de Productos;
- se elimina el filtro visual por Vicerrectoría que podía dejar el selector vacío;
- se listan códigos activos de la compañía;
- no se permite crear códigos desde el Many2one del CPE;
- la validación servidor sigue rechazando un código de otra Vicerrectoría.
```

Esto permite seleccionar los códigos existentes:

```text
CSCM-112-5195-2026-281016
CSCM-113-5195-2026-281017
CSCM-114-5195-2026-281018
```

sin que el campo ofrezca únicamente `Crear`.

Productos no catalogados:

El CPE es un requerimiento previo a Compras, por lo que el producto maestro y
el proveedor pueden no existir todavía.

Se permite:

```text
Producto = vacío
Descripción = obligatoria
Unidad de compra = obligatoria
Cantidad = obligatoria
Proveedor = vacío
```

Antes de generar la RFQ, Compras deberá crear o vincular el producto real y
seleccionar el/los proveedores correspondientes.

El CPE no debe inventar automáticamente un producto o proveedor.

RR. HH.:

También se refresca la ruta organizacional al seleccionar la categoría CPE y
al crear el registro persistente, evitando Vicerrectoría/Vicerrector vacíos en
solicitudes nuevas.


### 19.0.8.4.3 — Restauración del estándar de Aprobaciones

Incidencia:

```text
CPE en borrador
→ Jefe/Vicerrector solo existían como preview
→ approval.approver real estaba vacío
→ Odoo estándar ocultaba Enviar

Además:
product_line_ids había sido reemplazado globalmente
→ podía alterar otras categorías de Aprobaciones.
```

Corrección:

```text
NUEVO CPE persistido
→ crear/sincronizar inmediatamente aprobadores reales:
   - Jefe inmediato
   - Vicerrector(a)
   - Gerentes técnicos seleccionados

onchange
→ NO crea NewId approval.approver
→ conserva corrección del Expected singleton

borrador editado
→ sincroniza aprobadores reales si cambia:
   - solicitante
   - categoría
   - validación técnica
   - áreas técnicas
```

Aislamiento de UI:

```text
approval.product.line estándar
→ intacto para TODAS las demás categorías de Approvals.

CPE-FO02
→ usa una segunda representación del mismo product_line_ids,
  visible solo cuando cun_is_cpe_request=True.
```

Esto elimina la modificación global que podía afectar otros flujos estándar.

Borradores creados con versiones anteriores requieren una resincronización
ORM de una sola vez; se entrega prompt específico.


### 19.0.8.5.0 — Requisición de compras + navegación desde Compras

Decisiones confirmadas:

```text
Nombre visual:
Requisición de compras

Consecutivo:
CPE00001, CPE00002, ...
(se conserva CPE)

Sede:
campo independiente

CUNAD:
campo independiente

CeCo:
account.analytic.account estándar
```

La categoría estándar de Approvals usada por CUN pasa a llamarse:

```text
Requisición de compras
```

No se crea un modelo paralelo.

## Navegación desde Compras

La aplicación Compras ahora contiene:

```text
Compras
├── Pedidos
│   └── Requisiciones de compras
│       → Mis approval.request CPE
│       → Nuevo crea directamente categoría Requisición de compras
│
└── Proveedores CUN
    ├── Solicitudes de proveedor
    └── Solicitudes de cambio
```

Los menús de Proveedores CUN son alias a las acciones ya existentes:

```text
NO duplican registros
NO crean otro modelo
NO eliminan la app Proveedores CUN
```

## Formulario seccionado

```text
SOLICITANTE
- Solicitante
- Fecha de solicitud
- Vicerrectoría
- Vicerrector(a)
- Jefe inmediato
- Sede
- CUNAD
- CeCo
- Dirección
- Teléfono o extensión

REQUERIMIENTO
- Bien
- Servicio

VALIDACIÓN TÉCNICA
- Requiere validación técnica
- Áreas técnicas

PRODUCTOS
- producto opcional
- descripción
- unidad
- cantidad
- presupuesto
- Fondo
- Centro de costo
- Función
- Rubro
- Secuencia
- Código presupuestal
```

El solicitante ya NO ve ni selecciona proveedor en la línea CPE.
La elección de proveedor queda para la etapa Compras/RFQ.

## Descripción

La pestaña estándar Descripción conserva el modelo original, pero en CPE muestra:

```text
JUSTIFICACIÓN DE LA ADQUISICIÓN DEL BIEN Y/O CONTRATACIÓN DEL SERVICIO

INFORMACIÓN COMPLEMENTARIA
- Observaciones del solicitante
- Condiciones comerciales especiales
```

Las demás categorías de Aprobaciones mantienen su vista estándar.


### 19.0.8.5.1 — Limpieza visual Requisición + hotfix acceso desde Compras

Ajustes visuales SOLO para la categoría Requisición de compras:

```text
[x] ocultar rótulo "Asunto de aprobación"
[x] ocultar "Solicitar al propietario" duplicado
[x] ocultar Fecha confirmada
[x] ocultar Fecha estándar duplicada
[x] ocultar Empresa en el formulario CPE
[x] mover Referencia a sección SOLICITANTE
[x] mover Categoría a sección SOLICITANTE
[x] conservar Fecha de solicitud dentro de SOLICITANTE
```

La cabecera estándar, botones, estados y chatter de Odoo se conservan.

Justificación:

```text
reason estándar
→ se mantiene como fuente de datos
→ se presenta con editor HTML de ancho completo
→ título:
  JUSTIFICACIÓN DE LA ADQUISICIÓN DEL BIEN Y/O CONTRATACIÓN DEL SERVICIO
```

No se crea un segundo campo de justificación.

Compras > Requisiciones:

El error:

```text
EvalError:
Can not parse python expression:
{'default_category_id': %(...)d, 'default_request_owner_id': uid}
```

ocurría porque el navegador recibía un XMLID sin resolver dentro del contexto
de la acción.

Corrección:

```text
menú Compras
→ ir.actions.server
→ método Python de approval.request
→ env.ref() resuelve categoría
→ env.user resuelve propietario
→ devuelve ir.actions.act_window dinámico
```

No hay IDs hardcodeados.

`Proveedores CUN` dentro de Compras no se modifica porque su navegación fue
validada funcionalmente.


### 19.0.8.5.2 — Hotfix XMLID de acción Requisiciones

RPC durante upgrade:

```text
For external id
cun_erp_provider_management.action_cun_purchase_my_requisitions

trying to create/update ir.actions.server

found record of different model:
ir.actions.act_window
```

Causa:

La versión 19.0.8.5.0 había creado:

```text
action_cun_purchase_my_requisitions
→ ir.actions.act_window
```

La 19.0.8.5.1 intentó reutilizar exactamente el mismo XMLID para:

```text
ir.actions.server
```

Odoo no permite cambiar el modelo de un External ID existente.

Corrección:

```text
XMLID histórico:
action_cun_purchase_my_requisitions
→ NO se toca

Nuevo XMLID:
action_cun_purchase_my_requisitions_server
→ ir.actions.server

Menú Compras / Requisiciones de compras
→ apunta al nuevo server action
```

En bases actualizadas, la acción antigua puede quedar huérfana sin afectar el
flujo. No se elimina automáticamente para evitar efectos colaterales.


### 19.0.8.5.3 — Limpieza final de campos nativos en Requisición

Se corrige el campo residual que quedaba en blanco en la parte superior del
formulario.

Para la categoría Requisición de compras:

```text
Asunto de aprobación / name
→ label oculto
→ campo oculto
→ el consecutivo CPE sigue existiendo internamente

Fecha estándar / date
→ nodo nativo oculto

Fecha de solicitud
→ se muestra una sola vez en SOLICITANTE
→ reutiliza approval.request.date mediante cun_request_date
→ no duplica información en base de datos
```

Las demás categorías de Aprobaciones conservan sus campos estándar.


### 19.0.8.5.4 — Hotfix exacto del `date` nativo

La inspección con Odoo Studio confirmó que el valor que seguía apareciendo
debajo del consecutivo `CPE000xx` no era `cun_request_date`.

Era exactamente:

```text
approval.request.date
```

La versión anterior modificaba `invisible` mediante:

```xml
<attribute name="invisible" add="cun_is_cpe_request" separator=" or "/>
```

pero la vista final seguía renderizando el `date` nativo sin etiqueta.

Corrección:

```text
label date
→ modifier invisible sobrescrito explícitamente

field date
→ modifier invisible sobrescrito explícitamente
```

Condición:

```text
cun_is_cpe_request OR has_date == 'no'
```

Por tanto:

```text
Requisición de compras
→ date nativo oculto por completo

Fecha de solicitud
→ visible únicamente mediante cun_request_date
→ related writable a approval.request.date
```

No se borra ni se duplica el dato.
Las categorías estándar siguen usando el `date` nativo cuando su categoría lo
requiere u ofrece.


### 19.0.8.5.5 — Hotfix ParseError `date_confirmed`

RPC al actualizar 19.0.8.5.4:

```text
El elemento:
<xpath expr="//label[@for='date_confirmed']">
no se puede localizar en la vista principal
```

Causa:

La vista padre estándar de Odoo 19 contiene el campo `date_confirmed`, pero no
un nodo `label` explícito localizable con ese XPath.

Corrección:

```text
- eliminado xpath al label inexistente;
- se conserva únicamente xpath al field date_confirmed;
- no se modifica el hotfix de approval.request.date;
- Fecha de solicitud sigue usando cun_request_date.
```


### 19.0.8.6.0 — Aprobaciones de requisiciones desde Compras

Se agrega un acceso adicional en Compras:

```text
Compras
→ Órdenes
   → Requisiciones de compras
   → Aprobaciones de requisiciones
```

`Aprobaciones de requisiciones` reutiliza el mismo `approval.request` y los mismos
`approval.approver` de la aplicación estándar Aprobaciones.

Filtro dinámico:

```text
categoría = Requisición de compras
usuario actual = uno de los aprobadores
```

No se duplica ninguna solicitud y `Mis aprobaciones` estándar permanece intacto.
