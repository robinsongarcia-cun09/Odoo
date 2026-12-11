# Plan de pruebas y evidencias

## Criterio de cierre

Ningún bloque se considera cerrado solo porque el código compile. Debe existir validación manual en Odoo.

## Evidencias ya validadas

### Solicitud de proveedor

- Borrador -> Enviada.
- Enviada -> En revisión.
- Rechazo con motivo obligatorio.
- Correo CUN.
- Actividad al aprobador.
- Aprobación.
- Proveedor visible en Compras.
- Cuenta bancaria.
- Portal.
- Documentos S3.

### Portal

- Registro público multi-paso.
- Solo guarda la solicitud al finalizar.
- PDFs con carga directa de un botón.
- S3 ver/eliminar/reemplazar.
- `/my/account` actualiza `res.partner`.
- correo, tipo y número de identificación protegidos.
- trazabilidad en chatter.
- proveedor CUN ve dashboard especializado.
- usuario Portal normal conserva Portal estándar.

### Solicitudes de cambio

- varios bloques en una solicitud;
- detección automática;
- envío;
- correo/actividad;
- revisión;
- rechazo;
- aprobación;
- aplicación automática;
- cambio de banco;
- cambio tributario;
- cambio de categorías;
- reemplazo de documento;
- trazabilidad en contacto.

### Recuperación Odoo

La evidencia `evidencias/2026-08-24_odoo_recuperado_v33.png` confirma que el registry y la interfaz principal volvieron a cargar después del hotfix `19.0.7.0.1`.

## Próxima evidencia obligatoria

Migración XLSX:

```text
[ ] menú Migraciones abre
[ ] lote MIG-CUN se crea
[ ] XLSX carga
[ ] Validar/Simular no modifica proveedores
[ ] resultados válidos/advertencias/errores correctos
[ ] importar 2 proveedores de prueba
[ ] res.partner correcto
[ ] banco correcto
[ ] categorías correctas
[ ] solicitud histórica aprobada
[ ] trazabilidad
[ ] usuario Portal según portal_access
[ ] documentos referenciados en S3
```

Luego repetir con XML.


## Migración XLSX — avance 24/08/2026

```text
[x] menú Migraciones abre
[x] lote MIG-CUN se crea
[x] XLSX carga
[x] Validar/Simular no modifica proveedores
[x] distingue Crear / Actualizar
[x] advertencias no bloqueantes por documentos
[x] primera fila importada correctamente
[x] empresa/NIT/categorías/banco/Portal/trazabilidad creados
[x] control de correo/login único aplicado
[x] revalidación posterior: 0 errores
[ ] reimportar lote y actualizar PF-000002
[ ] verificar idempotencia PF-000001
[ ] cerrar XLSX
[ ] repetir con XML/XSD
```


## Cierre XLSX — 24/08/2026

```text
[x] lote MIG-CUN-00002 importado
[x] PF-000001 reutilizado/actualizado
[x] PF-000002 reutilizado/actualizado
[x] 0 errores finales
[x] idempotencia validada
[x] advertencia documental conservada
[x] prueba XLSX cerrada
[ ] prueba XML/XSD
```


## Migración XML — avance 24/08/2026

```text
[x] menú Migraciones
[x] lote MIG-CUN-00003
[x] XML carga
[x] XSD válido
[x] simulación
[x] Total 2
[x] Válidos 1
[x] Advertencias 1
[x] Errores 0
[x] Omitidos 0
[ ] Importar válidos
[ ] verificar actualización de ambos proveedores
[ ] cerrar XML
```


## Cierre Migración — 24/08/2026

```text
[x] XLSX validado e importado
[x] XML/XSD validado e importado
[x] actualización idempotente
[x] proveedores existentes reutilizados
[x] 0 errores finales
[x] advertencias históricas no bloqueantes
[x] fase Migración cerrada
```

Siguiente fase:

```text
Catálogo institucional de bienes/servicios
+
Aprobaciones CUN / CPE-FO02
```


## Pre-flight Aprobaciones — cierre 25/08/2026

```text
[x] tablas reales de Aprobaciones identificadas
[x] categoría purchase identificada
[x] solicitud aprobada APPR00003 localizada
[x] aprobador de solicitud consultado
[x] línea de producto consultada
[x] purchase_order_line enlazada
[x] RFQ P00006 localizada
[x] proveedor Wood Corner confirmado
[x] estado draft confirmado
[x] integración estándar Aprobaciones -> Purchase confirmada
```

Siguiente fase:

```text
Implementar categoría:
Requerimiento de bienes y servicios CUN
```


## Preparación local de jerarquía HR

Codex podrá utilizarse para crear la estructura demo local mediante ORM Odoo.

Esto es únicamente preparación de datos de prueba. La validación funcional y
el cierre de la fase siguen documentándose aquí.

