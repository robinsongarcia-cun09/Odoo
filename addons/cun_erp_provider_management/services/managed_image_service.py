import base64
import hashlib
import logging

from odoo import fields

from .s3_service import CunS3Error, CunS3Service

_logger = logging.getLogger(__name__)


class CunManagedImageService:
    """Mirror selected native Odoo images to AWS S3 without touching chatter.

    The native image remains managed by Odoo so standard forms, avatars, kanban
    cards and image routes keep their native behavior. S3 receives a governed
    mirror using the corporate CUN object-key nomenclature. Generic
    ``ir.attachment`` records are intentionally NOT intercepted.
    """

    MODEL_RULES = {
        "product.template": {
            "field": "image_1920",
            "entity_prefix": "product",
            "role": "catalogo",
            "module": "imagenes_producto",
            "request_prefix": "prod",
            "object_base": "imagen_principal",
        },
        "product.product": {
            "field": "image_variant_1920",
            "entity_prefix": "product",
            "role": "catalogo",
            "module": "imagenes_producto",
            "request_prefix": "prodvar",
            "object_base": "imagen_variante",
        },
        "res.partner": {
            "field": "image_1920",
            "entity_prefix": "partner",
            "role": "contacto",
            "module": "imagenes_contacto",
            "request_prefix": "partner",
            "object_base": "imagen_perfil",
        },
        "hr.employee": {
            "field": "image_1920",
            "entity_prefix": "employee",
            "role": "empleado",
            "module": "imagenes_empleado",
            "request_prefix": "emp",
            "object_base": "foto_perfil",
        },
    }

    @classmethod
    def is_managed_model(cls, model_name):
        return model_name in cls.MODEL_RULES

    @staticmethod
    def _configuration_ready(record):
        try:
            config = record.env.ref(
                "cun_erp_provider_management.cun_s3_configuration_default",
                raise_if_not_found=False,
            )
            if not config:
                config = record.env["cun.s3.configuration"].sudo().search([], limit=1)
            if not config or not config.active:
                return False
            return bool((config.bucket or "").strip() and (config.region or "").strip())
        except Exception:
            return False

    @classmethod
    def _metadata_record(cls, record, field_name):
        return record.env["cun.s3.managed.object"].sudo().search(
            [
                ("res_model", "=", record._name),
                ("res_id", "=", record.id),
                ("field_name", "=", field_name),
            ],
            limit=1,
        )

    @staticmethod
    def _decode_binary(value):
        if not value:
            return b""
        if isinstance(value, str):
            value = value.encode("ascii")
        try:
            return base64.b64decode(value, validate=False)
        except Exception:
            return b""

    @staticmethod
    def _detect_image_type(content):
        if content.startswith(b"\x89PNG\r\n\x1a\n"):
            return "png", "image/png"
        if content.startswith(b"\xff\xd8\xff"):
            return "jpg", "image/jpeg"
        if content[:6] in {b"GIF87a", b"GIF89a"}:
            return "gif", "image/gif"
        if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
            return "webp", "image/webp"
        return "bin", "application/octet-stream"

    @classmethod
    def _set_error(cls, record, rule, message):
        Metadata = record.env["cun.s3.managed.object"].sudo()
        metadata = cls._metadata_record(record, rule["field"])
        values = {
            "res_model": record._name,
            "res_id": record.id,
            "field_name": rule["field"],
            "role_code": rule["role"],
            "module_code": rule["module"],
            "request_code": f"{rule['request_prefix']}_{record.id:06d}",
            "object_name": metadata.object_name if metadata else rule["object_base"],
            "bucket": metadata.bucket if metadata else "pending",
            "storage_key": metadata.storage_key if metadata else "pending",
            "synced_at": fields.Datetime.now(),
            "state": "error",
            "error_message": str(message)[:4000],
        }
        if metadata:
            metadata.write(values)
        else:
            Metadata.create(values)

    @classmethod
    def remove(cls, record):
        if not record or not record.id:
            return True
        rule = cls.MODEL_RULES.get(record._name)
        if not rule:
            return True
        metadata = cls._metadata_record(record, rule["field"])
        if not metadata:
            return True
        try:
            if metadata.storage_key and metadata.storage_key != "pending":
                CunS3Service(record.env).delete(metadata.storage_key, bucket=metadata.bucket)
            metadata.unlink()
            return True
        except Exception as error:
            _logger.warning(
                "No fue posible eliminar imagen S3 CUN de %s,%s: %s",
                record._name,
                record.id,
                error,
            )
            metadata.write({
                "state": "error",
                "error_message": (
                    "La imagen nativa fue retirada, pero el objeto S3 no pudo eliminarse: "
                    f"{error}"
                )[:4000],
                "synced_at": fields.Datetime.now(),
            })
            return False

    @classmethod
    def sync(cls, record, raise_on_error=False):
        if not record or not record.id:
            return False
        rule = cls.MODEL_RULES.get(record._name)
        if not rule or rule["field"] not in record._fields:
            return None
        if not cls._configuration_ready(record):
            # Native Odoo behavior must remain available before S3 is configured.
            # A later administrative backfill will synchronize existing images.
            return None

        image_value = record.sudo()[rule["field"]]
        if not image_value:
            cls.remove(record)
            return True

        content = cls._decode_binary(image_value)
        if not content:
            message = "La imagen nativa no pudo decodificarse para sincronizarla con S3."
            cls._set_error(record, rule, message)
            if raise_on_error:
                raise CunS3Error(message)
            return False

        checksum = hashlib.sha256(content).hexdigest()
        metadata = cls._metadata_record(record, rule["field"])
        if metadata and metadata.state == "ok" and metadata.checksum_sha256 == checksum:
            return True

        extension, mimetype = cls._detect_image_type(content)
        object_name = f"{rule['object_base']}.{extension}"
        request_code = f"{rule['request_prefix']}_{record.id:06d}"

        try:
            service = CunS3Service(record.env)
            entity_id = (
                metadata.entity_id
                if metadata and metadata.entity_id
                else service.opaque_entity_id(rule["entity_prefix"], record._name, record.id)
            )
            key = service.build_cun_object_key(
                entity_id=entity_id,
                role=rule["role"],
                module_code=rule["module"],
                request_id=request_code,
                object_name=object_name,
            )
            result = service.upload_bytes(
                key,
                content,
                content_type=mimetype,
                metadata={
                    "source_model": record._name,
                    "source_id": record.id,
                    "source_field": rule["field"],
                    "sha256": checksum,
                    "naming_policy": "cun-object-storage-v1",
                },
            )

            previous_key = metadata.storage_key if metadata and metadata.state == "ok" else False
            previous_bucket = metadata.bucket if metadata and metadata.state == "ok" else False
            values = {
                "res_model": record._name,
                "res_id": record.id,
                "field_name": rule["field"],
                "entity_id": entity_id,
                "role_code": rule["role"],
                "module_code": rule["module"],
                "request_code": request_code,
                "object_name": object_name,
                "bucket": result["bucket"],
                "storage_key": result["fileName"],
                "etag": result.get("etag") or False,
                "mimetype": mimetype,
                "size_bytes": len(content),
                "checksum_sha256": checksum,
                "synced_at": fields.Datetime.now(),
                "state": "ok",
                "error_message": False,
            }
            try:
                if metadata:
                    metadata.write(values)
                else:
                    record.env["cun.s3.managed.object"].sudo().create(values)
            except Exception:
                # Do not leave a newly uploaded object orphaned if PostgreSQL
                # metadata cannot be committed. If the key was already the current
                # one (two updates in the same UTC second), keep it because the
                # existing metadata still points to that exact object.
                if not previous_key or previous_key != key:
                    try:
                        service.delete(key, bucket=result["bucket"])
                    except Exception:
                        pass
                raise

            if previous_key and previous_key != key:
                try:
                    service.delete(previous_key, bucket=previous_bucket)
                except Exception as cleanup_error:
                    _logger.warning(
                        "Imagen S3 anterior no pudo eliminarse (%s): %s",
                        previous_key,
                        cleanup_error,
                    )
            return True
        except Exception as error:
            _logger.exception(
                "Fallo sincronizando imagen nativa con S3 para %s,%s",
                record._name,
                record.id,
            )
            cls._set_error(record, rule, error)
            if raise_on_error:
                if isinstance(error, CunS3Error):
                    raise
                raise CunS3Error(str(error)) from error
            return False

    @classmethod
    def sync_recordset(cls, records, raise_on_error=False):
        result = {"ok": 0, "error": 0, "skipped": 0}
        for record in records:
            rule = cls.MODEL_RULES.get(record._name)
            if not rule or rule["field"] not in record._fields or not record[rule["field"]]:
                result["skipped"] += 1
                continue
            sync_result = cls.sync(record, raise_on_error=raise_on_error)
            if sync_result is True:
                result["ok"] += 1
            elif sync_result is False:
                result["error"] += 1
            else:
                result["skipped"] += 1
        return result
