# Documentación actual — CUN ERP Provider Management

## Control del documento

| Campo | Valor |
|---|---|
| Módulo | `cun_erp_provider_management` |
| Odoo | 19 Enterprise |
| Versión documentada | `19.0.8.19.47` |
| Fecha | 2026-10-01 |
| Estado | Vigente |
| Propósito | Fuente técnica y funcional principal del módulo |

> Este documento resume el comportamiento vigente. Los documentos por versión,
> hotfixes, pruebas antiguas y decisiones históricas se conservan en
> `docs/historico/`, pero no deben usarse como fuente principal para entender
> el funcionamiento actual.

---

## 1. Objetivo

El módulo implementa el proceso CUN de proveedores y compras sobre modelos
estándar de Odoo 19, evitando modificar el core y evitando duplicar procesos
que ya existen en Odoo.

Principio:

```text
Odoo estándar = base operacional
cun_erp_provider_management = reglas, controles y experiencia CUN
```

---

## 2. Componentes principales

El módulo integra principalmente:

- `res.partner`: proveedor operativo estándar.
- solicitudes CUN de proveedor: expediente, documentos y aprobación.
- `approval.request`: Requisición de compras CUN.
- cotizaciones CUN y propuestas de proveedores.
- Comparador Cotizador.
- `purchase.order`: RFQ / Orden de compra estándar.
- `purchase.requisition`: Contrato de compra estándar cuando aplica.
- Acta Inicial y Acta Final.
- Portal de Proveedores CUN.
- AWS S3 para documentos, propuestas, actas y firmas.
- facturación, recepción y pagos estándar de Odoo condicionados por reglas CUN.

---

## 3. Flujo general

```text
Proveedor CUN
→ Registro / actualización de información
→ Aprobación

Requisición CUN
→ Aprobaciones
→ Cotizador
→ Invitación a cotizar
→ Propuestas
→ Comparador Cotizador
→ Adjudicación
→ Validación
→ Onboarding del ganador externo si aplica
→ RFQ / Orden de compra
→ Contrato de compra si aplica
→ Actas seleccionadas
→ Recepción
→ Facturación
→ Pago
```

---

## 4. Proveedores CUN

El proveedor aprobado se representa operativamente en `res.partner`.

La solicitud de proveedor mantiene la información de gobierno:

- identificación;
- persona natural/jurídica;
- sector económico;
- categorías/subcategorías;
- información tributaria;
- información bancaria;
- documentos;
- aprobaciones;
- motivo de rechazo;
- trazabilidad.

Los cambios sensibles usan solicitudes de cambio independientes por tipo:

- categorías;
- tributaria;
- bancaria;
- documentos.

Puede existir una solicitud activa por cada tipo.

---

## 5. Portal de Proveedores CUN

El Portal conserva las rutas y permisos estándar de Odoo cuando corresponde,
pero usa navegación lateral CUN.

Estructura vigente:

```text
Inicio

Mi cuenta
├─ Datos básicos
├─ Categorías
├─ Información tributaria
├─ Información bancaria
├─ Documentos
├─ Actas
└─ Solicitudes de cambio

Cotizaciones
└─ Cotizaciones CUN

Facturación
├─ Sus órdenes
├─ Nuestras órdenes
├─ Sus facturas
└─ Nuestras facturas
```

El dashboard muestra:

- estado del proveedor;
- identificación;
- sector económico;
- correo;
- métricas de facturación/pago;
- ficha resumida del proveedor;
- accesos rápidos.

Las vistas estándar de facturas y órdenes siguen siendo las de Odoo, presentadas
dentro de la navegación CUN.

---

## 6. Requisición de compras CUN

La Requisición usa `approval.request`.

Consecutivo:

```text
CPE00001
```

Incluye, entre otros:

- solicitante;
- jerarquía organizacional;
- ubicación de trabajo;
- centro de costo;
- presupuesto;
- productos/servicios;
- aprobadores;
- validación técnica cuando aplica;
- estado de compras CUN.