Objetivo de la demo:

```text
Empleado solicitante
→ Jefe
→ Vicepresidencia
→ Validación técnica si aplica
→ Aprobaciones
→ RFQ estándar
```


## RR. HH. demo local — cierre validado 25/08/2026

```text
[x] Compañía CUN detectada por ORM
[x] 7 departamentos creados
[x] 8 cargos creados
[x] 8 usuarios internos creados
[x] 8 empleados creados
[x] departamento padre configurado
[x] gerente de departamento configurado
[x] cargo de empleado configurado
[x] jefe inmediato configurado
[x] usuario asociado configurado
[x] 8 autenticaciones con Cun12345 = OK
[x] segunda ejecución sin duplicados
[x] idempotencia = OK
[x] organigrama visual de Odoo validado
```

Evidencia:

`docs/evidencias/2026-08-25_hr_demo_vp_academico_validado.png`

Estado:

```text
CERRADO
```


## Plan de prueba CPE-FO02 — 19.0.8.0.0

Prueba A — sin validación técnica:

```text
Solicitante de Compras Demo CUN
→ Jefe: Director de Compras Demo CUN
→ Vicepresidente Administrativo y Financiero Demo CUN
→ approved
```

Prueba B — validación técnica múltiple:

```text
Solicitante
→ Dirección de Tecnología
→ Dirección de Infraestructura
→ ambos Gerentes validan
→ Jefe
→ Vicepresidente
→ approved
```

Prueba C — corrección técnica:

```text
Tecnología
→ Solicitar corrección
→ motivo obligatorio
→ request_status = new
→ solicitante modifica
→ Submit
→ validaciones técnicas reinician
→ Jefe
→ Vicepresidente
```

Comprobar además:

```text
[ ] categoría visible en Aprobaciones
[ ] formulario CPE-FO02 visible solo en categoría CUN
[ ] jerarquía HR se deriva correctamente
[ ] no aparecen usuarios hardcodeados
[ ] CeCo lista account.analytic.account
[ ] campos presupuestales obligatorios bloquean Submit si faltan
[ ] chatter registra etapas
[ ] aprobación final deja request_status = approved
[ ] integración estándar de RFQ continúa disponible
```


## Hotfix 19.0.8.0.1

```text
[ ] upgrade sin error manager_approval
[ ] categoría CUN visible
[ ] Gerente del empleado = requerido
[ ] lista estándar Aprobadores editable
[ ] Vicerrectoría visible en CPE-FO02
[ ] jefe y fecha de aprobación visibles
[ ] Vicerrector(a) y fecha de aprobación visibles
[ ] aprobador adicional requerido bloquea paso al Vicerrector
[ ] aprobador adicional opcional no bloquea
```

Evidencias fuente:

```text
docs/evidencias/2026-08-25_cpefo02_firmas_vicerrectoria.png
docs/evidencias/2026-08-25_approval_settings_standard.png
```


## Prueba 19.0.8.0.2 — aprobadores estándar

```text
[ ] upgrade limpio
[ ] categoría CUN visible
[ ] administrador puede agregar aprobadores
[ ] usuario puede marcarse Requerido
[ ] administrador puede cambiar aprobadores
[ ] CPE-FO02 permite registrar Vicerrectoría
[ ] CPE-FO02 muestra Jefe/Gerente del empleado como información
[ ] Submit bloquea si no existe ningún aprobador configurado
[ ] aprobación usa request_status estándar
[ ] categoría mantiene approval_type=purchase
[ ] después de approved se conserva integración RFQ estándar
```


## Prueba UI reorganizada 19.0.8.1.0

```text
[ ] upgrade limpio
[ ] no aparece bloque CPE duplicado debajo de las pestañas
[ ] encabezado muestra datos del solicitante de forma compacta
[ ] pestaña Productos conserva columnas estándar
[ ] pestaña Productos agrega columnas CPE
[ ] pestaña Descripción contiene observaciones y condiciones
[ ] pestaña Aprobadores conserva comportamiento estándar
[ ] jefe inmediato aparece automáticamente y requerido
[ ] selección Tecnología agrega su Gerente requerido
[ ] selección Infraestructura agrega su Gerente requerido
[ ] selección Mercadeo agrega su Gerente requerido
[ ] selección múltiple agrega los Gerentes sin duplicados
[ ] aprobadores manuales/admin se conservan
[ ] Devolver para corrección vuelve a new y registra motivo
[ ] Rechazar continúa siendo rechazo estándar
```


## Hotfix 19.0.8.1.1

```text
[ ] upgrade supera el XPath de product_line_ids
[ ] formulario abre sin error de vista
[ ] pestaña Productos sigue en el notebook estándar
[ ] Productos muestra columnas estándar
[ ] Productos muestra columnas CPE
[ ] pestaña Aprobadores sigue siendo estándar
[ ] no aparece formulario CPE duplicado
```


