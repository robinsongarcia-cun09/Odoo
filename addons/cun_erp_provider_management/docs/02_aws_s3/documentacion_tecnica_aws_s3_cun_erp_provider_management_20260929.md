# Documentación Técnica AWS S3 para Objetos

# Documentación Técnica de Almacenamiento AWS S3 — CUN Provider Management

| **Versión** | **Fecha** | **Autor** | **Descripción** |
| --- | --- | --- | --- |
| 1.0 | 2026-09-29 | Desarrollo Full Stack CUN | Documento técnico AWS S3 del módulo `cun_erp_provider_management` |

---

## 1. Introducción

El módulo `cun_erp_provider_management` utiliza Amazon S3 como almacenamiento físico de documentos de proveedores, propuestas de cotización, Actas CUN y firmas. Odoo conserva la metadata y la trazabilidad funcional, mientras AWS S3 conserva el binario.

Arquitectura vigente:

```text
Portal / Backend Odoo
→ services/s3_service.py
→ boto3
→ AWS S3
```

La configuración funcional se administra desde Odoo mediante el modelo `cun.s3.configuration`.

Esta documentación adopta como obligatoria la política institucional de nomenclatura de objetos. El estándar objetivo para nuevas claves es:

```text
/{id_entidad_opaco}/{rol}/{modulo}/{id_solicitud}/{fecha_utc}/{objeto}
```

La versión 19.0.8.19.26 aún conserva claves heredadas en algunos flujos. Este documento distingue entre implementación vigente y nomenclatura objetivo obligatoria; no afirma que las claves heredadas ya hayan sido migradas.

---

## 2. Objetivo

Definir cómo se configura, protege, utiliza y documenta AWS S3 dentro de `cun_erp_provider_management`, garantizando:

- **Consistencia**: una sola puerta de entrada técnica mediante `CunS3Service`.
- **Seguridad**: las credenciales no se almacenan en texto plano y la clave maestra queda fuera de PostgreSQL.
- **Trazabilidad**: Odoo conserva bucket, clave, nombre, MIME, tamaño, estados y relaciones funcionales.
- **Interoperabilidad**: uso directo de `boto3` y URLs prefirmadas.
- **Gobernanza**: nuevas claves deberán cumplir la nomenclatura institucional.
- **Compatibilidad**: los objetos existentes continúan siendo accesibles mediante sus `storage_key` actuales.

---

## 3. Alcance

Aplica a los objetos AWS S3 gestionados por este módulo, incluyendo:

- documentos de onboarding de proveedor;
- RUT, documento de identidad y referencia bancaria;
- documentos de solicitudes de cambio;
- propuestas PDF de cotización;
- Acta Inicial;
- Acta Final;
- firmas manuscritas CUN y proveedor;
- objetos técnicos de prueba de conexión.

Componentes técnicos incluidos:

```text
services/s3_service.py
services/credential_crypto.py
models/cun_s3_configuration.py
models/cun_erp_provider_document.py
models/cun_erp_provider_change_document.py
models/cun_requisition_quotation.py
models/cun_purchase_act.py
controllers/provider_registration.py
controllers/provider_portal.py
```

No se documentan como almacenamiento S3 los adjuntos estándar de Odoo que no pasen por `CunS3Service`.

---

## 4. Definiciones

- **AWS S3**: servicio de almacenamiento de objetos usado para conservar archivos binarios del módulo.
- **Bucket**: contenedor S3 configurado en `cun.s3.configuration`.
- **Clave / Key**: identificador completo del objeto dentro del bucket.
- **Metadata Odoo**: información persistida en PostgreSQL para localizar y auditar un objeto.
- **`storage_key`**: clave S3 almacenada en los modelos documentales.
- **`s3_bucket`**: bucket asociado al objeto cuando se requiere persistirlo explícitamente.
- **URL prefirmada**: URL temporal generada por `boto3` para visualizar o descargar un objeto sin hacerlo público.
- **Credenciales administradas**: Access Key / Secret Key cifradas en PostgreSQL.
- **IAM Role / cadena estándar**: modo en que `boto3` obtiene credenciales desde el entorno de ejecución.
- **`CUN_CREDENTIALS_MASTER_KEY`**: clave Fernet externa a PostgreSQL usada para cifrar y descifrar credenciales administradas.
- **ID entidad opaco**: identificador técnico que no expone NIT, cédula, nombre o información sensible; por ejemplo `partner_94`.
- **Fecha UTC**: marca temporal `YYYYMMDDThhmmssZ`.
- **Objeto**: nombre final del archivo con extensión en minúsculas.

