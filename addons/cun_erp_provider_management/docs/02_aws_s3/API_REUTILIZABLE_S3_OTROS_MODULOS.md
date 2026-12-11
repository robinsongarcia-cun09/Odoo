# API S3 reutilizable para otros módulos Odoo

Versión de referencia: `19.0.8.19.78`.

## Objetivo

`CunS3Service` es una infraestructura compartida. Cualquier addon Odoo puede utilizar la misma configuración AWS S3 sin duplicar credenciales ni modificar este módulo para registrar un nuevo namespace.

## Dependencia

En el `__manifest__.py` del módulo consumidor:

```python
"depends": ["cun_erp_provider_management"],
```

## Importación

```python
from odoo.addons.cun_erp_provider_management.services import CunS3Error, CunS3Service
```

## Ejemplo PDF de Inventario

```python
service = CunS3Service(self.env)
entity_id = service.opaque_entity_id("product", "product.template", product.id)
key = service.build_cun_object_key(
    entity_id=entity_id,
    role="catalogo",
    module_code="inventario",
    request_id=f"product_{product.id}",
    object_name="ficha_tecnica.pdf",
)
service.upload_bytes(key, content, content_type="application/pdf")
```

## Ejemplo documento RRHH

```python
entity_id = service.opaque_entity_id("employee", "hr.employee", employee.id)
key = service.build_cun_object_key(
    entity_id=entity_id,
    role="empleado",
    module_code="rrhh",
    request_id=f"employee_{employee.id}",
    object_name="documento_laboral.pdf",
)
```

## Reglas

- `module_code` es abierto y se normaliza a minúsculas ASCII con `_`.
- No incluir PII en `entity_id`, `request_id` ni `object_name`.
- Para entidades Odoo usar preferiblemente `opaque_entity_id()`.
- No duplicar credenciales AWS en el addon consumidor.
- No interceptar globalmente `ir.attachment`; subir únicamente objetos definidos por el proceso consumidor.