## Hotfix 19.0.8.1.2

```text
[ ] marcar Requiere validación técnica no genera RPC
[ ] seleccionar 1 área no genera RPC
[ ] seleccionar 3 áreas no genera RPC
[ ] Enviar agrega Jefe requerido
[ ] Enviar agrega Gerentes técnicos requeridos
[ ] usuario repetido manual/automático queda una sola vez
[ ] pestaña Aprobadores mantiene estándar
```

Evidencia de incidencia:

`docs/evidencias/2026-08-25_rpc_singleton_validacion_tecnica.png`


## Catálogo presupuestal 19.0.8.2.0

```text
[ ] upgrade limpio
[ ] menú Presupuesto CUN visible para administrador
[ ] crear Vicerrectoría Demo CS
[ ] crear Área Demo CM asociada
[ ] crear Proyecto 112 Demo
[ ] crear Grupo 5195 Demo
[ ] crear código CSCM-112-5195-2026-281016
[ ] código completo se calcula correctamente
[ ] línea CPE selecciona código mediante Many2one
[ ] columnas CPE no aparecen en otras categorías de aprobación
[ ] Centro de costo permite seleccionar Bogotá - CPE-FO02 Demo
```

La preparación local de datos por ORM ya reportó idempotencia y validación OK.
Falta evidencia visual de los registros dentro de Odoo.


## 19.0.8.3.0 — Organigrama presupuestal

```text
[ ] upgrade limpio
[ ] Vicerrectoría exige departamento RR. HH.
[ ] Área exige departamento RR. HH.
[ ] Área fuera de la rama de Vicerrectoría es rechazada
[ ] Proyecto nuevo recibe 3 dígitos
[ ] Código nuevo recibe registro de 6 dígitos
[ ] CSCM se calcula como CS + CM
[ ] CPE de Capital Social solo muestra códigos de esa Vicerrectoría
[ ] CSCM-112-5195-2026-281016 seleccionable
```

Demo local pendiente de ejecutar con Codex:

```text
Vicerrectoría de Capital Social - DEMO
Área CM Capital Social - DEMO
3 trabajadores adicionales
3 códigos presupuestales
```


## Demo Capital Social — validación técnica

```text
[x] estructura creada por ORM
[x] jerarquía HR
[x] CS → CM
[x] proyectos 112/113/114
[x] grupo 5195
[x] códigos calculados exactos
[x] secuencias ajustadas
[x] autenticaciones
[x] segunda ejecución sin duplicados
```

Pendiente de cierre visual:

```text
[ ] captura Vicerrectoría Capital Social / Área CM
[ ] captura catálogo presupuestal
[ ] captura CPE seleccionando CSCM-112-5195-2026-281016
```

Hotfix 19.0.8.3.1:

```text
[ ] upgrade sin warning `_sql_constraints` del catálogo presupuestal
```


## 19.0.8.4.0 — prueba Aprobadores Capital Social

```text
[ ] Profesional Capital Social 2 muestra Jefe:
    Director Área CM Capital Social Demo CUN

[ ] Vicerrectoría muestra:
    Vicerrectoría de Capital Social - DEMO
    sin ruta Presidencia / ...

[ ] Dirección muestra:
    Área CM Capital Social - DEMO
    sin ruta completa

[ ] al seleccionar Dirección de Mercadeo:
    tag = Dirección de Mercadeo
    buscador = Dirección de Mercadeo

[ ] vista previa Aprobadores:
    Jefe inmediato = Director Área CM Capital Social Demo CUN
    Validación técnica = Gerente de Dirección de Mercadeo
    ADMIN = Vicepresidente Administrativo y Financiero Demo CUN

[ ] antes de Enviar no hay duplicados/RPC
[ ] después de Enviar las tres fuentes aparecen en approval.approver
[ ] Jefe y técnico quedan Requerido=True
```


## 19.0.8.4.1 — Vicerrector dinámico

```text
[ ] Profesional Capital Social 2:
    Jefe = Director Área CM Capital Social Demo CUN

[ ] Vicerrectoría =
    Vicerrectoría de Capital Social - DEMO

[ ] Vicerrector(a) =
    Vicerrector(a) Capital Social Demo CUN

[ ] preview Aprobadores incluye:
    - Jefe
    - Vicerrector(a)
    - técnico(s) si aplica

[ ] eliminar regla demo fija:
    vicepresidente.admin.demo@cun.local

[ ] Enviar:
    Jefe Required=True
    Vicerrector Required=True
    Técnicos Required=True

[ ] ningún aprobador dinámico depende de ID/login quemado
```


## 19.0.8.4.2 — selector / no catalogado