---

## 5. Estructura de Nomenclatura (Jerarquía de Carpetas)

Todos los nuevos objetos S3 del proyecto deberán seguir:

```text
/{ID entidad opaco}/{Rol}/{Módulo}/{ID_Solicitud}/{Fecha}/{Objeto}
```

### Descripción de cada nivel:

| **Nivel** | **Componente** | **Descripción** | **Ejemplo** |
| --- | --- | --- | --- |
| 1 | ID entidad opaco | Identificador interno sin NIT, cédula o nombre. | `partner_94` |
| 2 | Rol | Rol funcional relacionado con el objeto. | `proveedor` |
| 3 | Módulo | Categoría autorizada del proyecto. | `cotizaciones_cun` |
| 4 | ID Solicitud | Consecutivo funcional normalizado en minúsculas. | `cpe00057` |
| 5 | Fecha | Marca UTC `YYYYMMDDThhmmssZ`. | `20260929T141500Z` |
| 6 | Objeto | Archivo final con nombre seguro y extensión en minúsculas. | `propuesta_v1.pdf` |

Ejemplos objetivo:

```text
/partner_94/proveedor/proveedores_cun/cun_prov_00001/20260929T140000Z/rut.pdf
/partner_94/proveedor/cotizaciones_cun/cpe00057/20260929T141500Z/propuesta_v1.pdf
/partner_94/proveedor/actas_cun/p00032/20260929T150000Z/acta_final.pdf
/partner_94/proveedor/actas_cun/p00032/20260929T150500Z/firma_proveedor.png
```

### Estado actual v166

La implementación vigente todavía genera algunas claves heredadas, por ejemplo:

```text
proveedores/{vat}/registro_temporal/{archivo}
proveedores/{vat}/cambios/{solicitud}/{archivo}
cotizaciones/{cpe}/{tipo}_{vat}/{archivo}
ordenes_compra/{po}/actas/{tipo}/{archivo}
```

Estas claves siguen siendo válidas técnicamente, pero no representan el estándar objetivo porque pueden contener identificadores personales, mayúsculas o jerarquías diferentes.

No se realizará movimiento automático de objetos históricos únicamente por documentación. La migración deberá ser diseñada y validada antes de modificar claves ya persistidas.

---

## 6. Reglas para Nombres de Carpetas (Prefijos)

| **Regla** | **Descripción** | **Ejemplo válido** |
| --- | --- | --- |
| Longitud | Entre 3 y 63 caracteres por segmento. | `cotizaciones_cun` |
| Caracteres | Solo `a-z`, `0-9` y `_`. | `partner_94` |
| Minúsculas | Todos los prefijos nuevos se normalizan a minúsculas. | `actas_cun` |
| Sin espacios | Reemplazar espacios por `_`. | `ordenes_compra` |
| Sin tildes/eñes | Normalizar caracteres antes de construir la clave. | `documento_identidad` |
| Sin datos sensibles | No usar NIT, cédula, nombre o correo como prefijo. | `partner_94` |
| ID solicitud | Normalizar consecutivos funcionales a minúsculas. | `cpe00057` |
| Fecha | Usar UTC `YYYYMMDDThhmmssZ`. | `20260929T150000Z` |

Para los objetos de negocio nuevos, `CunS3Service.build_cun_object_key()` es el constructor normativo. Aplica los seis niveles corporativos, normaliza segmentos y limita la clave completa a 255 caracteres. **El código de módulo es abierto**: cualquier addon de Odoo puede reutilizar el servicio pasando su propio `module_code`, sin modificar `cun_erp_provider_management` ni desplegar una nueva lista blanca. `build_key()` se conserva únicamente para rutas técnicas/históricas ya existentes.

---

## 7. Reglas para Nombres de Objetos (Archivos)

| **Regla** | **Descripción** | **Ejemplo válido** |
| --- | --- | --- |
| Caracteres seguros | Letras minúsculas, números, `_` y un punto para la extensión. | `acta_final.pdf` |
| Sin datos personales | No incluir NIT, cédula, nombres o correos. | `rut.pdf` |
| Versión | Cuando aplique, usar sufijo controlado. | `propuesta_v2.pdf` |
| Fecha en nombre | Solo si es necesaria; formato `YYYYMMDD`. | `comparador_20260929.pdf` |
| Extensión | Siempre en minúsculas. | `.pdf`, `.png` |
| Unicidad | La unicidad principal debe provenir de la jerarquía y fecha UTC. | `firma_cun.png` |
| Clave completa | Debe permanecer dentro del límite institucional de 255 caracteres. | — |

