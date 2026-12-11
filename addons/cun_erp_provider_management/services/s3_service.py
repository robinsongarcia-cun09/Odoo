import hashlib
import os
import re
import unicodedata
import uuid
from pathlib import PurePosixPath

try:
    import boto3
    from botocore.exceptions import BotoCoreError, ClientError
except ImportError:
    boto3 = None
    BotoCoreError = Exception
    ClientError = Exception

from .credential_crypto import CunCredentialError


class CunS3Error(Exception):
    """Functional wrapper for AWS S3 errors without leaking credentials."""


class CunS3Service:
    """Single direct AWS S3 gateway for the CUN provider addon.

    Priority:
      1. Odoo configuration record `cun.s3.configuration`.
      2. Backward-compatible environment variables if no configuration exists.

    Authentication modes:
      - managed: encrypted credentials in PostgreSQL, decrypted only at runtime
        using CUN_CREDENTIALS_MASTER_KEY from the Odoo process environment.
      - environment: boto3 standard AWS credential chain / IAM Role.
    """

    def __init__(self, env, configuration=None):
        self.env = env
        self.configuration = configuration or self._get_configuration()

        if boto3 is None:
            raise CunS3Error(
                "Falta la dependencia Python 'boto3'. "
                "Instálela en el Python que ejecuta Odoo."
            )

        self.bucket = ""
        self.region = ""
        self.default_expires = 360
        self.auth_mode = "environment"
        access_key = ""
        secret_key = ""
        session_token = ""

        if self.configuration:
            config = self.configuration.sudo()
            self.auth_mode = config.auth_mode or "managed"
            self.bucket = (
                config.bucket
                or os.getenv("AWS_S3_BUCKET")
                or ""
            ).strip()
            self.region = (
                config.region
                or os.getenv("AWS_REGION")
                or os.getenv("AWS_DEFAULT_REGION")
                or ""
            ).strip()
            self.default_expires = self._normalize_expiry(
                config.presigned_expires or 360
            )

            if self.auth_mode == "managed":
                try:
                    credentials = config.get_decrypted_credentials()
                except CunCredentialError as error:
                    # Present credential/master-key problems through the same safe
                    # S3 boundary used by portal and backend callers.  Letting the
                    # crypto exception escape caused HTTP 500 responses in portal
                    # upload/view routes instead of a controlled functional error.
                    raise CunS3Error(str(error)) from error
                access_key = credentials["access_key"]
                secret_key = credentials["secret_key"]
                session_token = credentials["session_token"]
        else:
            # Compatibility with v89/v90 if the configuration record is absent.
            self.bucket = (os.getenv("AWS_S3_BUCKET") or "").strip()
            self.region = (
                os.getenv("AWS_REGION")
                or os.getenv("AWS_DEFAULT_REGION")
                or ""
            ).strip()
            access_key = (os.getenv("AWS_ACCESS_KEY_ID") or "").strip()
            secret_key = (os.getenv("AWS_SECRET_ACCESS_KEY") or "").strip()
            session_token = (os.getenv("AWS_SESSION_TOKEN") or "").strip()
            self.default_expires = self._normalize_expiry(
                os.getenv("AWS_S3_PRESIGNED_EXPIRES") or 360
            )
            if access_key or secret_key:
                self.auth_mode = "managed"

        if not self.bucket:
            raise CunS3Error(
                "Falta configurar el bucket AWS S3 CUN."
            )
        if not self.region:
            raise CunS3Error(
                "Falta configurar la región AWS S3 CUN."
            )

        kwargs = {"region_name": self.region}

        if self.auth_mode == "managed":
            if not access_key or not secret_key:
                raise CunS3Error(
                    "El modo de credenciales administradas requiere "
                    "AWS Access Key ID y AWS Secret Access Key."
                )
            kwargs.update(
                {
                    "aws_access_key_id": access_key,
                    "aws_secret_access_key": secret_key,
                }
            )
            if session_token:
                kwargs["aws_session_token"] = session_token

        # Keep the resolved AWS client parameters so other controlled AWS
        # services (for example Textract document OCR) can reuse the exact
        # same authentication without duplicating credentials.
        self._aws_client_kwargs = dict(kwargs)

        # In environment/IAM mode boto3 uses its normal credential chain.
        self.client = boto3.client("s3", **kwargs)

    def aws_client(self, service_name):
        """Return another boto3 client using the configured CUN AWS identity.

        This is intentionally narrow: callers still own the business-level
        authorization and IAM must explicitly allow the requested AWS API.
        """
        service_name = str(service_name or "").strip()
        if not service_name:
            raise CunS3Error("El nombre del servicio AWS es obligatorio.")
        try:
            return boto3.client(service_name, **self._aws_client_kwargs)
        except Exception as error:
            raise CunS3Error(
                f"No fue posible inicializar el servicio AWS {service_name}: {error}"
            ) from error

    def _get_configuration(self):
        try:
            return self.env.ref(
                "cun_erp_provider_management.cun_s3_configuration_default",
                raise_if_not_found=False,
            )
        except Exception:
            return self.env["cun.s3.configuration"].sudo().search([], limit=1)

    @staticmethod
    def _normalize_expiry(value):
        try:
            return max(60, min(int(value), 3600))
        except (TypeError, ValueError):
            return 360

    @staticmethod
    def _clean_part(value, fallback="item"):
        value = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value or "").strip())
        value = value.strip("._-")
        return value or fallback

    @staticmethod
    def _normalize_cun_segment(value, fallback="item", max_length=63):
        """Normalize one business segment according to the CUN S3 policy.

        New governed keys use lowercase ASCII, digits and underscore only.
        Historical ``build_key`` remains available only for already-established
        technical/historical paths and is not rewritten in place.
        """
        text = unicodedata.normalize("NFKD", str(value or "").strip())
        text = text.encode("ascii", "ignore").decode("ascii").lower()
        text = re.sub(r"[^a-z0-9_]+", "_", text).strip("_")
        text = re.sub(r"_+", "_", text)
        text = text or fallback
        return text[:max_length].rstrip("_") or fallback

    @classmethod
    def _normalize_cun_object_name(cls, value):
        raw = str(value or "").strip()
        stem, dot, extension = raw.rpartition(".")
        if not dot:
            stem, extension = raw, "bin"
        safe_stem = cls._normalize_cun_segment(stem, "objeto", max_length=96)
        safe_ext = cls._normalize_cun_segment(extension, "bin", max_length=12)
        return f"{safe_stem}.{safe_ext}"

    def opaque_entity_id(self, prefix, model_name, record_id):
        """Return a stable opaque identifier without exposing business PII."""
        prefix = self._normalize_cun_segment(prefix, "entity", max_length=20)
        dbname = getattr(getattr(self.env, "cr", None), "dbname", "odoo") or "odoo"
        source = f"{dbname}:{model_name}:{int(record_id)}".encode("utf-8")
        digest = hashlib.sha256(source).hexdigest()[:12]
        return f"{prefix}_{digest}"

    def build_cun_object_key(
        self,
        *,
        entity_id,
        role,
        module_code,
        request_id,
        object_name,
        timestamp=None,
    ):
        """Build the corporate CUN hierarchy for NEW business objects.

        /{ID Entidad}/{Programa-Cargo}/{Modulo}/{ID Solicitud}/{Fecha UTC}/{Objeto}

        Existing persisted ``storage_key`` values are never renamed implicitly.

        ``module_code`` is a free functional namespace.  Any Odoo addon can
        reuse this constructor; the value is normalized to the corporate S3
        format instead of being checked against a closed allowlist.
        """
        # ``module_code`` is intentionally OPEN.  This service is the shared
        # S3 gateway for any Odoo addon that depends on
        # ``cun_erp_provider_management``.  New addons must not require a
        # release of this module just to register another functional namespace.
        #
        # Governance is enforced by the corporate key format (normalization,
        # privacy rules at the caller, timestamp and maximum key length), not by
        # a hard-coded allowlist of module names.
        raw_module_code = str(module_code or "").strip()
        if not raw_module_code:
            raise CunS3Error(
                "El codigo de modulo S3 es obligatorio para construir una clave normativa."
            )
        module_code = self._normalize_cun_segment(
            raw_module_code, "modulo", max_length=63
        )

        if timestamp is None:
            from datetime import datetime, timezone

            timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        else:
            timestamp = str(timestamp).strip()
            if not re.fullmatch(r"\d{8}T\d{6}Z", timestamp):
                raise CunS3Error(
                    "La fecha de una clave normativa S3 debe usar YYYYMMDDThhmmssZ en UTC."
                )

        parts = [
            self._normalize_cun_segment(entity_id, "entity"),
            self._normalize_cun_segment(role, "rol"),
            module_code,
            self._normalize_cun_segment(request_id, "solicitud"),
            timestamp,
            self._normalize_cun_object_name(object_name),
        ]
        key = str(PurePosixPath(*parts))
        if len(key) > 255:
            raise CunS3Error(
                "La clave S3 normativa supera los 255 caracteres permitidos por la politica CUN."
            )
        return key

    def build_key(self, *parts):
        cleaned = [
            self._clean_part(part)
            for part in parts
            if str(part or "").strip()
        ]
        if not cleaned:
            raise CunS3Error("No fue posible construir la clave S3.")
        return str(PurePosixPath(*cleaned))

    def _bucket(self, bucket=None):
        return (bucket or self.bucket or "").strip()

    def upload_bytes(
        self,
        key,
        content,
        content_type="application/octet-stream",
        metadata=None,
        bucket=None,
    ):
        if not key:
            raise CunS3Error("La clave S3 es obligatoria.")
        if content is None:
            raise CunS3Error("El contenido del archivo es obligatorio.")

        target_bucket = self._bucket(bucket)
        params = {
            "Bucket": target_bucket,
            "Key": key,
            "Body": content,
            "ContentType": content_type or "application/octet-stream",
        }
        if metadata:
            params["Metadata"] = {
                str(k): str(v)
                for k, v in metadata.items()
                if v is not None
            }

        try:
            response = self.client.put_object(**params)
        except (BotoCoreError, ClientError) as error:
            raise CunS3Error(
                self._safe_error("subir", error)
            ) from error

        return {
            "bucket": target_bucket,
            "fileName": key,
            "region": self.region,
            "etag": (response.get("ETag") or "").strip('"') or False,
            "versionId": response.get("VersionId") or False,
        }

    def generate_download_url(
        self,
        key,
        bucket=None,
        expires_in=None,
        filename=None,
    ):
        if not key:
            raise CunS3Error(
                "La clave S3 es obligatoria para descargar."
            )

        target_bucket = self._bucket(bucket)
        expires = self._normalize_expiry(
            expires_in or self.default_expires
        )
        params = {"Bucket": target_bucket, "Key": key}

        if filename:
            safe_name = self._clean_part(
                filename,
                "documento.pdf",
            )
            params["ResponseContentDisposition"] = (
                f'inline; filename="{safe_name}"'
            )

        try:
            return self.client.generate_presigned_url(
                "get_object",
                Params=params,
                ExpiresIn=expires,
            )
        except (BotoCoreError, ClientError, ValueError) as error:
            raise CunS3Error(
                self._safe_error(
                    "generar URL temporal",
                    error,
                )
            ) from error

    def download_bytes(self, key, bucket=None):
        """Return an S3 object as bytes without exposing its storage key client-side."""
        if not key:
            raise CunS3Error("La clave S3 es obligatoria para descargar.")

        target_bucket = self._bucket(bucket)
        try:
            response = self.client.get_object(
                Bucket=target_bucket,
                Key=key,
            )
            body = response.get("Body")
            content = body.read() if body else b""
            if not content:
                raise CunS3Error("AWS S3 devolvió un archivo vacío.")
            return content
        except CunS3Error:
            raise
        except (BotoCoreError, ClientError) as error:
            raise CunS3Error(
                self._safe_error("leer", error)
            ) from error

    def delete(self, key, bucket=None):
        if not key:
            return True
        try:
            self.client.delete_object(
                Bucket=self._bucket(bucket),
                Key=key,
            )
            return True
        except (BotoCoreError, ClientError) as error:
            raise CunS3Error(
                self._safe_error("eliminar", error)
            ) from error

    def exists(self, key, bucket=None):
        if not key:
            return False
        try:
            self.client.head_object(
                Bucket=self._bucket(bucket),
                Key=key,
            )
            return True
        except ClientError as error:
            code = str(
                (error.response or {})
                .get("Error", {})
                .get("Code", "")
            )
            if code in {"404", "NoSuchKey", "NotFound"}:
                return False
            raise CunS3Error(
                self._safe_error("validar", error)
            ) from error
        except BotoCoreError as error:
            raise CunS3Error(
                self._safe_error("validar", error)
            ) from error

    def test_connection(self):
        """Verify write, read and delete with a short-lived technical object."""
        key = self.build_key(
            "_cun_healthcheck",
            f"odoo_{uuid.uuid4().hex}.txt",
        )
        content = b"CUN Odoo AWS S3 healthcheck"
        uploaded = False

        try:
            self.client.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=content,
                ContentType="text/plain",
                Metadata={"source": "odoo-cun-s3-healthcheck"},
            )
            uploaded = True

            response = self.client.get_object(
                Bucket=self.bucket,
                Key=key,
            )
            received = response["Body"].read()
            if received != content:
                raise CunS3Error(
                    "AWS S3 respondió, pero el contenido de prueba no coincide."
                )

            self.client.delete_object(
                Bucket=self.bucket,
                Key=key,
            )
            uploaded = False

            if self.exists(key):
                raise CunS3Error(
                    "AWS S3 no confirmó la eliminación del objeto de prueba."
                )

            return {
                "bucket": self.bucket,
                "region": self.region,
                "auth_mode": self.auth_mode,
            }

        except CunS3Error:
            raise
        except (BotoCoreError, ClientError) as error:
            raise CunS3Error(
                self._safe_error(
                    "probar escritura/lectura/eliminación en",
                    error,
                )
            ) from error
        finally:
            if uploaded:
                try:
                    self.client.delete_object(
                        Bucket=self.bucket,
                        Key=key,
                    )
                except Exception:
                    pass

    @staticmethod
    def _safe_error(operation, error):
        return (
            f"No fue posible {operation} AWS S3. "
            f"Detalle técnico: {error}"
        )
