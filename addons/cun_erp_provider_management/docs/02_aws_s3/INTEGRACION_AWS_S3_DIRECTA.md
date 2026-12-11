# Integración AWS S3 directa — Odoo 19 CUN

> Documento técnico canónico AWS S3 con la estructura institucional obligatoria: `docs/documentacion_tecnica_aws_s3_cun_erp_provider_management_20260929.docx`. La fuente mantenible está en `docs/documentacion_tecnica_aws_s3_cun_erp_provider_management_20260929.md`.

## Arquitectura vigente

```text
Portal / Backend Odoo
→ services/s3_service.py
→ boto3
→ AWS S3
```

No se consumen los endpoints intermedios `/api/v1/s3/*`.

## Configuración

La configuración funcional está centralizada en:

```text
Almacenamiento AWS S3 CUN
```

El servicio soporta:

1. Credenciales administradas en Odoo y cifradas.
2. IAM Role / cadena estándar de boto3.

Para el modo administrado, la master key permanece fuera de PostgreSQL:

```text
CUN_CREDENTIALS_MASTER_KEY
```

Ver:

```text
docs/CONFIGURACION_SEGURA_AWS_S3_DESDE_ODOO.md
```

## Operaciones centralizadas

```text
build_key
upload_bytes
generate_download_url
delete
exists
test_connection
```

## Persistencia documental

AWS S3 conserva el archivo físico.

Odoo conserva únicamente metadata, por ejemplo:

```text
storage_key
bucket
filename
mime_type
size
```

## Compatibilidad

Las `storage_key` existentes continúan siendo válidas. El cambio de credenciales
no exige mover archivos ni alterar la metadata documental.

## Flujos que usan el servicio

- documentos de onboarding;
- registro público;
- solicitudes de cambio;
- migración / validación de keys;
- propuestas PDF de cotización;
- futuras evidencias documentales del flujo de compras.


## Dependencias de ejecución

Requeridas en el Python/venv que ejecuta Odoo:

```text
boto3
cryptography
```

No son dependencias duras del manifest desde `19.0.8.11.1`, para evitar
bloquear la actualización del addon cuando Infraestructura todavía no ha
preparado el runtime.

Producción `.sh`: ver:

```text
docs/02_aws_s3/examples/start_odoo_prod_with_s3.sh.example
```