Objetos autorizados/recomendados para este módulo:

```text
rut.pdf
documento_identidad.pdf
certificacion_bancaria.pdf
propuesta_v1.pdf
comparador_cotizador.pdf
orden_compra.pdf
acta_inicial.pdf
acta_final.pdf
firma_cun.png
firma_proveedor.png
odoo_healthcheck.txt
```

---

## 8. Diccionario base de módulos y extensibilidad

| **Módulo** | **Descripción** |
| --- | --- |
| `proveedores_cun` | Documentación de registro, actualización y perfil del proveedor. |
| `cotizaciones_cun` | Propuestas económicas y documentos asociados al proceso de cotización. |
| `comparador_cotizador` | Evidencia de comparación de propuestas y adjudicación. |
| `ordenes_compra_cun` | Documentos vinculados a la Orden de compra. |
| `actas_cun` | Acta Inicial, Acta Final y firmas. |
| `aws_s3` | Objetos técnicos de operación o healthcheck. |

Los nombres de módulos deben escribirse en minúsculas, sin espacios, sin tildes y utilizando `_` cuando sea necesario. Esta tabla es un **catálogo base/recomendado**, no una lista cerrada del código. Otros addons pueden usar, por ejemplo, `inventario`, `rrhh`, `nomina`, `contabilidad`, `facturacion`, `crm`, `mantenimiento` o cualquier otro namespace funcional; `build_cun_object_key()` lo normaliza y conserva la misma jerarquía corporativa.

---

## 8.1. Reutilización desde cualquier addon Odoo

Un módulo externo solo debe declarar dependencia de `cun_erp_provider_management` y reutilizar la API pública:

```python
from odoo.addons.cun_erp_provider_management.services import CunS3Service

service = CunS3Service(self.env)
entity_id = service.opaque_entity_id("product", self._name, self.id)
key = service.build_cun_object_key(
    entity_id=entity_id,
    role="catalogo",
    module_code="inventario",
    request_id=f"product_{self.id}",
    object_name="ficha_tecnica.pdf",
)
service.upload_bytes(key, pdf_bytes, content_type="application/pdf")
```

No se debe importar ni duplicar credenciales AWS en el módulo consumidor. La configuración, cifrado, bucket, región y autenticación siguen centralizados en `CunS3Service`. El módulo consumidor decide qué objetos puntuales envía a S3 y conserva sus reglas de acceso Odoo.

Ejemplos de namespaces válidos sin cambios en este addon:

```text
inventario
productos
rrhh
nomina
contabilidad
facturacion
crm
mantenimiento
biblioteca
```

---

## 9. Seguridad y Cumplimiento

### Autenticación

`CunS3Service` soporta dos modos:

1. `managed`: credenciales AWS cifradas en PostgreSQL.
2. `environment`: IAM Role / cadena estándar de credenciales de `boto3`.

### Cifrado

En modo `managed`:

```text
credencial escrita por administrador
→ Fernet
→ CUN_CREDENTIALS_MASTER_KEY
→ ciphertext en PostgreSQL
→ descifrado solo en memoria
→ boto3
```

Nunca se debe guardar `CUN_CREDENTIALS_MASTER_KEY` en PostgreSQL, Git, documentación o una pantalla de Odoo.

### Rol Odoo

Grupo:

```text
Administrador AWS S3 CUN
```

Solo este grupo puede modificar configuración, reemplazar/eliminar credenciales y ejecutar `Probar conexión`.

### URLs temporales

`presigned_expires` se limita entre 60 y 3600 segundos. El valor por defecto es 360 segundos.

### Datos que no deben aparecer en claves nuevas

- NIT;
- cédula;
- pasaporte;
- nombre completo;
- correo;
- datos financieros;
- secretos AWS.

Usar identificadores opacos como `partner_94`, `application_321` o códigos internos equivalentes.

### Dependencias

Runtime Python:

```text
boto3
cryptography
```

No se declaran como dependencia dura del manifest para no bloquear la actualización del addon antes de que Infraestructura prepare el entorno.

---

## 10. Ejemplos

### Configuración segura

```text
Ajustes
→ Integraciones CUN
→ Almacenamiento AWS S3 CUN
```

Modo administrado:

```text
Bucket
Región
Duración URL temporal
Access Key cifrada
Secret Key cifrada
Session Token cifrado, si aplica
```

Clave externa:

```text
CUN_CREDENTIALS_MASTER_KEY
```