El botón estándar `Adjuntar documento` no forma parte del flujo visible de la
Requisición CUN.

---

## 7. Cotización

El Cotizador CUN administra:

- proveedores CUN aprobados;
- candidatos externos;
- fecha límite;
- invitaciones;
- correo y WhatsApp cuando corresponda;
- recepción de propuestas;
- PDFs oficiales;
- datos económicos y comerciales.

La propuesta permite registrar:

- precio unitario;
- IVA;
- validez de oferta;
- término de pago;
- plazo de entrega;
- transporte/cargue/descargue;
- garantía;
- cobertura;
- centro de servicio;
- mantenimiento preventivo;
- distribuidor autorizado;
- tipo de garantía.

El valor total en letras se calcula automáticamente.

---

## 8. Comparador Cotizador y adjudicación

El Comparador Cotizador presenta por proveedor:

- producto;
- cantidad;
- precio unitario;
- IVA;
- total;
- condiciones comerciales;
- total de propuesta;
- ganador cuando ya existe adjudicación.

La pestaña se hace visible al enviar a Validación de adjudicación. Si la
adjudicación es devuelta, se oculta hasta un nuevo envío. Después de aprobación
permanece visible como trazabilidad.

Al aprobar definitivamente se notifican resultados:

- ganador registrado: correo de propuesta seleccionada;
- no seleccionados con propuesta: correo de resultado;
- ganador externo: el correo de onboarding informa que fue seleccionado y evita
  duplicar mensajes.

---

## 9. Orden de compra, contrato y actas

La compra usa `purchase.order` estándar.

El Contrato de compra usa `purchase.requisition` estándar y puede crearse desde
la propia Orden de compra CUN.

Reglas de Actas:

```text
Acta Final = seleccionada por defecto en nuevas OC CUN
Acta Inicial = disponible únicamente si existe Contrato de compra confirmado
```

Cada Acta sigue su propio flujo:

```text
Firmar CUN
→ Enviar Acta al proveedor
→ Firma proveedor
```

`Enviar OC CUN` siempre envía la Orden de compra. Si ya existen Actas
completamente firmadas por ambas partes, también pueden adjuntarse.

`Recibir` y `Crear factura` permanecen bloqueados hasta completar todas las
firmas de las Actas seleccionadas.

Si no se selecciona ninguna Acta, se conserva el flujo estándar.

---

## 10. Cancelación y reapertura

Si una Orden de compra CUN se cancela:

- las firmas existentes no se eliminan;
- Actas firmadas quedan como evidencia histórica;
- enlaces pendientes dejan de ser válidos;
- la Requisición puede pasar a `OC cancelada - Requiere nueva adjudicación`;
- puede reabrirse la adjudicación sobre la misma CPE cuando no existan
  movimientos contables/logísticos incompatibles.

---

## 11. Facturas en Portal

Odoo diferencia:

```text
/my/invoices?filterby=invoices
/my/invoices?filterby=bills
```

El Portal CUN marca cada opción de forma independiente.

La tabla explica:

- `Saldo por pagar`: saldo total pendiente de la factura.
- `Estado`: estado estándar de la factura.
- `Cuota pendiente`: próxima cuota determinada por Odoo.
- `Cuota vencida`: esa cuota ya superó su fecha de pago.
- `Acción`: acción de pago disponible.

Los cálculos contables continúan siendo estándar de Odoo.

---

## 12. AWS S3

AWS S3 es parte crítica de la arquitectura.

Se usa para:

- documentos de proveedor;
- propuestas;
- Actas;
- firmas;
- evidencias documentales relacionadas.

Las credenciales pueden gestionarse cifradas desde Odoo y la master key debe
permanecer fuera de PostgreSQL.

La documentación AWS NO se resume ni sustituye aquí. La fuente detallada es:

```text
docs/02_aws_s3/
```

Especialmente:

- `documentacion_tecnica_aws_s3_cun_erp_provider_management_20260929.docx`
- `documentacion_tecnica_aws_s3_cun_erp_provider_management_20260929.md`
- `CONFIGURACION_SEGURA_AWS_S3_DESDE_ODOO.md`
- `CONFIGURACION_CREDENCIALES_AWS_S3.md`
- `INTEGRACION_AWS_S3_DIRECTA.md`

---

## 13. Seguridad y roles

Roles relevantes:

- Aprobador de proveedores.
- Cotizador CUN.
- Validador de adjudicación CUN.
- Firmante de Actas CUN.
- Gestor integral CUN.
- Administrador AWS S3 CUN.
- roles estándar de Compras/Contabilidad según la operación.

El Portal no recibe permisos generales sobre modelos internos como
`approval.request`. Las operaciones Portal sensibles validan pertenencia,
proveedor y documento desde servidor.

---

## 14. Despliegue y actualización

Ruta local habitual:

```text
D:\ODOOENTREPITE19\server\cun_addons\cun_erp_provider_management
```

Para una actualización con cambios Python/XML/assets:

```text
1. Detener Odoo.
2. Reemplazar el addon completo.
3. Iniciar Odoo.
4. Actualizar cun_erp_provider_management.
5. Limpiar/recargar assets del navegador si hubo cambios Portal.
6. Ejecutar validación manual del flujo afectado.
```

No modificar Odoo core.

---

## 15. Organización de la documentación

```text
docs/
├─ README.md
├─ 01_actual/
├─ 02_aws_s3/
├─ 03_estandares/
├─ 04_operacion/
├─ evidencias/
└─ historico/
```

Regla:

- `01_actual`: lo vigente.
- `02_aws_s3`: documentación crítica AWS.
- `03_estandares`: nomenclatura y estándar documental.
- `04_operacion`: migración, SQL y scripts operativos.
- `evidencias`: capturas y pruebas.
- `historico`: información útil para auditoría, no fuente principal vigente.


---

## 16. Criterio de entrega Odoo.sh

Desde v176, el criterio principal es instalación limpia en Odoo.sh.

Cada entrega debe evitar depender de XMLID históricos, vistas antiguas o addons
opcionales no declarados. El auditor estático se ejecuta con:

```text
python tools/validate_clean_install.py
```


---

## 17. Ajustes funcionales v177

- Se retira el catálogo de Código presupuestal CUN: Vicerrectorías, Áreas,
  Proyectos, Grupos y Códigos presupuestales.
- En las líneas CPE se eliminan Fondo, Función, Rubro, Secuencia y Código
  presupuestal. Se conservan Presupuesto aprobado incluido IVA y Centro de costo.
- Sectores económicos pueden crearse y editarse desde Configuración.
- Categorías de proveedor distinguen claramente Categoría y Subcategoría.
- IVA de propuestas CUN usa un grupo/etiqueta independiente por porcentaje para
  que los totales de la OC presenten cada impuesto correctamente.
- El Contrato de compra abierto desde una OC CUN usa una vista controlada sin
  Nueva cotización ni Cerrar.
- Acta Inicial requiere Contrato confirmado.
- Crear factura exige: OC confirmada, OC enviada al proveedor, cantidad recibida
  y Actas seleccionadas completamente firmadas.
- La Justificación de la Requisición muestra una alerta visible en borrador.


---

## 18. Fuente de proveedores en cotización — v178

El maestro operativo de proveedores es el estándar de Odoo (`res.partner`).

```text
Proveedor existente
→ se selecciona directamente del maestro nativo de Odoo
→ res.partner con supplier_rank > 0

Proveedor nuevo
→ se utiliza solo cuando todavía no existe como proveedor en Odoo
→ participa como candidato externo
→ si resulta ganador, pasa por registro/aprobación CUN
→ al aprobarse queda creado/vinculado como proveedor nativo de Odoo
```

El Gestor de Proveedores CUN no constituye un catálogo paralelo para seleccionar
proveedores existentes. Su función es gestionar altas, documentación,
aprobación y cambios de proveedores nuevos.

