# CUN ERP Provider Management — Odoo 19

Módulo único CUN para gestionar el ciclo de proveedores y la integración del proceso de requisición de compras con Odoo estándar.

```text
Addon:
cun_erp_provider_management

Odoo:
19 Enterprise

Principio:
extender estándar Odoo, no modificar core, no duplicar procesos.
```

## Versión candidata actual — 19.0.8.20.137 (10/12/2026)

- **Roles simplificados para Compras CUN:** un selector visible «Gestión operativa de compras CUN → Responsable de compras CUN» agrupa cotización, adjudicación y firma de actas sin modificar sus reglas de aprobación y asignación.
- **Requisición y aprobadores:** se conserva el flujo nativo de `approval.request` y su jerarquía. Ser responsable de compras **no** concede aprobación integral de la requisición ni permite sustituir aprobadores.
- **Separación de funciones:** Contabilidad CUN, aprobación de proveedores, administración AWS S3 y Gestor integral CUN continúan separados. Recepciones físicas requieren el permiso nativo de Inventario; el rol de Compras no lo concede por defecto.
- **Compatibilidad de seguridad:** se conservan los XML IDs técnicos anteriores, ACL y reglas; los usuarios con roles anteriores no son promovidos automáticamente al nuevo rol. Se revisaron búsquedas de usuarios elegibles para usar `all_group_ids` en Odoo 19.
- **Migración controlada:** asignar el nuevo rol **únicamente** a los responsables designados. Revisar roles históricos directamente asignados para evitar permisos antiguos persistentes.
- No se modificaron `no_reset_password=True`, contratos, S3, recepciones ni facturación.
- **QA pendiente:** actualización sobre copia de base y pruebas de asignación Round-Robin, validación de adjudicación, firma CUN y usuarios administradores sin rol.

## Antecedente de facturación — 19.0.8.20.131 (30/11/2026)

- **Compras / factura:** corregido `RPC_ERROR` al cancelar factura; Odoo 19 no tiene `_compute_qty_to_invoice` ni `_compute_invoice_status`. Indicador informativo CUN distingue borrador, parcial, contabilizada y cancelada; **no modifica** el estado de facturación nativo ni el flujo de contabilidad.
- **Evaluaciones CUN:** etiqueta visual en español, evaluación de cierre diligenciada conservada aunque se cancele la factura.
- **QA y explicación técnica:** `docs/01_actual/FACTURACION_CUN_19_0_8_20_131.md`.
- Migración CUN: tercera pestaña **Ubicaciones pendientes** (incluye falta de país/estado con resultado real de Odoo) y exportación del **diagnóstico completo**; sin alterar decisiones de carga ni datos fiscales.
- Entrega de Excel con 4 hojas fuente preservadas + prevalidación y lista de 120 ubicaciones pendientes (96 sin país, 24 extranjeros sin estado); las filas con país ausente requieren corrección.
- Inventario CUN: `Números de serie` muestra el serial real y `REQUERIDO` en rojo si aún faltan seriales.
- Recepciones de bienes canceladas: acción explícita `Generar nueva recepción` desde la OC o el recibo cancelado; usa la generación nativa de `purchase_stock` (sin reabrir ni alterar documentos cancelados).
- Evaluaciones CUN: la cancelación de factura/recibo puede anular únicamente evaluaciones dependientes del evento; no se borran respuestas históricas (snapshot de auditoría en chatter); nueva evidencia reactiva la encuesta existente para volverla a diligenciar.
- Proveedor: pestaña `Evaluaciones CUN`, calificación histórica y número de OC evaluadas en lista, con permisos originales.
- Documentación vigente y QA en `docs/01_actual/documentacion_actual_cun_erp_provider_management_20261006.md`.

**Antes de producción:** probar actualización y todos los casos de QA en Odoo 19 local, con copia de base y contrato de prueba. No se han ejecutado pruebas en Odoo dentro de este entorno de empaquetado.

## Alcance funcional activo

### Proveedores CUN

```text
Registro público de proveedor
→ solicitud
→ revisión
→ aprobación/rechazo
→ creación/reutilización de res.partner
→ usuario Portal
```

Incluye:

- categorías y subcategorías CUN;
- información tributaria y bancaria;
- documentos almacenados físicamente en S3;
- Portal del proveedor;
- solicitudes de cambio;
- migración XLSX y XML/XSD;
- trazabilidad, correos, actividades y chatter.

### Requisición de compras CUN

Usa el modelo estándar:

```text
approval.request
```

con categoría:

```text
Requisición de compras
```

y conserva consecutivo:

```text
CPE00001, CPE00002, ...
```

La requisición incluye:

- solicitante y jerarquía desde Empleados;
- jefe inmediato;
- Vicerrectoría y Vicerrector(a);
- Sede, CUNAD y CeCo;
- bienes/servicios;
- validación técnica cuando aplica;
- productos o ítems todavía no catalogados;
- presupuesto aprobado;
- centro de costo analítico;
- justificación, observaciones y condiciones especiales.

### Aprobaciones

La aprobación usa Odoo Approvals estándar.

Aprobadores automáticos CPE:

```text
Jefe inmediato
Vicerrector(a)
Gerentes de áreas técnicas seleccionadas
```

Los aprobadores configurados por administrador son adicionales.

Desde Compras existen accesos al mismo `approval.request`; no se crean copias.

CeCo usa:

```text
account.analytic.account
```

## Integración con Compras

La aplicación Compras puede acceder a:

```text
Requisiciones de compras
Proveedores CUN
```

Los accesos reutilizan los mismos registros del addon y de Odoo estándar.

Flujo de Compras CUN:

```text
Requisición aprobada
→ asignación automática Round-Robin a Cotizador CUN
→ Asignada a cotizador
→ gestión de cotización
→ propuestas
→ proveedor ganador
→ onboarding si el ganador no está registrado
→ RFQ estándar Odoo
→ Orden de compra
```

La asignación Round-Robin está validada. La fase de cotización ya permite
configurar fecha límite, invitar proveedores CUN aprobados o candidatos externos,
recibir propuestas económicas por línea y almacenar sus PDF en S3 sin crear
todavía RFQ ni Orden de compra.

### Gestor integral CUN

Desde `19.0.8.19.9` existe el rol **Gestor integral CUN** como alternativa
operativa para escenarios donde una sola persona deba ejecutar todo el flujo.

Desde `19.0.8.19.10`, además, este rol funciona como **excepción supervisora**:
puede continuar una CPE de otra persona aunque tenga Cotizador/Validador
distintos, sin reasignar esos responsables y conservando la trazabilidad.

Cuando el solicitante tiene este rol:

```text
Crear / radicar CPE
→ aprobar su CPE como único aprobador integral
→ gestionar cotización
→ validar adjudicación
→ aprobar onboarding del proveedor
→ preparar/confirmar Orden de compra
→ gestionar recepción
→ continuar factura/pago
```

Desde `19.0.8.20.134`, el rol integral se asigna **solo de forma explícita**
desde Ajustes → Usuarios, incluso si el usuario es Administrador de Odoo.
La opción «Sin rol integral» deja la CPE en su cadena normal de aprobaciones.
El permiso técnico `base.group_system` no concede la excepción integral CUN.
Las facultades administrativas propias de Odoo no se modifican.

Los privilegios CUN muestran una opción **Sin rol** para poder retirar una
responsabilidad sin crear grupos vacíos.

El detalle operativo de esta fase se controla en:

```text
docs/01_actual/documentacion_actual_cun_erp_provider_management_20261001.md
```

## Reglas técnicas principales

- Un solo addon CUN.
- No modificar core Odoo.
- `purchase.order` y `purchase.order.line` permanecen estándar.
- `approval.request` conserva su estado estándar de aprobación.
- Los estados posteriores de Compras serán CUN y separados del `request_status`.
- Archivos de proveedores/cotizaciones: S3, no binarios permanentes en PostgreSQL.
- Proveedor candidato no registrado no crea `res.partner` hasta completar onboarding.
- Las demás categorías de Approvals no deben cambiar por personalizaciones CPE.

## Documentación

La documentación se organiza por vigencia y propósito:

```text
docs/README.md
docs/01_actual/documentacion_actual_cun_erp_provider_management_20261001.md
docs/02_aws_s3/
docs/03_estandares/
docs/04_operacion/
docs/evidencias/
docs/historico/
```

`docs/01_actual/` es la fuente principal del estado vigente. AWS S3 mantiene su
documentación técnica completa y separada en `docs/02_aws_s3/`. El material de
versiones anteriores se conserva en `docs/historico/` para trazabilidad.

### Almacenamiento AWS S3
Desde `19.0.8.10.0` el addon usa AWS S3 directamente mediante `boto3`; no consume `/api/v1/s3/*`. Desde `19.0.8.11.0`, las credenciales pueden administrarse cifradas desde **Almacenamiento AWS S3 CUN**, restringido al rol **Administrador AWS S3 CUN**; la master key permanece fuera de PostgreSQL. Ver `docs/02_aws_s3/CONFIGURACION_SEGURA_AWS_S3_DESDE_ODOO.md`.

### Credenciales AWS por entorno

Las credenciales no se guardan en Odoo ni dentro del addon. Convención recomendada:

```text
Local:      D:\ODOOENTREPITE19\.env.aws.local
Producción: /etc/odoo/cun-s3.env (o Secret/IAM Role equivalente)
```

Guía de operación y rotación: `docs/02_aws_s3/CONFIGURACION_CREDENCIALES_AWS_S3.md`.


### Dependencias AWS S3

`boto3` y `cryptography` deben instalarse en el Python/venv que ejecuta Odoo.
No se declaran como dependencias duras del manifest para no bloquear upgrades.
Ver `docs/02_aws_s3/CONFIGURACION_SEGURA_AWS_S3_DESDE_ODOO.md`.


### Cotización desde Requisición

La propuesta del proveedor se recibe como **PDF obligatorio + observaciones
opcionales**. El proveedor ve los ítems, unidades y cantidades solicitadas,
pero no diligencia moneda, precios, impuestos, vigencia ni tiempo de entrega
en campos paralelos de Odoo. El PDF comercial es la fuente de revisión del
Cotizador CUN.