```text
[ ] Código presupuestal abre lista existente
[ ] no aparece Crear / Crear y editar
[ ] se puede escoger CSCM-112-5195-2026-281016
[ ] columna permanece en su posición actual
[ ] código de otra Vicerrectoría falla al Enviar

[ ] línea con producto existente funciona
[ ] línea SIN producto + descripción + UoM + cantidad puede enviarse
[ ] proveedor puede quedar vacío en CPE
[ ] producto/proveedor se resolverán antes de RFQ
```


## 19.0.8.4.3 — restauración estándar

```text
[ ] categoría estándar Viaje de negocios conserva su formulario
[ ] categoría estándar Crear solicitudes de cotización conserva Productos
[ ] otras categorías no muestran columnas CPE
[ ] nuevo CPE crea Jefe/Vicerrector approval.approver persistidos
[ ] botón Enviar estándar visible en CPE nuevo
[ ] CPE con validación técnica sincroniza gerente técnico
[ ] no hay Expected singleton en onchange
[ ] CPE00007 recupera Enviar tras resincronización ORM
```


## 19.0.8.5.0 — Requisición de compras / Compras

```text
[ ] upgrade limpio
[ ] categoría aparece como Requisición de compras
[ ] consecutivo continúa CPE
[ ] Compras muestra Requisiciones de compras
[ ] desde Compras > Nuevo nace con categoría Requisición de compras
[ ] acción muestra solo requisiciones del usuario actual

[ ] Compras muestra Proveedores CUN
[ ] Solicitudes de proveedor abre los mismos registros
[ ] Solicitudes de cambio abre los mismos registros
[ ] app Proveedores CUN continúa intacta

[ ] formulario CPE muestra sección SOLICITANTE
[ ] Sede independiente
[ ] CUNAD independiente
[ ] CeCo selecciona account.analytic.account
[ ] sección REQUERIMIENTO
[ ] sección VALIDACIÓN TÉCNICA
[ ] proveedor no aparece en Productos para solicitante

[ ] Descripción muestra JUSTIFICACIÓN DE LA ADQUISICIÓN...
[ ] otras categorías Approval no cambian
```


## 19.0.8.5.1 — UI / Compras

```text
[ ] no aparece "Asunto de aprobación" en Requisición
[ ] no aparece "Solicitar al propietario" duplicado
[ ] no aparece Fecha confirmada
[ ] no aparece Fecha estándar duplicada
[ ] no aparece Empresa
[ ] Referencia está en SOLICITANTE
[ ] Categoría está en SOLICITANTE
[ ] Fecha de solicitud está en SOLICITANTE

[ ] Justificación abre editor ancho y usable
[ ] observaciones/condiciones siguen visibles

[ ] Compras > Requisiciones abre sin EvalError
[ ] lista solo muestra requisiciones del usuario
[ ] Nuevo desde Compras inicia categoría Requisición de compras
[ ] Proveedores CUN dentro de Compras sigue funcionando
```


## 19.0.8.5.2 — hotfix XMLID

```text
[ ] upgrade supera el conflicto de External ID
[ ] Compras > Requisiciones de compras abre
[ ] Nuevo abre Requisición de compras
[ ] no aparece EvalError de context
[ ] Proveedores CUN sigue funcionando
```


## 19.0.8.5.3 — campo residual

```text
[ ] no queda caja/línea vacía en el encabezado de Requisición
[ ] no aparece Fecha estándar duplicada
[ ] Fecha de solicitud aparece una sola vez en SOLICITANTE
[ ] Fecha de solicitud se puede diligenciar en borrador
[ ] consecutivo CPE continúa funcionando
[ ] otras categorías Approval conservan Asunto/Fecha estándar
```


## 19.0.8.5.4 — date nativo

```text
[ ] bajo CPE000xx no aparece fecha suelta
[ ] desaparece el espacio residual generado por date
[ ] Fecha de solicitud sigue visible en SOLICITANTE
[ ] editar Fecha de solicitud actualiza approval.request.date
[ ] categoría estándar con Fecha sigue mostrando su date nativo
```


## 19.0.8.5.5 — hotfix vista

```text
[ ] upgrade sin ParseError date_confirmed
[ ] no aparece date nativo suelto
[ ] Fecha de solicitud sigue visible una sola vez
[ ] Requisición puede guardarse/enviarse
```


## 19.0.8.6.0 — Aprobaciones desde Compras

```text
[ ] Compras muestra Aprobaciones de requisiciones
[ ] Director ve CPE donde es aprobador
[ ] Vicerrector(a) ve el mismo CPE
[ ] usuario no aprobador no ve la requisición en esta acción
[ ] aprobar desde Compras actualiza el mismo registro de Aprobaciones
[ ] Mis aprobaciones estándar sigue funcionando
```