Si un NIT ingresado como Proveedor nuevo ya existe como proveedor nativo, el
sistema exige utilizarlo como Proveedor existente para evitar duplicados.


---

## 19. Portal y proveedor nativo — v179

Se separan dos conceptos:

```text
Proveedor operativo
= res.partner activo con supplier_rank > 0

Proveedor CUN aprobado
= proveedor operativo que además tiene expediente CUN aprobado
```

El primero es suficiente para participar en compras, cotizaciones, adjudicación
y RFQ/OC.

Si ese proveedor nativo tiene un usuario del grupo Portal, se presenta el
Portal de Proveedores CUN en lugar del Portal genérico.

No se crea automáticamente un usuario Portal a todos los proveedores nativos.
El acceso Portal sigue siendo una credencial separada:

- proveedor sin usuario Portal: puede ser usado en compras y recibir enlaces
  seguros de cotización;
- proveedor con usuario Portal: accede al Portal de Proveedores CUN;
- proveedor nuevo aprobado por el Gestor CUN: se crea/vincula como proveedor
  nativo y se mantiene el aprovisionamiento de acceso Portal existente.

Para proveedores nativos que no tienen un expediente CUN histórico, el Portal
permite operación (cotizaciones, órdenes, Actas, facturas y datos básicos), pero
las Solicitudes de cambio de categorías/tributaria/bancaria/documentos quedan
deshabilitadas hasta existir un expediente CUN aprobado.


---

## 20. Cotización asistida por PDF del proveedor — v180

El formulario de cotización se mantiene como fuente estructurada y oficial.

El proveedor puede adjuntar opcionalmente su propio PDF comercial para:

- conservar el documento original como evidencia;
- visualizarlo posteriormente;
- intentar precargar precio unitario, IVA y algunas condiciones identificables;
- reducir digitación manual.

Separación obligatoria:

```text
PDF original del proveedor
→ soporte / evidencia / ayuda de precarga
→ NO entra al Comparador Cotizador
→ NO usa proposal_storage_key
→ NO sustituye el PDF oficial CUN

Formulario estructurado revisado y enviado
→ fuente oficial
→ genera PDF oficial CUN
→ alimenta Comparador Cotizador / adjudicación
```

La precarga es de mejor esfuerzo y siempre requiere revisión del proveedor.

También se reorganizó visualmente el formulario en cinco pasos:

1. Condiciones solicitadas por la CUN.
2. PDF original opcional.
3. Detalle económico.
4. Condiciones comerciales.
5. Revisión y envío.


---

## 21. Condiciones comerciales opcionales — v181

Las condiciones comerciales del formulario del proveedor son opcionales por
defecto porque no todas las compras requieren garantía, centro de servicio,
transporte, mantenimiento u otras condiciones adicionales.

Reglas vigentes:

- Precio unitario por ítem: obligatorio.
- IVA: admite 0 a 100.
- Validez de oferta: opcional, excepto cuando la CUN define una validez mínima.
- Garantía: opcional, excepto cuando la CUN define una garantía mínima.
- Forma de pago: opcional.
- Plazo de entrega: opcional.
- Transporte/cargue/descargue: opcional.
- Tipo y cobertura de garantía: opcionales.
- Centro de servicio: opcional.
- Mantenimiento preventivo: opcional.
- Distribuidor autorizado: opcional.
- Si se selecciona Tipo de garantía = Otra, debe indicarse cuál.

Se retiró del Portal la explicación técnica sobre el uso interno del PDF del
proveedor. El documento continúa almacenándose de forma separada y no cambia la
arquitectura del Comparador Cotizador.


---

## 22. Condiciones comerciales y UX — v182

Todas las condiciones comerciales ofrecidas por el proveedor son opcionales.
Los valores de validez y garantía configurados por Compras son referencias CUN
y no bloquean el envío.

Solo existe una dependencia:

```text
Tipo de garantía = Otra
→ se abre un modal
→ el proveedor describe cuál es
```

Los cinco bloques principales de la cotización pueden contraerse y expandirse.


---

## 23. PDF modal, facturas y comparador — v183

- PDF oficial CUN y PDF original del proveedor se visualizan en modal para
  mantener al usuario dentro del flujo.
- En Portal/external quotation los PDF se abren en un visor modal embebido.
- En backend ambos PDF usan el visor interno CUN en modal.
- Portal de facturas diferencia visualmente `Pago parcial` cuando Odoo reporta
  `payment_state = partial`.
- La columna opcional de account_payment se rotula `Próxima cuota`; si está
  vencida se indica `Vencida`. Las columnas opcionales sin contenido se ocultan.
- El Comparador incorpora plazo de entrega, validez, forma de pago, garantía y
  transporte, además de datos nativos del proveedor en Odoo: tipo de proveedor,
  NIT, ubicación, número de OC previas y fecha de última OC.
- Para propuestas estructuradas no se presenta la confianza como extracción PDF;
  se identifica como `Dato estructurado`. Para propuestas históricas se conserva
  la confianza real de extracción.


---

## 24. Hotfix comparador — v184

El resumen comercial y el contexto nativo de Odoo ya no utilizan un modelo
Transient auxiliar.

Motivo: la v183 añadió ACL para
`cun.requisition.price.comparison.provider.line` y una instalación/upgrade podía
fallar si ese modelo temporal no estaba sincronizado todavía en `ir.model`.

El comparador conserva la misma información directamente dentro de
`comparison_html`:

- entrega;
- validez;
- forma de pago;
- transporte;
- garantía;
- tipo de proveedor;
- NIT/documento;
- ubicación Odoo;
- número de OC previas;
- fecha de última OC.

No cambia la adjudicación ni la selección del ganador.


---

## 25. Ajustes visuales v185

### Portal de facturas

`Estado` y `Próxima cuota` son columnas independientes. Cuando Odoo genera
celdas de cuotas sin encabezado, el frontend crea el encabezado visual faltante.

Ejemplo:

```text
Saldo por pagar | Estado          | Próxima cuota
$ 41.073,73     | En espera pago  | $ 10.268,43
                                  | Vencida
```

### Comparador Cotizador

Se corrige una mezcla de `str` y `markupsafe.Markup` que escapaba literalmente
una fila HTML de `Contexto nativo de Odoo`.

### Lista de Requisiciones

El estado `Requiere mi acción` ya no pinta toda la fila de rojo. Los colores se
usan únicamente en badges de estado para mantener legibilidad.


---

## 26. Tabla de facturas estable — v186

La estructura de la tabla ya no se deduce con JavaScript.

QWeb define explícitamente:

1. Factura #
2. Fecha de factura
3. Fecha de vencimiento
4. Saldo por pagar
5. Estado
6. Próxima cuota
7. Acción, únicamente cuando corresponda al flujo nativo de pago.

`Pago parcial` se obtiene de `invoice.payment_state == 'partial'`.

`Próxima cuota` usa `invoice_data` de Odoo. El módulo no recalcula cuotas ni
modifica pagos.


---

## 27. Gestión de proveedor nativo, Actas y reapertura selectiva — v187

- El snapshot JSON técnico del contacto se presenta formateado y legible.
- Un proveedor nativo sin expediente CUN puede crear/vincular un expediente base de gestión sin crear otro `res.partner`.
- Desde Portal, el expediente base se crea de forma diferida al iniciar la primera solicitud de cambio.
- La pestaña Actas funciona también con cero registros y no depende de un expediente de proveedor.
- El visor PDF suspende visualmente el modal anterior y lo restaura al cerrar el PDF.
- Reabrir recepción/adjudicación exige seleccionar explícitamente qué proveedores pueden volver a cotizar.
- Los proveedores no seleccionados conservan su propuesta y quedan cerrados para nuevas versiones durante esa reapertura.