### Probar conexión

Objeto técnico vigente:

```text
_cun_healthcheck/odoo_<uuid>.txt
```

Operaciones:

```text
PUT
GET
DELETE
HEAD
```

Resultado esperado:

```text
Conexión AWS S3 correcta.
Escritura, lectura y eliminación verificadas.
```

### Ejemplos de rutas objetivo

| **Tipo de objeto** | **Ruta completa objetivo** |
| --- | --- |
| RUT | `/partner_94/proveedor/proveedores_cun/cun_prov_00001/20260929T140000Z/rut.pdf` |
| Propuesta | `/partner_94/proveedor/cotizaciones_cun/cpe00057/20260929T141500Z/propuesta_v1.pdf` |
| Acta Inicial | `/partner_94/proveedor/actas_cun/p00032/20260929T150000Z/acta_inicial.pdf` |
| Acta Final | `/partner_94/proveedor/actas_cun/p00032/20260929T160000Z/acta_final.pdf` |
| Firma CUN | `/partner_94/proveedor/actas_cun/p00032/20260929T150100Z/firma_cun.png` |
| Firma proveedor | `/partner_94/proveedor/actas_cun/p00032/20260929T150500Z/firma_proveedor.png` |

### Ejemplos actuales que deben considerarse heredados

| **Actual / heredado** | **Observación** | **Objetivo** |
| --- | --- | --- |
| `proveedores/900123456/registro_temporal/RUT_ABCD.PDF` | Expone identificador y usa mayúsculas. | `partner_94/proveedor/proveedores_cun/cun_prov_00001/.../rut.pdf` |
| `cotizaciones/CPE00057/internal_900123456/propuesta_v1_ABCD.pdf` | Expone identificador y tiene prefijos fuera del estándar. | `partner_94/proveedor/cotizaciones_cun/cpe00057/.../propuesta_v1.pdf` |
| `ordenes_compra/P00032/actas/final/final_firmada_ABCD.pdf` | Estructura histórica distinta. | `partner_94/proveedor/actas_cun/p00032/.../acta_final.pdf` |

---

## 11. Cumplimiento y Responsabilidades

El incumplimiento puede generar:

- claves difíciles de automatizar;
- exposición de datos personales;
- duplicidad de objetos;
- pérdida de trazabilidad;
- incompatibilidad con integraciones futuras.

Responsabilidades:

- **Desarrollo CUN**: construir nuevas claves de acuerdo con la política y mantener metadata Odoo.
- **Administrador AWS S3 CUN**: administrar configuración y validar conectividad.
- **Infraestructura**: custodiar `CUN_CREDENTIALS_MASTER_KEY`, IAM Role y dependencias del runtime.
- **Gobierno de datos / seguridad**: aprobar excepciones y revisar exposición de información.
- **Usuarios funcionales**: no deben conocer ni manipular claves S3 directamente.

Las claves heredadas no se deben renombrar manualmente en el bucket porque Odoo conserva `storage_key` en PostgreSQL. Cualquier migración debe actualizar objeto y metadata de forma transaccional y validada.

---

## 12. Revisión y Actualización

Este documento debe revisarse cuando ocurra cualquiera de los siguientes eventos:

- cambio de bucket o región;
- cambio del método de autenticación;
- modificación de `CunS3Service`;
- incorporación de un nuevo tipo documental;
- migración de claves heredadas;
- cambio de la política institucional de nomenclatura;
- cambio de versión mayor del módulo.

### Estado de implementación

Versión documentada:

```text
cun_erp_provider_management
19.0.8.19.26
```

Pendiente técnico identificado:

```text
normalizar la generación de nuevas storage_key
para cumplir completamente la jerarquía institucional
sin mover automáticamente objetos históricos.
```

La compatibilidad con `storage_key` existentes debe conservarse durante cualquier transición.

---

## 13. Referencias

- Política de Nomenclatura de Archivos para Almacenes de Objetos — CUN.
- `docs/INTEGRACION_AWS_S3_DIRECTA.md`.
- `docs/CONFIGURACION_SEGURA_AWS_S3_DESDE_ODOO.md`.
- `services/s3_service.py`.
- `services/credential_crypto.py`.
- `models/cun_s3_configuration.py`.
- AWS S3 Object Key Naming Guidelines.
- ISO 8601.

---

| **Elaborado por** | **Revisado por** | **Aprobado por** |
| --- | --- | --- |
| Desarrollo Full Stack CUN |  |  |
| Fecha: 2026-09-29 | Fecha: | Fecha: |
