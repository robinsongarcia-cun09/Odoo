import os
from pathlib import Path

try:
    from cryptography.fernet import Fernet, InvalidToken
except ImportError:
    Fernet = None
    InvalidToken = Exception


class CunCredentialError(Exception):
    """Safe error for encrypted credentials; never contains plaintext secrets."""


class CunCredentialCrypto:
    """Encrypt/decrypt application credentials with a master key outside PostgreSQL.

    Resolution order:
      1. CUN_CREDENTIALS_MASTER_KEY environment variable.
      2. Secure file under the Odoo data directory (Odoo.sh compatible).

    The file fallback keeps the key outside Git and PostgreSQL while allowing
    managed AWS credentials to work on Odoo.sh, where custom persistent process
    environment variables are not part of the normal project configuration flow.
    """

    MASTER_KEY_ENV = "CUN_CREDENTIALS_MASTER_KEY"
    MASTER_KEY_FILE_ENV = "CUN_CREDENTIALS_MASTER_KEY_FILE"
    MASTER_KEY_DIRNAME = "cun-secrets"
    MASTER_KEY_FILENAME = "cun_credentials_master.key"

    @classmethod
    def _environment_master_key(cls):
        return (os.getenv(cls.MASTER_KEY_ENV) or "").strip()

    @classmethod
    def master_key_file_path(cls):
        custom_path = (os.getenv(cls.MASTER_KEY_FILE_ENV) or "").strip()
        if custom_path:
            return Path(custom_path).expanduser()

        try:
            from odoo.tools import config

            data_dir = config.get("data_dir") or config["data_dir"]
        except Exception:
            data_dir = ""

        if not data_dir:
            data_dir = str(Path.home() / ".local" / "share" / "Odoo")

        return Path(data_dir) / cls.MASTER_KEY_DIRNAME / cls.MASTER_KEY_FILENAME

    @classmethod
    def _file_master_key(cls):
        path = cls.master_key_file_path()
        try:
            if not path.is_file():
                return ""
            return path.read_text(encoding="utf-8").strip()
        except OSError as error:
            raise CunCredentialError(
                "No fue posible leer el archivo seguro de CUN_CREDENTIALS_MASTER_KEY "
                f"en {path}."
            ) from error

    @classmethod
    def _raw_master_key(cls):
        return cls._environment_master_key() or cls._file_master_key()

    @classmethod
    def master_key_source(cls):
        if cls._environment_master_key():
            return "environment"
        if cls._file_master_key():
            return "file"
        return "missing"

    @classmethod
    def _validate_key(cls, key):
        if not key:
            return False
        try:
            Fernet(key.encode("utf-8"))
        except Exception:
            return False
        return True

    @classmethod
    def master_key_status(cls):
        if Fernet is None:
            return False, "Falta la dependencia Python 'cryptography'."

        try:
            environment_key = cls._environment_master_key()
            if environment_key:
                if not cls._validate_key(environment_key):
                    return False, (
                        "CUN_CREDENTIALS_MASTER_KEY existe en el entorno, pero no "
                        "tiene formato Fernet válido."
                    )
                return True, (
                    "Clave maestra disponible desde la variable de entorno "
                    "CUN_CREDENTIALS_MASTER_KEY."
                )

            file_key = cls._file_master_key()
            path = cls.master_key_file_path()
            if file_key:
                if not cls._validate_key(file_key):
                    return False, (
                        "El archivo seguro de CUN_CREDENTIALS_MASTER_KEY existe, "
                        f"pero no contiene una clave Fernet válida: {path}."
                    )
                return True, (
                    "Clave maestra disponible desde archivo seguro del servidor: "
                    f"{path}."
                )
        except CunCredentialError as error:
            return False, str(error)

        return False, (
            "No se encontró CUN_CREDENTIALS_MASTER_KEY en el entorno ni en el "
            f"archivo seguro del servidor: {cls.master_key_file_path()}."
        )

    @classmethod
    def initialize_master_key_file(cls):
        """Create the server-side Fernet key without storing it in DB or Git."""
        if Fernet is None:
            raise CunCredentialError("Falta la dependencia Python 'cryptography'.")

        environment_key = cls._environment_master_key()
        if environment_key:
            if not cls._validate_key(environment_key):
                raise CunCredentialError(
                    "CUN_CREDENTIALS_MASTER_KEY existe en el entorno, pero no "
                    "tiene formato Fernet válido."
                )
            return "environment", None

        path = cls.master_key_file_path()
        existing_key = cls._file_master_key()
        if existing_key:
            if not cls._validate_key(existing_key):
                raise CunCredentialError(
                    "El archivo seguro de la clave maestra ya existe, pero su "
                    f"contenido no es una clave Fernet válida: {path}."
                )
            return "file", path

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.chmod(path.parent, 0o700)
            except OSError:
                pass

            key = Fernet.generate_key().decode("utf-8")
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            try:
                fd = os.open(str(path), flags, 0o600)
            except FileExistsError:
                # Another worker/process created it between the checks.
                current = cls._file_master_key()
                if not cls._validate_key(current):
                    raise CunCredentialError(
                        "Se creó el archivo de clave maestra, pero no contiene una "
                        "clave Fernet válida."
                    )
                return "file", path

            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handler:
                handler.write(key)
                handler.write("\n")
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
        except CunCredentialError:
            raise
        except OSError as error:
            raise CunCredentialError(
                "No fue posible crear el archivo seguro de CUN_CREDENTIALS_MASTER_KEY "
                f"en {path}. Verifique permisos del data_dir de Odoo."
            ) from error

        return "file", path

    @classmethod
    def ensure_master_key(cls):
        ok, message = cls.master_key_status()
        if ok:
            return cls.master_key_source(), cls.master_key_file_path()

        # Never overwrite an explicitly configured but invalid key.
        if cls._environment_master_key():
            raise CunCredentialError(message)

        path = cls.master_key_file_path()
        if path.exists():
            raise CunCredentialError(message)

        return cls.initialize_master_key_file()

    @classmethod
    def _fernet(cls):
        ok, message = cls.master_key_status()
        if not ok:
            raise CunCredentialError(message)
        return Fernet(cls._raw_master_key().encode("utf-8"))

    @classmethod
    def encrypt(cls, value):
        value = str(value or "")
        if not value:
            return False
        try:
            return cls._fernet().encrypt(value.encode("utf-8")).decode("utf-8")
        except CunCredentialError:
            raise
        except Exception as error:
            raise CunCredentialError(
                "No fue posible cifrar la credencial."
            ) from error

    @classmethod
    def decrypt(cls, token):
        if not token:
            return ""
        try:
            return cls._fernet().decrypt(
                str(token).encode("utf-8")
            ).decode("utf-8")
        except InvalidToken as error:
            raise CunCredentialError(
                "La clave maestra actual no puede descifrar las credenciales CUN "
                "almacenadas. Revise CUN_CREDENTIALS_MASTER_KEY / archivo seguro "
                "del servidor o vuelva a configurar las credenciales desde Odoo."
            ) from error
        except CunCredentialError:
            raise
        except Exception as error:
            raise CunCredentialError(
                "No fue posible descifrar la credencial almacenada."
            ) from error
