# Documentación funcional y técnica - Proveedores CUN en Odoo 19

**Addon:** `cun_erp_provider_management`  
**Organización:** Corporación Unificada Nacional de Educación Superior - CUN  
**Estado documentado:** 24 de agosto de 2026  
**Versión de paquete:** `19.0.7.0.2`

## 1. Propósito

Centralizar en Odoo 19 el ciclo de registro, aprobación, administración, autoservicio Portal, actualización, migración histórica y futura operación de compras de proveedores CUN.

Odoo se plantea como sistema maestro. El Portal Financiero existente puede coexistir durante la transición.

## 2. Regla del proyecto

Todo se mantiene en un único addon:

`cun_erp_provider_management`

La separación lógica se hace mediante modelos, controllers, views, data, wizard, static y `docs/`, no mediante múltiples addons.

## 3. Alcance implementado

- Onboarding de proveedor.
- Catálogos de sector/categorías/bancos.
- Integración S3.
- Flujo de aprobación.
- Creación/reutilización de proveedor Odoo.
- Acceso Portal.
- Registro público.
- Dashboard proveedor.
- Perfil proveedor.
- Edición controlada de datos básicos.
- Solicitudes de cambio.
- Trazabilidad.
- Migración Excel/XML en fase de validación.

## 4. Estado por bloques

```text
[x] Núcleo solicitudes
[x] Tributaria y bancaria
[x] Documentos S3
[x] Aprobación + proveedor Odoo
[x] Registro público
[x] Portal proveedor
[x] /my/account + trazabilidad
[x] Solicitudes de cambio
[~] Migración XLSX/XML (desarrollada; prueba funcional pendiente)
[ ] Catálogo bienes/servicios CUN
[ ] Aprobaciones CPE-FO02
[ ] Aprobación -> RFQ
[ ] Orden de compra -> Portal
[ ] Facturación/pago
```

## 5. Onboarding

Estados:

`Borrador -> Enviada -> En revisión -> Aprobada / Rechazada / Error de sincronización`

Consecutivo: `CUN-PROV-00001`.

Aprobación:

- crea o reutiliza `res.partner`;
- evita duplicados;
- crea/reutiliza `res.partner.bank`;
- enlaza categorías;
- conserva tributaria;
- enlaza documentos;
- habilita Portal;
- envía correo CUN;
- deja trazabilidad.

## 6. S3

Odoo no almacena permanentemente los PDF.

Servicios utilizados:

- AWS S3 directo mediante `boto3`.
- Credenciales exclusivamente por variables de entorno del servidor.
- Descarga mediante URL prefirmada.
- Eliminación mediante `DeleteObject`.

La `storage_key` es la key exacta del objeto dentro del bucket. Ver `docs/INTEGRACION_AWS_S3_DIRECTA.md`.

## 7. Portal

Proveedor aprobado:

- `/my`: Portal estándar Odoo + resumen CUN.
- `/my/account`: datos básicos.
- `/my/proveedor`: perfil especializado.
- historial `CUN-CAMB`.

Usuario Portal no proveedor:

- conserva `/my` estándar;
- no ve bloques CUN.

## 8. Solicitudes de modificación

Consecutivo `CUN-CAMB-00001`.

Bloques:

- Categorías.
- Tributaria.
- Bancaria.
- Documentos.

Estados:

`Borrador -> Enviada -> En revisión -> Aprobada / Rechazada`

Aprobación aplica cambios y registra antes/después en chatter del contacto.

## 9. Migración

Soporta XLSX y XML/XSD.

Solo `ACTIVO`.

No migrar contraseñas.

Los documentos permanecen en S3.

Debe existir trazabilidad por lote y proveedor.

## 10. Compras - diseño futuro

Punto de entrada: Aprobaciones, categoría `Crear solicitudes de cotización`.

Después de aprobación, Compras selecciona proveedores elegibles y crea RFQ estándar.

No crear modelos paralelos para RFQ, OC, factura o pago.

## 11. Documentos de esta carpeta

- `ARQUITECTURA_Y_DECISIONES.md`
- `MIGRACION_PROVEEDORES.md`
- `PLAN_PRUEBAS_Y_EVIDENCIAS.md`
- `INCIDENCIAS_Y_SOLUCIONES.md`
- `ROADMAP_APROBACIONES_COMPRAS_PAGO.md`
- `DOCUMENTACION_FUNCIONAL_TECNICA_PROVEEDORES_CUN_ODOO19.docx`
- `sql/sql_preflight_demo_compras_cun.sql`
- `evidencias/2026-08-24_odoo_recuperado_v33.png`

## 12. Disciplina de desarrollo

Antes de cada fase:

1. cerrar preguntas funcionales;
2. registrar decisiones;
3. implementar;
4. instalar/actualizar;
5. probar manualmente;
6. guardar evidencia;
7. cerrar fase.

Nunca marcar como terminado basándose solo en compilación estática.

## 13. Comparación asistida de precios desde propuestas PDF

Desde 19.0.8.18.3 el comparador de propuestas no depende de referencias internas de producto.

### Identificación de ítems

Los proveedores externos no conocen ni deben conocer `product.product.default_code` de Odoo. Ese código pertenece al catálogo interno de una base concreta y no es un identificador global de mercado.

El texto mostrado al proveedor y utilizado para asociar una línea del PDF se basa en la descripción comercial de la requisición. Si internamente Odoo muestra un nombre como:

```text
[DESK0005] Escritorio principal
```

al proveedor se presenta:

```text
Escritorio principal
```

La extracción compara descripciones normalizadas y términos significativos. El código interno puede existir en Odoo para gestión interna, pero no forma parte del contrato con el proveedor ni es requisito del PDF.

### Datos extraídos

Por cada producto y propuesta se intenta identificar:

- precio unitario;
- porcentaje de IVA/impuesto;
- total calculado para la cantidad solicitada.

Cuando no existe coincidencia suficiente, el comparador marca el ítem para revisión manual. La selección desde el modal solo precarga la adjudicación; el Cotizador mantiene la responsabilidad de revisar/corregir los valores antes de enviar al Validador.