### Seguridad de Requisiciones / Cotización

La gestión de proveedores/candidatos de una requisición es visible únicamente
para el Cotizador CUN asignado y Compras Administrador. Solicitantes y
aprobadores conservan el flujo estándar de creación/aprobación sin recibir
permisos sobre registros de cotización.


### Fechas de Requisición

La Fecha de solicitud se asigna automáticamente al crear el borrador y la
Fecha de radicación se registra al enviarlo por primera vez. El usuario no
diligencia manualmente ninguna de las dos.


### Control final de Gestión de cotización

La Requisición puede cancelarse durante la cotización con motivo obligatorio.
El Cotizador asignado puede cancelar y un Gerente/Administrador de Compras
puede además eliminar definitivamente una Requisición cancelada si aún no
existe RFQ/Orden de compra. Invitación, correo y propuesta se presentan
mediante semáforos y cada correo exitoso deja una única tarjeta CUN en chatter.


### Acceso seguro a PDFs de propuestas

Los proveedores/candidatos y Cotizadores autorizados abren las propuestas por
URL temporal AWS S3. Las claves físicas S3 permanecen restringidas; el
Cotizador usa una acción funcional que resuelve esos metadatos únicamente en
servidor.


### Adjudicación de cotización

El Cotizador propone un único ganador, registra justificación y datos
económicos tomados del PDF y selecciona un usuario con rol **Validador de
adjudicación CUN**. El Validador aprueba o devuelve para corrección. Una
adjudicación aprobada solo queda Lista para compra cuando el ganador es un
proveedor CUN aprobado.


### Transición Gestión de cotización → Adjudicación

La adjudicación es una fase visible del Estado de compras, no un segundo flujo
paralelo. El Cotizador primero cierra la recepción de propuestas y luego
prepara la adjudicación. Antes de enviarla al Validador, un Gerente de Compras
puede reabrir la recepción si falta o debe corregirse un PDF.


### Continuidad del candidato externo ganador

El registro de un ganador externo se inicia desde un enlace seguro enviado por
la propia Requisición. La identidad de cotización se reutiliza para evitar que
el usuario registre un NIT diferente. Todo NIT debe incluir un DV válido.
Después de aprobar el proveedor, la Requisición pasa automáticamente a
**Lista para compra** por coincidencia de NIT.


### Sincronización Proveedores CUN ↔ Proveedor Odoo

Una solicitud aprobada y su `res.partner` representan el mismo proveedor.
Nombre, correo, teléfono, dirección, ciudad y sector económico se mantienen
sincronizados en ambos sentidos y todo cambio deja trazabilidad en los dos
chatter. La identidad legal queda protegida después de aprobar.

## Historial de versiones

Las notas detalladas de versiones, hotfixes y cambios visuales se conservaron
sin mezclarlas con la documentación vigente:

```text
docs/historico/actualizaciones/
```

El estado funcional actual se documenta en:

```text
docs/01_actual/documentacion_actual_cun_erp_provider_management_20261001.md
```


### Migración histórica — regularización obligatoria (19.0.8.20.123)

Permite importar proveedores históricos con datos no fiscales pendientes como advertencias; acceso Portal autenticado restringido hasta completar y aprobar el expediente. Consulte `docs/01_actual/migracion_historica_regularizacion_obligatoria_19_0_8_20_123.md`.

### Migración: pestañas de aptos/errores y exportación Excel (19.0.8.20.125)

Consulta paginada de resultados del lote, descarga XLSX segura por grupo y detalle completo de causas. Consulte `docs/01_actual/migracion_resultados_tabs_exportacion_19_0_8_20_125.md`.

## Ajustes Compras CUN v19.0.8.20.128

Detalle funcional y QA: [`docs/01_actual/GAPS_COMPRAS_CUN_19_0_8_20_128.md`](docs/01_actual/GAPS_COMPRAS_CUN_19_0_8_20_128.md). Sin cambios en configuración de contraseñas Portal.


## 19.0.8.20.129 — Actualización obligatoria y PDFs en modal

Ver `docs/01_actual/PORTAL_REGULARIZACION_VISOR_PDF_CUN_19_0_8_20_129.md`.


## Actualización 19.0.8.20.132 — Recepción mixta CUN

La evaluación del área solicitante espera la recepción **completa y firmada** de todos los bienes y servicios de la OC. La recepción nativa `stock.picking` muestra una pestaña informativa «Servicios recibidos CUN» para compras mixtas, sin generar stock para servicios ni alterar contabilidad. Consultar `docs/01_actual/RECEPCION_MIXTA_EVALUACION_CUN_19_0_8_20_132.md`.


## Actualización 19.0.8.20.133 — Evaluación según tipo real de OC

Segunda evaluación disponible tras la recepción firmada **solo de bienes**, **solo de servicios** o **mixta**, según lo que efectivamente incluya la OC. La tabla informativa de servicios no presenta columna redundante de estado. Detalles y casos de prueba en `docs/01_actual/RECEPCIONES_EVALUACION_SEGUN_TIPO_OC_19_0_8_20_133.md`.
