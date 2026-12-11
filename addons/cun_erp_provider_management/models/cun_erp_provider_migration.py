import base64
import io
import json
import re
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta

from lxml import etree
from openpyxl import load_workbook

from markupsafe import Markup, escape

from odoo import api, fields, models, Command
from odoo.exceptions import UserError, ValidationError
from odoo.tools import email_normalize, file_path

from ..services.s3_service import CunS3Error, CunS3Service


# Names for known ISO 3166-2 subdivisions. Never fabricate administrative units.
# Existing res.country.state entries are preferred; this catalog is a fallback
# for importing verified codes that are absent from the target Odoo database.
CUN_MIGRATION_STATE_NAMES = {
    "CO": {
        "AMA": "Amazonas", "ANT": "Antioquia", "ARA": "Arauca",
        "ATL": "Atlántico", "BOL": "Bolívar", "BOY": "Boyacá",
        "CAL": "Caldas", "CAQ": "Caquetá", "CAS": "Casanare",
        "CAU": "Cauca", "CES": "Cesar", "CHO": "Chocó",
        "COR": "Córdoba", "CUN": "Cundinamarca", "DC": "Bogotá D.C.",
        "GUA": "Guainía", "GUV": "Guaviare", "HUI": "Huila",
        "LAG": "La Guajira", "MAG": "Magdalena", "MET": "Meta",
        "NAR": "Nariño", "NSA": "Norte de Santander", "PUT": "Putumayo",
        "QUI": "Quindío", "RIS": "Risaralda", "SAP": "San Andrés y Providencia",
        "SAN": "Santander", "SUC": "Sucre", "TOL": "Tolima",
        "VAC": "Valle del Cauca", "VAU": "Vaupés", "VID": "Vichada",
    },
    "BR": {"SC": "Santa Catarina"},
    "CA": {"QC": "Québec"},
    "CL": {"RM": "Región Metropolitana de Santiago"},
    "ES": {"B": "Barcelona", "BI": "Bizkaia", "M": "Madrid"},
    "FR": {"IDF": "Île-de-France"},
    "GB": {"SCT": "Scotland"},
    "IE": {"D": "Dublin"},
    "MX": {"CMX": "Ciudad de México", "NLE": "Nuevo León", "PUE": "Puebla"},
    "US": {"FL": "Florida"},
}


class CunErpProviderApplicationMigrationFields(models.Model):
    _inherit = "cun.erp.provider.application"

    cun_origin = fields.Selection(
        [
            ("onboarding", "Onboarding CUN"),
            ("migration", "Migración Portal Financiero"),
        ],
        string="Origen CUN",
        default="onboarding",
        required=True,
        readonly=True,
        index=True,
    )
    cun_migration_external_id = fields.Char(
        string="ID externo migración",
        index=True,
        readonly=True,
    )
    cun_last_migration_batch_id = fields.Many2one(
        "cun.erp.provider.migration.batch",
        string="Último lote de migración",
        readonly=True,
        ondelete="set null",
    )
    cun_migrated_at = fields.Datetime(string="Migrado el", readonly=True)
    cun_migration_incomplete = fields.Boolean(
        string="Migración incompleta",
        readonly=True,
    )
    cun_migration_warning = fields.Text(
        string="Advertencias de migración",
        readonly=True,
    )

    def _cun_migration_missing_requirements(self, partner=False):
        """Live checks: never accept the original Excel warning as proof of completion.

        Only historical migrated applications are gated; new onboarding retains
        its independent approval process. Reads actual approved values.
        """
        self.ensure_one()
        if self.cun_origin != "migration":
            return []
        partner = partner or self.approved_partner_id
        missing = []
        if not partner or not partner.email:
            missing.append(("email", "Correo electrónico", "profile"))
        if not partner or not partner.phone:
            missing.append(("phone", "Teléfono", "profile"))
        if not partner or not partner.street:
            missing.append(("street", "Dirección", "profile"))
        if not partner or not partner.state_id:
            missing.append(("state", "Departamento/estado", "profile"))
        if not partner or not (partner.city_id if "city_id" in partner._fields else partner.city):
            missing.append(("city", "Ciudad", "profile"))
        if not partner or not partner.cun_economic_sector_id:
            missing.append(("sector", "Sector económico", "profile"))
        cats = self.category_ids.filtered(lambda c: c.cun_is_provider_category and c.parent_id)
        if not cats:
            missing.append(("categories", "Subcategorías", "categories"))
        if not all([self.bank_id, self.bank_account_number,
                    self.bank_account_type, self.bank_account_name]):
            missing.append(("bank", "Cuenta bancaria", "bank"))
        valid_docs = set()
        for document in self.document_ids:
            if (document.upload_state == "uploaded"
                    and document.filename and document.storage_key
                    and (document.document_type != "bank_reference" or document.expedition_date)):
                valid_docs.add(document.document_type)
        for code, label in (
            ("rut", "RUT"), ("identity", "Documento de identidad"),
            ("bank_reference", "Certificación bancaria"),
        ):
            if code not in valid_docs:
                missing.append((code, label, "documents"))
        return missing

    def _cun_sync_migration_completion(self):
        """Persist status for backend auditing after a controlled approval."""
        for application in self.filtered(lambda a: a.cun_origin == "migration"):
            remaining = application._cun_migration_missing_requirements()
            application.write({
                "cun_migration_incomplete": bool(remaining),
                "cun_migration_warning": ("Pendiente de actualización: " +
                    ", ".join(label for _, label, _ in remaining)) if remaining else False,
            })


class CunErpProviderMigrationBatch(models.Model):
    _name = "cun.erp.provider.migration.batch"
    _description = "CUN Provider Migration Batch"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char(
        string="Lote",
        required=True,
        readonly=True,
        copy=False,
        default="New",
        tracking=True,
    )
    file_name = fields.Char(string="Archivo", required=True)
    file_type = fields.Selection(
        [("xlsx", "Excel (.xlsx)"), ("xml", "XML (.xml)")],
        string="Formato",
        required=True,
        default="xlsx",
        tracking=True,
    )
    file_data = fields.Binary(
        string="Archivo de migración",
        required=True,
        attachment=False,
        help=(
            "Cargue la plantilla de proveedores CUN. Solo se importan registros ACTIVO; "
            "Validar / Simular no modifica los proveedores. "
            "Los documentos se relacionan desde la hoja DOCUMENTOS (filename y s3_key) y "
            "continúan almacenados en S3. Los bancos de BANCOS deben existir previamente en Odoo. "
            "La ciudad se reutiliza o se crea durante la importación. "
            "Los NIT sin DV se normalizan solo cuando su longitud es admisible; "
            "compruebe los datos fiscales contra el RUT. "
            "portal_access vacío equivale a NO, y el idioma del proveedor será español. "
            "Los proveedores históricos con datos de perfil, subcategorías, bancos o "
            "documentos faltantes pueden importarse con advertencias y completar su "
            "expediente desde Portal antes de cotizar o firmar. Los cambios bancarios, "
            "tributarios, de categorías y documentos requieren aprobación CUN. "
            "Los correos ausentes no crean usuarios Portal automáticamente. "
            "Identificaciones y datos fiscales incorrectos siguen siendo errores."
        ),
    )
    validate_s3 = fields.Boolean(
        string="Validar existencia en S3",
        default=False,
        help="Genera enlaces temporales para comprobar las claves S3. Puede hacer más lenta la simulación.",
    )
    state = fields.Selection(
        [
            ("draft", "Borrador"),
            ("validated", "Validado"),
            ("imported", "Importado"),
            ("partial", "Importación parcial"),
        ],
        default="draft",
        required=True,
        tracking=True,
    )
    line_ids = fields.One2many(
        "cun.erp.provider.migration.line",
        "batch_id",
        string="Resultado",
        readonly=True,
    )
    # Las dos tablas son filtros del mismo resultado persistido: ninguna
    # duplica registros ni altera el estado usado por action_import_valid().
    importable_line_ids = fields.One2many(
        "cun.erp.provider.migration.line",
        "batch_id",
        string="Aptos para importar",
        domain=[("result_state", "in", ["valid", "warning", "imported", "updated"])],
        readonly=True,
    )
    blocked_line_ids = fields.One2many(
        "cun.erp.provider.migration.line",
        "batch_id",
        string="Con errores",
        domain=[("result_state", "=", "error")],
        readonly=True,
    )
    location_issue_line_ids = fields.One2many(
        "cun.erp.provider.migration.line",
        "batch_id",
        string="Ubicaciones pendientes",
        domain=[("location_issue", "!=", "ok")],
        readonly=True,
    )
    location_issue_count = fields.Integer(
        string="Ubicaciones pendientes",
        compute="_compute_location_issue_count",
    )

    @api.depends("line_ids.location_issue")
    def _compute_location_issue_count(self):
        for batch in self:
            batch.location_issue_count = len(
                batch.line_ids.filtered(lambda l: l.location_issue != "ok")
            )

    validated_at = fields.Datetime(readonly=True)
    imported_at = fields.Datetime(readonly=True)
    imported_by_id = fields.Many2one("res.users", readonly=True)

    total_count = fields.Integer(readonly=True)
    valid_count = fields.Integer(readonly=True)
    warning_count = fields.Integer(readonly=True)
    importable_count = fields.Integer(
        string="Aptos / procesados",
        compute="_compute_importable_count",
    )
    error_count = fields.Integer(readonly=True)
    skipped_count = fields.Integer(readonly=True)
    imported_count = fields.Integer(readonly=True)
    updated_count = fields.Integer(readonly=True)

    @api.depends("valid_count", "warning_count", "imported_count", "updated_count")
    def _compute_importable_count(self):
        for batch in self:
            batch.importable_count = (
                batch.valid_count + batch.warning_count
                + batch.imported_count + batch.updated_count
            )

    @api.model_create_multi
    def create(self, vals_list):
        sequence = self.env.ref(
            "cun_erp_provider_management.seq_cun_erp_provider_migration_batch"
        )
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = sequence.next_by_id()
        return super().create(vals_list)

    def _cun_assert_batch_not_imported(self):
        """Only discard simulation data; never erase the audit of imported providers."""
        for batch in self:
            if (
                batch.state in ("imported", "partial")
                or batch.imported_at
                or batch.imported_count
                or batch.updated_count
                or any(
                    line.result_state in ("imported", "updated")
                    for line in batch.line_ids
                )
            ):
                raise UserError(
                    "El lote %s ya ejecutó una importación. No puede eliminarse ni "
                    "revalidarse porque se perdería la trazabilidad de proveedores "
                    "creados o actualizados. Conserve este lote y cree otro para "
                    "realizar una nueva simulación." % batch.name
                )
            if self.env["cun.erp.provider.application"].sudo().search_count(
                [("cun_last_migration_batch_id", "=", batch.id)]
            ):
                raise UserError(
                    "El lote %s tiene solicitudes de proveedores vinculadas. "
                    "No puede eliminarse; conserve su historial." % batch.name
                )

    @api.ondelete(at_uninstall=False)
    def _unlink_except_imported_migration(self):
        """Protect production data when deleting from the list or via RPC."""
        self._cun_assert_batch_not_imported()

    def action_delete_unimported(self):
        """Delete only an unimported draft/simulation and its result lines."""
        self.ensure_one()
        self._cun_assert_batch_not_imported()
        self.unlink()
        return {
            "type": "ir.actions.act_window",
            "name": "Migraciones",
            "res_model": "cun.erp.provider.migration.batch",
            "view_mode": "list,form",
            "target": "current",
        }

    def _reset_results(self):
        self.ensure_one()
        self._cun_assert_batch_not_imported()
        self.line_ids.sudo().unlink()
        self.write(
            {
                "state": "draft",
                "validated_at": False,
                "imported_at": False,
                "imported_by_id": False,
                "total_count": 0,
                "valid_count": 0,
                "warning_count": 0,
                "error_count": 0,
                "skipped_count": 0,
                "imported_count": 0,
                "updated_count": 0,
            }
        )

    def _decode_file(self):
        self.ensure_one()
        if not self.file_data:
            raise ValidationError("Cargue el archivo de migración.")
        try:
            return base64.b64decode(self.file_data)
        except Exception as error:
            raise ValidationError(f"No fue posible leer el archivo: {error}") from error

    @staticmethod
    def _text(value):
        if value is None:
            return ""
        if isinstance(value, (datetime, date)):
            return value.isoformat()
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value).strip()

    @staticmethod
    def _bool_code(value):
        text = str(value or "").strip().upper()
        if text in {"SI", "SÍ", "YES", "TRUE", "1"}:
            return True
        if text in {"NO", "FALSE", "0"}:
            return False
        return None

    @staticmethod
    def _normalized_city_name(value):
        """Compare city labels despite accents, punctuation and Bogota D.C. aliases."""
        value = unicodedata.normalize("NFKD", str(value or ""))
        value = "".join(ch for ch in value if not unicodedata.combining(ch))
        tokens = re.findall(r"[A-Z0-9]+", value.upper())
        if len(tokens) >= 2 and tokens[-2:] == ["D", "C"]:
            tokens = tokens[:-2]
        elif tokens and tokens[-1] == "DC":
            tokens = tokens[:-1]
        if len(tokens) >= 2 and tokens[-2:] == ["DISTRITO", "CAPITAL"]:
            tokens = tokens[:-2]
        return " ".join(tokens)

    @staticmethod
    def _migration_nit_check_digit(base):
        """DIAN module-11 verification digit; do not invent missing base digits."""
        factors = (3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71)
        if not re.fullmatch(r"[0-9]{9,10}", str(base or "")):
            raise ValidationError(
                "No se puede calcular el DV: el NIT base debe tener 9 o 10 cifras. "
                "Corrija la identificación según el RUT."
            )
        total = sum(int(digit) * factors[pos] for pos, digit in enumerate(reversed(base)))
        remainder = total % 11
        return str(remainder if remainder < 2 else 11 - remainder)

    @classmethod
    def _prepare_migration_nit(cls, value):
        """Supply a missing DV on historical NITs only when base length is valid.

        An unseparated 10-digit input is treated as a 10-digit BASE; a
        9-digit base followed by DV must include a hyphen to avoid ambiguity.
        """
        raw = re.sub(r"[.\s]", "", str(value or "").strip())
        if re.fullmatch(r"[0-9]{9,10}-[0-9]", raw):
            return raw  # the existing application validator checks the supplied DV
        if re.fullmatch(r"[0-9]{9,10}", raw):
            return f"{raw}-{cls._migration_nit_check_digit(raw)}"
        if re.fullmatch(r"[0-9]{11}", raw):
            base, digit = raw[:-1], raw[-1]
            if cls._migration_nit_check_digit(base) == digit:
                return f"{base}-{digit}"
        raise ValidationError(
            "NIT histórico no normalizable: indique 9 o 10 cifras de base "
            "(el DV se calcula), o incluya el guion y el DV correcto. "
            "No se completan ceros ni se alteran identificaciones ambiguas."
        )

    def _find_city_for_migration(self, state, city_name, cache=None):
        """Find existing city by normalized name, without creating during simulation."""
        City = self.env["res.city"].sudo()
        cache = cache if cache is not None else {}
        index = cache.get(state.id)
        if index is None:
            index = {}
            for city in City.search([("state_id", "=", state.id)]):
                index.setdefault(self._normalized_city_name(city.name), city.id)
            cache[state.id] = index
        city_id = index.get(self._normalized_city_name(city_name))
        return City.browse(city_id).exists() if city_id else City.browse()

    def _parse_xlsx(self, raw):
        required_sheets = {"PROVEEDORES", "CATEGORIAS", "BANCOS", "DOCUMENTOS"}
        try:
            workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        except Exception as error:
            raise ValidationError(f"El Excel no es válido: {error}") from error

        missing = sorted(required_sheets - set(workbook.sheetnames))
        if missing:
            raise ValidationError(
                "Faltan hojas obligatorias: " + ", ".join(missing)
            )

        expected_headers = {
            "PROVEEDORES": [
                "external_id", "status", "document_type", "document_number",
                "person_type", "legal_name", "email", "phone", "street",
                "street2", "zip", "country_code", "state_code", "city",
                "economic_sector", "major_contributor", "self_retainer",
                "company_type", "vat_regime", "portal_access", "portal_login",
            ],
            "CATEGORIAS": [
                "provider_external_id", "category_code", "subcategory_external_id",
            ],
            "BANCOS": [
                "provider_external_id", "bank_external_id", "account_number",
                "account_type", "account_name",
            ],
            "DOCUMENTOS": [
                "provider_external_id", "document_type", "filename", "s3_key",
                "bucket", "expedition_date",
            ],
        }

        rows_by_sheet = {}
        for sheet_name in required_sheets:
            ws = workbook[sheet_name]
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                raise ValidationError(f"La hoja {sheet_name} está vacía.")
            headers = [self._text(value) for value in rows[0]]
            if headers[: len(expected_headers[sheet_name])] != expected_headers[sheet_name]:
                raise ValidationError(
                    f"La hoja {sheet_name} no tiene las columnas esperadas. "
                    f"Esperado: {', '.join(expected_headers[sheet_name])}"
                )
            parsed = []
            for index, row in enumerate(rows[1:], start=2):
                values = list(row[: len(expected_headers[sheet_name])])
                if not any(value not in (None, "") for value in values):
                    continue
                parsed.append(
                    {
                        "_row": index,
                        **{
                            header: value
                            for header, value in zip(expected_headers[sheet_name], values)
                        },
                    }
                )
            rows_by_sheet[sheet_name] = parsed

        providers = []
        for row in rows_by_sheet["PROVEEDORES"]:
            ext = self._text(row.get("external_id"))
            provider = {
                "source_row": row.get("_row"),
                "external_id": ext,
                "status": self._text(row.get("status")).upper(),
                "document_type": self._text(row.get("document_type")).upper(),
                "document_number": self._text(row.get("document_number")),
                "person_type": self._text(row.get("person_type")).upper(),
                "legal_name": self._text(row.get("legal_name")),
                "email": self._text(row.get("email")).lower(),
                "phone": self._text(row.get("phone")),
                "street": self._text(row.get("street")),
                "street2": self._text(row.get("street2")),
                "zip": self._text(row.get("zip")),
                "country_code": self._text(row.get("country_code")).upper(),
                "state_code": self._text(row.get("state_code")).upper(),
                "city": self._text(row.get("city")),
                "economic_sector": self._text(row.get("economic_sector")).upper(),
                "major_contributor": self._text(row.get("major_contributor")).upper(),
                "self_retainer": self._text(row.get("self_retainer")).upper(),
                "company_type": self._text(row.get("company_type")),
                "vat_regime": self._text(row.get("vat_regime")),
                "portal_access": self._text(row.get("portal_access")).upper(),
                "portal_login": self._text(row.get("portal_login")),
                "categories": [],
                "banks": [],
                "documents": [],
                "source_system": "PORTAL_FINANCIERO",
            }
            providers.append(provider)

        by_ext = {}
        for provider in providers:
            by_ext.setdefault(provider["external_id"], []).append(provider)

        for row in rows_by_sheet["CATEGORIAS"]:
            ext = self._text(row.get("provider_external_id"))
            if ext in by_ext and len(by_ext[ext]) == 1:
                by_ext[ext][0]["categories"].append(
                    {
                        "category_code": self._text(row.get("category_code")).upper(),
                        "subcategory_external_id": self._text(row.get("subcategory_external_id")),
                    }
                )

        for row in rows_by_sheet["BANCOS"]:
            ext = self._text(row.get("provider_external_id"))
            if ext in by_ext and len(by_ext[ext]) == 1:
                by_ext[ext][0]["banks"].append(
                    {
                        "bank_external_id": self._text(row.get("bank_external_id")),
                        "account_number": self._text(row.get("account_number")),
                        "account_type": self._text(row.get("account_type")),
                        "account_name": self._text(row.get("account_name")),
                    }
                )

        for row in rows_by_sheet["DOCUMENTOS"]:
            ext = self._text(row.get("provider_external_id"))
            if ext in by_ext and len(by_ext[ext]) == 1:
                expedition = row.get("expedition_date")
                if isinstance(expedition, datetime):
                    expedition = expedition.date()
                elif expedition and not isinstance(expedition, date):
                    try:
                        expedition = fields.Date.to_date(self._text(expedition))
                    except Exception:
                        expedition = False
                by_ext[ext][0]["documents"].append(
                    {
                        "document_type": self._text(row.get("document_type")).lower(),
                        "filename": self._text(row.get("filename")),
                        "s3_key": self._text(row.get("s3_key")),
                        "bucket": self._text(row.get("bucket")),
                        "expedition_date": expedition.isoformat() if expedition else "",
                    }
                )

        return providers

    def _parse_xml(self, raw):
        # Resolver el XSD mediante la API pública de odoo.tools.
        # La búsqueda ocurre solo al validar XML, nunca al cargar el registry.
        try:
            xsd_path = file_path(
                "cun_erp_provider_management/static/migration/provider_migration_v2.xsd",
                filter_ext=(".xsd",),
            )
        except (FileNotFoundError, ValueError) as error:
            raise ValidationError(
                "No se encontró o no se pudo abrir el XSD de migración del módulo."
            ) from error

        try:
            parser = etree.XMLParser(remove_blank_text=True, recover=False)
            root = etree.fromstring(raw, parser=parser)
        except Exception as error:
            raise ValidationError(f"El XML no está bien formado: {error}") from error

        try:
            schema = etree.XMLSchema(etree.parse(xsd_path))
            schema.assertValid(root)
        except etree.DocumentInvalid as error:
            raise ValidationError(f"El XML no cumple el XSD: {error}") from error
        except (OSError, etree.XMLSchemaParseError) as error:
            raise ValidationError(
                f"No fue posible cargar el XSD de migración: {error}"
            ) from error

        def child_text(node, path):
            child = node.find(path)
            return (child.text or "").strip() if child is not None else ""

        providers = []
        for node in root.findall("./providers/provider"):
            identity = node.find("identity")
            contact = node.find("contact")
            address = contact.find("address") if contact is not None else None
            econ = node.find("economicSector")
            tax = node.find("tax")
            banking = node.find("banking")
            portal = node.find("portal")

            document_type = identity.find("documentType") if identity is not None else None
            person_type = identity.find("personType") if identity is not None else None
            country = address.find("country") if address is not None else None
            state = address.find("state") if address is not None else None
            bank = banking.find("bank") if banking is not None else None

            provider = {
                "source_row": False,
                "external_id": (node.get("externalId") or "").strip(),
                "status": (node.get("status") or "").strip().upper(),
                "document_type": (document_type.get("code") if document_type is not None else "").strip().upper(),
                "document_number": child_text(identity, "documentNumber") if identity is not None else "",
                "person_type": (person_type.get("code") if person_type is not None else "").strip().upper(),
                "legal_name": child_text(identity, "legalName") if identity is not None else "",
                "email": child_text(contact, "email").lower() if contact is not None else "",
                "phone": child_text(contact, "phone") if contact is not None else "",
                "street": child_text(address, "street") if address is not None else "",
                "street2": child_text(address, "street2") if address is not None else "",
                "zip": child_text(address, "zip") if address is not None else "",
                "country_code": (country.get("code") if country is not None else "").strip().upper(),
                "state_code": (state.get("code") if state is not None else "").strip().upper(),
                "city": child_text(address, "city") if address is not None else "",
                "economic_sector": (econ.get("code") if econ is not None else "").strip().upper(),
                "major_contributor": "SI" if child_text(tax, "majorContributor").lower() == "true" else "NO",
                "self_retainer": "SI" if child_text(tax, "selfRetainer").lower() == "true" else "NO",
                "company_type": child_text(tax, "companyType"),
                "vat_regime": child_text(tax, "vatRegime"),
                "portal_access": "SI" if child_text(portal, "access").lower() == "true" else "NO",
                "portal_login": child_text(portal, "login"),
                "categories": [],
                "banks": [],
                "documents": [],
                "source_system": child_text(node.find("source"), "system") if node.find("source") is not None else "PORTAL_FINANCIERO",
            }

            categories = node.find("categories")
            if categories is not None:
                for item in categories.findall("subcategory"):
                    provider["categories"].append(
                        {
                            "category_code": (item.get("categoryCode") or "").strip().upper(),
                            "subcategory_external_id": (item.get("externalId") or "").strip(),
                        }
                    )

            if banking is not None:
                provider["banks"].append(
                    {
                        "bank_external_id": (bank.get("externalId") if bank is not None else "").strip(),
                        "account_number": child_text(banking, "accountNumber"),
                        "account_type": child_text(banking, "accountType"),
                        "account_name": child_text(banking, "accountName"),
                    }
                )

            documents = node.find("documents")
            if documents is not None:
                for item in documents.findall("document"):
                    provider["documents"].append(
                        {
                            "document_type": (item.get("type") or "").strip().lower(),
                            "filename": child_text(item, "filename"),
                            "s3_key": child_text(item, "s3Key"),
                            "bucket": child_text(item, "bucket"),
                            "expedition_date": child_text(item, "expeditionDate"),
                        }
                    )
            providers.append(provider)
        return providers

    def _get_identification_type(self, code):
        Identification = self.env["l10n_latam.identification.type"].sudo()
        document_code = "rut" if code == "NIT" else "national_citizen_id"
        if "l10n_co_document_code" in Identification._fields:
            record = Identification.search(
                [("l10n_co_document_code", "=", document_code)], limit=1
            )
            if record:
                return record
        name = "NIT" if code == "NIT" else "Cédula de ciudadanía"
        return Identification.search([("name", "=ilike", name)], limit=1)

    def _normalize_vat(self, source, identification_type, country):
        Application = self.env["cun.erp.provider.application"].sudo()
        virtual = Application.new(
            {
                "provider_name": source.get("legal_name") or "Migración",
                "identification_type_id": identification_type.id,
                "vat": source.get("document_number"),
                "is_company": source.get("person_type") == "J",
                "email": source.get("email") or "migration@invalid.local",
                "company_id": self.env.company.id,
                "country_id": country.id,
                "major_contributor": "no",
                "self_retainer": "no",
                "tax_company_type": "Común",
                "vat_regime": "Común",
            }
        )
        if source.get("document_type") == "NIT":
            virtual.vat = self._prepare_migration_nit(source.get("document_number"))
            return virtual._normalize_colombian_nit()
        return virtual._normalize_colombian_citizen_id()

    def _find_existing_partner_by_document(self, vat):
        """Match migrated NITs with legacy VATs missing hyphen/DV, without duplicates."""
        Partner = self.env["res.partner"].sudo().with_context(active_test=False)
        if not vat:
            return Partner.browse()
        normalized = re.sub(r"[.\s]", "", vat).upper()
        candidates = {normalized}
        if re.fullmatch(r"[0-9]{9,10}-[0-9]", normalized):
            candidates.add(normalized.replace("-", ""))
            candidates.add(normalized.rsplit("-", 1)[0])
        # On some Odoo.sh databases vat_co holds the legacy identifier while
        # a local database does not have this optional column at all.
        domain = [("vat", "in", list(candidates))]
        if "vat_co" in Partner._fields:
            domain = ["|", *domain, ("vat_co", "in", list(candidates))]
        matches = Partner.search(domain)
        matches = matches.filtered(
            lambda record: (
                re.sub(r"[.\s]", "", record.vat or "").upper() in candidates
                or (
                    "vat_co" in Partner._fields
                    and re.sub(r"[.\s]", "", record.vat_co or "").upper()
                    in candidates
                )
            )
        )
        if len(matches) > 1:
            raise UserError(
                f"Hay {len(matches)} contactos con el mismo NIT histórico "
                f"({vat}). Resuelva el duplicado antes de importar."
            )
        return matches[:1]

    def _validate_s3_key(self, key):
        if not key:
            return False, "Clave S3 vacía"
        try:
            exists = CunS3Service(self.env).exists(key)
        except CunS3Error as error:
            return False, str(error)
        if not exists:
            return False, "El objeto no existe en el bucket AWS S3 configurado"
        return True, False

    def _resolve_migration_bank(self, bank_reference):
        """Busca únicamente bancos existentes en res.bank; jamás crea catálogos.

        Referencias admitidas:
        - código histórico del Portal Financiero (p. ej. 1 o 10);
        - ID externo de Odoo (p. ej. __import__.cun_bank_portal_nequi);
        - name:Nombre exacto (solo si hay una coincidencia inequívoca).

        Permite bancos archivados para conservar vínculos de migraciones
        históricas, sin reactivarlos ni mostrarlos en el Portal CUN.
        """
        Bank = self.env["res.bank"].sudo().with_context(active_test=False)
        reference = str(bank_reference or "").strip()
        if not reference:
            return Bank.browse(), (
                "bank_external_id es obligatorio: indique el ID legado, "
                "el ID externo de Odoo o name:Nombre exacto. "
                "No se acepta una referencia vacía."
            )

        if reference.lower().startswith("name:"):
            name = reference.split(":", 1)[1].strip()
            if not name:
                return Bank.browse(), "Indique un nombre después de name:."
            candidates = Bank.search([("name", "=ilike", name)])
            # =ilike admite patrones; confirmar igualdad literal para no
            # elegir otros bancos por caracteres especiales o alias parciales.
            matches = candidates.filtered(
                lambda bank: (bank.name or "").strip().casefold() == name.casefold()
            )
        elif reference.lower().startswith("xmlid:") or "." in reference:
            xmlid = reference.split(":", 1)[1].strip() if reference.lower().startswith("xmlid:") else reference
            found = self.env.ref(xmlid, raise_if_not_found=False) if xmlid else False
            if not found or found._name != "res.bank":
                return Bank.browse(), f"ID externo de banco no encontrado en res.bank: {xmlid}"
            matches = Bank.browse(found.id).exists()
        else:
            matches = Bank.search(
                [("cun_financial_portal_bank_id", "=", reference)], limit=2
            )

        if not matches:
            return Bank.browse(), f"Banco no encontrado en res.bank: {reference}"
        if len(matches) != 1:
            return Bank.browse(), (
                f"Referencia bancaria ambigua ({reference}): "
                "existen varios bancos; resuelva el duplicado antes de migrar."
            )
        return matches, False

    def _validate_provider(
        self,
        source,
        duplicate_external_ids,
        duplicate_emails=None,
        duplicate_portal_logins=None,
        city_cache=None,
    ):
        errors = []
        warnings = []
        normalized = dict(source)
        duplicate_emails = duplicate_emails or set()
        duplicate_portal_logins = duplicate_portal_logins or set()

        external_id = (source.get("external_id") or "").strip()
        if not external_id:
            errors.append("external_id es obligatorio")
        elif external_id in duplicate_external_ids:
            errors.append("external_id está repetido en PROVEEDORES")

        if (source.get("status") or "").upper() != "ACTIVO":
            return "skipped", ["Solo se migran proveedores con estado ACTIVO"], source

        if source.get("document_type") not in {"NIT", "CC"}:
            errors.append("document_type debe ser NIT o CC")
        if source.get("person_type") not in {"J", "N"}:
            errors.append("person_type debe ser J o N")
        if source.get("document_type") == "NIT" and source.get("person_type") != "J":
            errors.append("NIT debe corresponder a persona jurídica (J)")
        if source.get("document_type") == "CC" and source.get("person_type") != "N":
            errors.append("CC debe corresponder a persona natural (N)")

        for key, label in [
            ("document_number", "document_number"),
            ("legal_name", "legal_name"),
            ("country_code", "country_code"),
        ]:
            if not source.get(key):
                errors.append(f"{label} es obligatorio")

        normalized_email = email_normalize(source.get("email") or "")
        if not normalized_email:
            if source.get("email"):
                errors.append("email no tiene un formato válido")
            else:
                warnings.append("Correo pendiente: el proveedor no tendrá acceso Portal hasta completarlo.")
        else:
            normalized["email"] = normalized_email
            if normalized_email.lower() in duplicate_emails:
                errors.append(
                    f"El correo {normalized_email} está repetido entre proveedores del archivo."
                )

        country = self.env["res.country"].sudo().search(
            [("code", "=", source.get("country_code"))], limit=1
        )
        if not country:
            errors.append(f"País no encontrado: {source.get('country_code')}")
        else:
            normalized["country_id"] = country.id

        State = self.env["res.country.state"].sudo()
        state_record = State.browse()
        state_raw = (source.get("state_code") or "").strip().upper()
        if country and state_raw:
            # The workbook accepts CO-DC (ISO) or DC (native Odoo).
            state_code = state_raw.rsplit("-", 1)[-1]
            country_code = (country.code or "").upper()
            if "-" in state_raw and not state_raw.startswith(country_code + "-"):
                errors.append(
                    f"state_code {state_raw} no corresponde al país {country_code}"
                )
            else:
                state_name = CUN_MIGRATION_STATE_NAMES.get(country_code, {}).get(state_code)
                state_record = State.search([
                    ("country_id", "=", country.id), "|",
                    ("code", "=ilike", state_code),
                    ("name", "=ilike", state_raw),
                ], limit=1)
                if not state_record and state_name:
                    # Avoid duplicating states stored with another code but same name.
                    state_record = State.search([
                        ("country_id", "=", country.id),
                        ("name", "=ilike", state_name),
                    ], limit=1)
                if state_record:
                    normalized["state_id"] = state_record.id
                elif state_name:
                    # Simulation remains read-only: defer state creation to Import.
                    normalized["state_code_to_create"] = state_code
                    normalized["state_name_to_create"] = state_name
                    warnings.append(
                        f"Departamento/estado {state_raw} se creará al importar; "
                        "no se modifica el catálogo durante la simulación."
                    )
                else:
                    errors.append(
                        f"Departamento/estado {state_raw} no reconocido para "
                        f"{country_code}. Verifique el código y nombre oficial "
                        "antes de crear una división administrativa."
                    )
        elif country:
            warnings.append(
                "Departamento/estado pendiente: state_code vacío. "
                "El proveedor histórico deberá completarlo en el Portal."
            )

        if country and source.get("city"):
            if state_record:
                city_record = self._find_city_for_migration(
                    state_record, source["city"], cache=city_cache
                )
                if city_record:
                    normalized["city_id"] = city_record.id
                else:
                    normalized["city_name_to_create"] = source["city"].strip()
                    normalized["city_id"] = False
            elif normalized.get("state_code_to_create"):
                # A new state will exist after import; create its city then.
                normalized["city_name_to_create"] = source["city"].strip()
                normalized["city_id"] = False

        sector = self.env["cun.erp.economic.sector"].sudo().search(
            [("code", "=", source.get("economic_sector")), ("active", "=", True)],
            limit=1,
        ) if source.get("economic_sector") else self.env["cun.erp.economic.sector"].sudo()
        if not sector:
            warnings.append(f"Sector pendiente: {source.get('economic_sector') or 'sin información'}")
        else:
            normalized["economic_sector_id"] = sector.id

        identification_type = self._get_identification_type(source.get("document_type"))
        if not identification_type:
            errors.append(f"Tipo de identificación Odoo no encontrado: {source.get('document_type')}")
        elif country:
            try:
                normalized["identification_type_id"] = identification_type.id
                normalized["normalized_vat"] = self._normalize_vat(
                    source, identification_type, country
                )
            except (ValidationError, UserError) as error:
                errors.append(str(error))

        bool_major = self._bool_code(source.get("major_contributor"))
        bool_self = self._bool_code(source.get("self_retainer"))
        if bool_major is None:
            errors.append("major_contributor debe ser SI o NO")
        else:
            normalized["major_contributor_odoo"] = "yes" if bool_major else "no"
        if bool_self is None:
            errors.append("self_retainer debe ser SI o NO")
        else:
            normalized["self_retainer_odoo"] = "yes" if bool_self else "no"

        if source.get("company_type") not in {
            "Común", "Régimen de tributación simple", "Sin ánimo de lucro"
        }:
            errors.append("company_type no pertenece al catálogo permitido")
        if source.get("vat_regime") not in {"Común", "Simplificado", "Ninguno"}:
            errors.append("vat_regime no pertenece al catálogo permitido")

        portal_raw = (source.get("portal_access") or "").strip()
        # Historical uploads without this optional column default to NO.
        # Never create Portal users without explicit authorization (SI).
        portal_access = self._bool_code(portal_raw) if portal_raw else False
        if portal_access is None:
            errors.append("portal_access solo admite SI o NO (o vacío = NO)")
        else:
            normalized["portal_access_bool"] = portal_access
            login = (source.get("portal_login") or normalized_email or source.get("email") or "").strip()
            if portal_access and not login:
                errors.append("portal_login es obligatorio cuando portal_access=SI")
            if portal_access and not normalized_email:
                errors.append("Debe informar un correo válido para crear acceso Portal")
            normalized["portal_login"] = login

            if portal_access and login.lower() in duplicate_portal_logins:
                errors.append(
                    f"El portal_login {login} está repetido entre proveedores del archivo."
                )

        categories = []
        seen_categories = set()
        for item in source.get("categories") or []:
            try:
                external_id = int(str(item.get("subcategory_external_id") or "").strip())
            except ValueError:
                warnings.append(
                    f"Subcategoría histórica inválida: {item.get('subcategory_external_id')}"
                )
                continue
            category = self.env["res.partner.category"].sudo().search(
                [
                    ("cun_is_provider_category", "=", True),
                    ("parent_id", "!=", False),
                    ("cun_external_id", "=", external_id),
                    ("parent_id.cun_external_code", "=", item.get("category_code")),
                ],
                limit=1,
            )
            if not category:
                warnings.append(
                    f"Subcategoría {external_id} no corresponde a {item.get('category_code')}"
                )
                continue
            if category.id not in seen_categories:
                seen_categories.add(category.id)
                categories.append(category.id)
        if not categories:
            warnings.append("Subcategorías pendientes: se deberán actualizar desde el Portal.")
        normalized["category_ids"] = categories

        banks = source.get("banks") or []
        normalized["bank"] = {}
        if len(banks) != 1:
            warnings.append(
                "Cuenta bancaria pendiente: debe registrar exactamente una cuenta "
                "(en el Excel aparecen %s)." % len(banks)
            )
        else:
            bank_source = banks[0]
            bank, bank_error = self._resolve_migration_bank(
                bank_source.get("bank_external_id")
            )
            bank_ok = bool(bank) and not bank_error
            if bank_error:
                warnings.append(bank_error + ". Debe actualizar la cuenta desde Portal.")
            if not bank_source.get("account_number"):
                warnings.append("Falta número de cuenta bancaria")
                bank_ok = False
            if bank_source.get("account_type") not in {"Ahorros", "Corriente"}:
                warnings.append("Falta tipo de cuenta válido")
                bank_ok = False
            if not bank_source.get("account_name"):
                warnings.append("Falta titular de cuenta")
                bank_ok = False
            if bank_ok:
                normalized["bank_id"] = bank.id
                normalized["bank_resolved_name"] = bank.name
                normalized["bank"] = bank_source
                if not bank.active:
                    warnings.append(f"Banco histórico archivado: {bank.name}")
            else:
                warnings.append("Cuenta bancaria sin validar; se dejará pendiente de actualización.")

        valid_documents = []
        seen_doc_types = set()
        for document in source.get("documents") or []:
            doc_type = document.get("document_type")
            if doc_type not in {"rut", "identity", "bank_reference"}:
                warnings.append(f"Documento omitido por tipo inválido: {doc_type}")
                continue
            if doc_type in seen_doc_types:
                warnings.append(f"Documento duplicado omitido: {doc_type}")
                continue
            if not document.get("s3_key") or not document.get("filename"):
                warnings.append(f"Documento {doc_type} omitido: falta filename o s3_key en DOCUMENTOS")
                continue
            expedition = False
            if document.get("expedition_date"):
                try:
                    expedition = fields.Date.to_date(document.get("expedition_date"))
                except Exception:
                    expedition = False
            if doc_type == "bank_reference":
                if not expedition:
                    warnings.append(
                        "Referencia bancaria vinculada en DOCUMENTOS pero no importable: "
                        "falta expedition_date válida. La regla CUN exige fecha y "
                        "antigüedad máxima de 30 días; no se inventa la fecha."
                    )
                    continue
                today = fields.Date.context_today(self)
                age = (today - expedition).days
                if age < 0 or age > 30:
                    warnings.append(
                        "Referencia bancaria omitida: debe tener máximo 30 días según la regla vigente"
                    )
                    continue
            if self.validate_s3:
                ok, s3_error = self._validate_s3_key(document.get("s3_key"))
                if not ok:
                    warnings.append(
                        f"Documento {doc_type} omitido: S3 no disponible ({s3_error})"
                    )
                    continue
            seen_doc_types.add(doc_type)
            valid_documents.append(
                {
                    **document,
                    "expedition_date": expedition.isoformat() if expedition else "",
                }
            )
        normalized["documents"] = valid_documents
        missing_docs = {"rut", "identity", "bank_reference"} - {
            item["document_type"] for item in valid_documents
        }
        if missing_docs:
            warnings.append(
                "Migración histórica con documentos pendientes o inválidos: "
                + ", ".join(sorted(missing_docs))
                + ". Revise la hoja DOCUMENTOS (vinculada por provider_external_id); "
                "no bloquea importar con advertencias."
            )
        normalized["migration_incomplete"] = bool(
            missing_docs or not categories or not normalized.get("bank_id")
            or not normalized_email or not source.get("phone")
            or not source.get("street") or not source.get("city") or not sector
            or not (normalized.get("state_id") or normalized.get("state_code_to_create"))
        )
        for key, label in (("phone", "Teléfono"), ("street", "Dirección"), ("city", "Ciudad")):
            if not source.get(key):
                warnings.append(label + " pendiente de actualización desde Portal.")

        normalized_vat = normalized.get("normalized_vat")
        try:
            partner = self._find_existing_partner_by_document(normalized_vat)
        except UserError as error:
            errors.append(str(error))
            partner = self.env["res.partner"].sudo().browse()

        normalized["existing_partner_id"] = partner.id or False

        # Ensure the partner model is defined in THIS validation method,
        # not only in the helper or the import stage.
        Partner = self.env["res.partner"].sudo().with_context(active_test=False)

        # --------------------------------------------------------
        # CUN rule: one provider, one email.
        #
        # We do not create a global SQL unique constraint on
        # res.partner.email because standard Odoo contacts/customers
        # can legitimately share addresses. The rule is enforced in
        # the CUN provider workflows.
        # --------------------------------------------------------
        if normalized_email:
            email_partner = Partner.search(
                [
                    ("email", "=ilike", normalized_email),
                    ("active", "=", True),
                ],
                order="id",
                limit=1,
            )
            if email_partner and email_partner != partner:
                errors.append(
                    f"El correo {normalized_email} ya pertenece al contacto "
                    f"{email_partner.display_name}. Cada proveedor CUN debe tener "
                    "un correo único."
                )

            email_application = (
                self.env["cun.erp.provider.application"]
                .sudo()
                .with_context(active_test=False)
                .search(
                    [
                        ("active", "=", True),
                        ("email", "=ilike", normalized_email),
                        (
                            "state",
                            "in",
                            ["draft", "sent", "under_review", "sync_error", "approved"],
                        ),
                    ],
                    order="id desc",
                    limit=1,
                )
            )
            if email_application:
                same_identity = bool(
                    normalized_vat
                    and email_application.vat == normalized_vat
                    and normalized.get("identification_type_id")
                    == email_application.identification_type_id.id
                    and normalized.get("country_id")
                    == email_application.country_id.id
                )
                if not same_identity:
                    errors.append(
                        f"El correo {normalized_email} ya está asociado a la solicitud "
                        f"{email_application.name} de otro proveedor CUN."
                    )

        if portal_access and normalized.get("portal_login"):
            Users = self.env["res.users"].sudo().with_context(active_test=False)
            login_value = normalized["portal_login"]

            user_conflict = Users.search(
                [
                    "|",
                    ("login", "=ilike", login_value),
                    ("email", "=ilike", normalized_email or login_value),
                ],
                order="id",
                limit=1,
            )
            if user_conflict and (not partner or user_conflict.partner_id != partner):
                errors.append(
                    f"El usuario Portal {login_value} ya pertenece a "
                    f"{user_conflict.partner_id.display_name or user_conflict.name}. "
                    "No puede asignarse a otro proveedor."
                )

        if errors:
            return "error", errors + warnings, normalized

        Application = (
            self.env["cun.erp.provider.application"]
            .sudo()
            .with_context(active_test=False)
        )

        # 1) Idempotencia propia de la migración.
        existing_application = Application.search(
            [("cun_migration_external_id", "=", external_id)],
            limit=1,
        )

        # 2) Si no existe por external ID, buscar por la MISMA identidad
        # funcional utilizada por _check_active_duplicate():
        # tipo de identificación + VAT + país + estado activo.
        #
        # No se usa email para decidir identidad porque un proveedor histórico
        # puede haber actualizado su correo desde el onboarding original.
        if (
            not existing_application
            and normalized_vat
            and normalized.get("identification_type_id")
            and normalized.get("country_id")
        ):
            existing_application = Application.search(
                [
                    (
                        "identification_type_id",
                        "=",
                        normalized["identification_type_id"],
                    ),
                    ("vat", "=", normalized_vat),
                    ("country_id", "=", normalized["country_id"]),
                    (
                        "state",
                        "in",
                        ["draft", "sent", "under_review", "approved", "sync_error"],
                    ),
                ],
                order="id desc",
                limit=1,
            )

        # Una solicitud aprobada puede reutilizarse y actualizarse por migración.
        # Una solicitud todavía en trámite NO debe aprobarse silenciosamente.
        if existing_application and existing_application.state != "approved":
            errors.append(
                "Conflicto: existe una solicitud CUN activa "
                f"({existing_application.name}) en estado "
                f"{dict(existing_application._fields['state'].selection).get(existing_application.state, existing_application.state)}. "
                "Revise esa solicitud antes de migrar este proveedor."
            )

        normalized["existing_application_id"] = existing_application.id or False
        normalized["action_hint"] = (
            "Actualizar" if (partner or existing_application) else "Crear"
        )

        if errors:
            return "error", errors + warnings, normalized
        if warnings:
            return "warning", warnings, normalized
        return "valid", [
            f"Listo para {normalized['action_hint'].lower()} proveedor. "
            f"Banco vinculado: {normalized.get('bank_resolved_name') or 'sin resolver'}"
        ], normalized

    def _update_counts(self):
        self.ensure_one()
        counts = {key: 0 for key in ["valid", "warning", "error", "skipped", "imported", "updated"]}
        for line in self.line_ids:
            counts[line.result_state] = counts.get(line.result_state, 0) + 1
        self.write(
            {
                "total_count": len(self.line_ids),
                "valid_count": counts.get("valid", 0),
                "warning_count": counts.get("warning", 0),
                "error_count": counts.get("error", 0),
                "skipped_count": counts.get("skipped", 0),
                "imported_count": counts.get("imported", 0),
                "updated_count": counts.get("updated", 0),
            }
        )

    def action_validate_file(self):
        for batch in self:
            batch._reset_results()
            raw = batch._decode_file()
            providers = batch._parse_xlsx(raw) if batch.file_type == "xlsx" else batch._parse_xml(raw)

            external_ids = [
                item.get("external_id")
                for item in providers
                if item.get("external_id")
            ]
            external_counts = Counter(external_ids)
            duplicate_external_ids = {
                ext for ext, count in external_counts.items() if count > 1
            }

            normalized_file_emails = []
            normalized_file_logins = []
            for item in providers:
                normalized_item_email = email_normalize(item.get("email") or "")
                if normalized_item_email:
                    normalized_file_emails.append(normalized_item_email.lower())

                if batch._bool_code(item.get("portal_access")):
                    login_value = (
                        item.get("portal_login")
                        or normalized_item_email
                        or item.get("email")
                        or ""
                    ).strip()
                    if login_value:
                        normalized_file_logins.append(login_value.lower())

            duplicate_emails = {
                value for value, count in Counter(normalized_file_emails).items()
                if count > 1
            }
            duplicate_portal_logins = {
                value for value, count in Counter(normalized_file_logins).items()
                if count > 1
            }
            city_cache = {}
            Line = self.env["cun.erp.provider.migration.line"].sudo()
            for source in providers:
                result_state, messages, normalized = batch._validate_provider(
                    source,
                    duplicate_external_ids,
                    duplicate_emails=duplicate_emails,
                    duplicate_portal_logins=duplicate_portal_logins,
                    city_cache=city_cache,
                )
                Line.create(
                    {
                        "batch_id": batch.id,
                        "external_id": source.get("external_id") or False,
                        "provider_name": source.get("legal_name") or False,
                        "vat": normalized.get("normalized_vat") or source.get("document_number") or False,
                        "email": normalized.get("email") or source.get("email") or False,
                        "source_status": source.get("status") or False,
                        "result_state": result_state,
                        "action_hint": normalized.get("action_hint") or False,
                        "message": "\n".join(messages),
                        "source_data": normalized,
                        "partner_id": normalized.get("existing_partner_id") or False,
                        "application_id": normalized.get("existing_application_id") or False,
                    }
                )

            batch.write(
                {
                    "state": "validated",
                    "validated_at": fields.Datetime.now(),
                }
            )
            batch._update_counts()
            batch.message_post(
                body=Markup(
                    "<p><strong>Simulación completada.</strong></p>"
                    "<p>Total: {} · Válidos: {} · Advertencias: {} · Errores: {} · Omitidos: {}</p>"
                ).format(
                    batch.total_count,
                    batch.valid_count,
                    batch.warning_count,
                    batch.error_count,
                    batch.skipped_count,
                )
            )
        return True

    def _cun_migration_export_action(self, group):
        """Descarga dinámica sin adjuntos ni copias del Excel en el filestore."""
        self.ensure_one()
        if not self.env.user.has_group(
            "cun_erp_provider_management.group_cun_erp_provider_approver"
        ):
            raise UserError("No tiene permisos para exportar migraciones CUN.")
        if self.state == "draft" or not self.validated_at:
            raise UserError("Primero ejecute Validar / Simular.")
        if group not in ("importables", "errores", "ubicaciones", "todos"):
            raise UserError("Grupo de exportación no permitido.")
        return {
            "type": "ir.actions.act_url",
            "url": f"/cun/proveedores/migracion/{self.id}/exportar/{group}",
            "target": "download",
        }

    def action_export_importables(self):
        return self._cun_migration_export_action("importables")

    def action_export_errors(self):
        return self._cun_migration_export_action("errores")

    def action_export_locations(self):
        return self._cun_migration_export_action("ubicaciones")

    def action_export_all(self):
        return self._cun_migration_export_action("todos")

    def action_import_valid(self):
        for batch in self:
            if batch.state != "validated":
                raise UserError("Primero ejecute Validar / Simular.")

            candidates = batch.line_ids.filtered(
                lambda line: line.result_state in {"valid", "warning"}
            )
            if not candidates:
                raise UserError("No hay proveedores válidos para importar.")

            for line in candidates:
                try:
                    with self.env.cr.savepoint():
                        outcome = line._import_provider()
                    previous_message = (line.message or "").strip()
                    success_message = (
                        "Proveedor importado correctamente."
                        if outcome == "imported"
                        else "Proveedor existente actualizado correctamente."
                    )
                    line.write(
                        {
                            "result_state": outcome,
                            "message": (
                                f"{previous_message}\n{success_message}"
                                if previous_message
                                else success_message
                            ),
                        }
                    )
                except Exception as error:
                    line.write(
                        {
                            "result_state": "error",
                            "message": f"Error durante importación: {error}",
                        }
                    )

            batch._update_counts()
            batch.write(
                {
                    "state": "partial" if batch.error_count else "imported",
                    "imported_at": fields.Datetime.now(),
                    "imported_by_id": self.env.user.id,
                }
            )
            batch.message_post(
                body=Markup(
                    "<p><strong>Importación finalizada.</strong></p>"
                    "<p>Importados: {} · Actualizados: {} · Errores: {} · Omitidos: {}</p>"
                ).format(
                    batch.imported_count,
                    batch.updated_count,
                    batch.error_count,
                    batch.skipped_count,
                )
            )
        return True

    def action_revalidate(self):
        return self.action_validate_file()


class CunErpProviderMigrationLine(models.Model):
    _name = "cun.erp.provider.migration.line"
    _description = "CUN Provider Migration Result"
    _order = "id"

    batch_id = fields.Many2one(
        "cun.erp.provider.migration.batch",
        required=True,
        ondelete="cascade",
        index=True,
    )
    external_id = fields.Char(index=True)
    provider_name = fields.Char()
    vat = fields.Char()
    email = fields.Char()
    source_status = fields.Char()
    result_state = fields.Selection(
        [
            ("valid", "Válido"),
            ("warning", "Advertencia"),
            ("error", "Error"),
            ("skipped", "Omitido"),
            ("imported", "Importado"),
            ("updated", "Actualizado"),
        ],
        required=True,
        index=True,
    )
    action_hint = fields.Char(string="Acción simulada")
    message = fields.Text()
    message_preview = fields.Char(
        string="Motivo (resumen)",
        compute="_compute_message_preview",
    )
    source_data = fields.Json(readonly=True)
    partner_id = fields.Many2one("res.partner", readonly=True, ondelete="set null")
    application_id = fields.Many2one(
        "cun.erp.provider.application", readonly=True, ondelete="set null"
    )
    portal_user_id = fields.Many2one("res.users", readonly=True, ondelete="set null")

    # Clasificación independiente del resultado: un proveedor con ubicación
    # pendiente puede además contener errores fiscales o de duplicidad.
    # Computado y almacenado para que funcione en el dominio del One2many,
    # también para lotes validados con versiones anteriores del addon.
    location_issue = fields.Selection(
        [
            ("ok", "Ubicación identificada"),
            ("missing_country", "Falta país"),
            ("invalid_country", "País no reconocido"),
            ("missing_state", "Falta departamento/estado"),
            ("invalid_state", "Departamento/estado no reconocido"),
        ],
        string="Validación de ubicación",
        compute="_compute_location_diagnostics", store=True, index=True,
    )
    location_note = fields.Char(
        string="Acción pendiente",
        compute="_compute_location_diagnostics", store=True,
    )
    migration_country_code = fields.Char(
        string="País (Excel)",
        compute="_compute_location_diagnostics", store=True,
    )
    migration_state_code = fields.Char(
        string="Departamento/estado (Excel)",
        compute="_compute_location_diagnostics", store=True,
    )

    @api.depends("source_data")
    def _compute_location_diagnostics(self):
        for line in self:
            source = line.source_data or {}
            country = str(source.get("country_code") or "").strip().upper()
            state = str(source.get("state_code") or "").strip().upper()
            if not country:
                issue = "missing_country"
                note = "Bloqueado: confirmar el país real; nunca asignarlo por defecto."
            elif not source.get("country_id"):
                issue = "invalid_country"
                note = "Bloqueado: verificar el código del país en Odoo."
            elif not state:
                issue = "missing_state"
                note = "Advertencia de ubicación: completar región real en el portal."
            elif not (source.get("state_id") or source.get("state_code_to_create")):
                issue = "invalid_state"
                note = "Revisar código de región; el resultado del validador decide el bloqueo."
            else:
                issue = "ok"
                note = "Ubicación identificada; revise otras validaciones del registro."
            line.location_issue = issue
            line.location_note = note
            line.migration_country_code = country
            line.migration_state_code = state

    @api.depends("message")
    def _compute_message_preview(self):
        for line in self:
            short = " ".join((line.message or "").split())
            line.message_preview = (short[:147] + "…") if len(short) > 150 else short

    def action_open_migration_detail(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Detalle de validación CUN",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "views": [(
                self.env.ref(
                    "cun_erp_provider_management.cun_erp_provider_migration_line_view_form"
                ).id, "form"
            )],
            "target": "new",
        }

    def _get_records_from_source(self):
        self.ensure_one()
        source = self.source_data or {}
        return {
            "identification_type": self.env["l10n_latam.identification.type"].sudo().browse(source.get("identification_type_id")).exists(),
            "country": self.env["res.country"].sudo().browse(source.get("country_id")).exists(),
            "state": self.env["res.country.state"].sudo().browse(source.get("state_id")).exists(),
            "city": self.env["res.city"].sudo().browse(source.get("city_id")).exists(),
            "sector": self.env["cun.erp.economic.sector"].sudo().browse(source.get("economic_sector_id")).exists(),
            "categories": self.env["res.partner.category"].sudo().browse(source.get("category_ids") or []).exists(),
            "bank": self.env["res.bank"].sudo().browse(source.get("bank_id")).exists(),
        }

    def _find_partner(self, vat):
        return self.batch_id._find_existing_partner_by_document(vat)

    def _ensure_portal_user(self, partner, login, email):
        self.ensure_one()
        Users = self.env["res.users"].sudo().with_context(active_test=False)
        group_portal = self.env.ref("base.group_portal")
        login = (login or email or "").strip()
        if not login:
            raise UserError("No existe portal_login para crear el usuario Portal.")

        partner_users = partner.with_context(active_test=False).user_ids.sudo()
        internal = partner_users.filtered(lambda user: user._is_internal())[:1]
        if internal:
            raise UserError(
                f"El contacto está asociado al usuario interno {internal.login}."
            )

        desired_user = Users.search([("login", "=", login)], limit=1)
        if desired_user and desired_user.partner_id != partner:
            raise UserError(
                f"El login {login} ya pertenece a otro contacto."
            )
        if desired_user and desired_user._is_internal():
            raise UserError(f"El login {login} pertenece a un usuario interno.")

        portal_user = partner_users.filtered(lambda user: user._is_portal())[:1]
        if desired_user:
            portal_user = desired_user

        if portal_user:
            collision = Users.search(
                [("login", "=", login), ("id", "!=", portal_user.id)], limit=1
            )
            if collision:
                raise UserError(f"No se puede conservar el login {login}: ya está en uso.")
            portal_user.write(
                {
                    "login": login,
                    "email": email,
                    "active": True,
                    "group_ids": [Command.link(group_portal.id)],
                }
            )
            return portal_user

        return Users.with_context(no_reset_password=True).create(
            {
                "name": partner.name,
                "login": login,
                "email": email,
                "partner_id": partner.id,
                "company_id": self.env.company.id,
                "company_ids": [Command.set(self.env.company.ids)],
                "group_ids": [Command.set([group_portal.id])],
                "active": True,
            }
        )

    def _import_provider(self):
        self.ensure_one()
        if self.result_state not in {"valid", "warning"}:
            raise UserError("La línea no está disponible para importación.")

        source = self.source_data or {}
        records = self._get_records_from_source()
        if not records["identification_type"] or not records["country"]:
            raise UserError("Uno o más catálogos cambiaron desde la simulación. Revalide el lote.")

        # Create recognized states at import time only, never while simulating.
        state_code = (source.get("state_code_to_create") or "").strip().upper()
        state_name = (source.get("state_name_to_create") or "").strip()
        if not records["state"] and state_code and state_name:
            country_code = (records["country"].code or "").upper()
            if CUN_MIGRATION_STATE_NAMES.get(country_code, {}).get(state_code) != state_name:
                raise UserError("El departamento/estado cambió desde la simulación. Revalide el lote.")
            State = self.env["res.country.state"].sudo()
            records["state"] = State.search([
                ("country_id", "=", records["country"].id), "|",
                ("code", "=ilike", state_code),
                ("name", "=ilike", state_name),
            ], limit=1)
            if not records["state"]:
                records["state"] = State.create({
                    "country_id": records["country"].id,
                    "code": state_code,
                    "name": state_name,
                })
        elif source.get("state_id") and not records["state"]:
            raise UserError("El departamento/estado fue eliminado después de simular. Revalide el lote.")

        # Keep existing city matching, or create it after its state is available.
        if records["state"] and not records["city"] and source.get("city_name_to_create"):
            city_name = (source.get("city_name_to_create") or "").strip()
            City = self.env["res.city"].sudo()
            normalized_name = self.batch_id._normalized_city_name(city_name)
            existing = City.search([("state_id", "=", records["state"].id)])
            records["city"] = existing.filtered(
                lambda city: self.batch_id._normalized_city_name(city.name)
                == normalized_name
            )[:1]
            if not records["city"]:
                records["city"] = City.create({
                    "name": city_name,
                    "state_id": records["state"].id,
                })

        vat = source.get("normalized_vat")
        existing_partner = self._find_partner(vat)
        existing_before = bool(existing_partner)

        # Revalidar unicidad al importar. Entre Simular e Importar otro
        # usuario podría haber creado un contacto/usuario con el mismo correo.
        normalized_email = email_normalize(source.get("email") or "")
        if source.get("email") and not normalized_email:
            raise UserError("El correo del proveedor no es válido.")

        Partner = self.env["res.partner"].sudo().with_context(active_test=False)
        email_partner = Partner.search(
            [("email", "=ilike", normalized_email), ("active", "=", True)],
            order="id", limit=1,
        ) if normalized_email else Partner.browse()
        if email_partner and email_partner != existing_partner:
            raise UserError(
                f"El correo {normalized_email} ya pertenece al contacto "
                f"{email_partner.display_name}. Cada proveedor CUN debe tener "
                "un correo único."
            )

        Users = self.env["res.users"].sudo().with_context(active_test=False)
        requested_login = (
            source.get("portal_login") or normalized_email
        ).strip()
        if source.get("portal_access_bool"):
            if not normalized_email:
                raise UserError("No puede crear un acceso Portal sin un correo válido.")
            user_conflict = Users.search(
                [
                    "|",
                    ("login", "=ilike", requested_login),
                    ("email", "=ilike", normalized_email),
                ],
                order="id",
                limit=1,
            )
            if (
                user_conflict
                and (
                    not existing_partner
                    or user_conflict.partner_id != existing_partner
                )
            ):
                raise UserError(
                    f"El usuario Portal {requested_login} ya pertenece a "
                    f"{user_conflict.partner_id.display_name or user_conflict.name}. "
                    "No puede asignarse a otro proveedor."
                )

        Application = (
            self.env["cun.erp.provider.application"]
            .sudo()
            .with_context(active_test=False)
        )

        application = Application.search(
            [("cun_migration_external_id", "=", source.get("external_id"))],
            limit=1,
        )

        if not application:
            application = Application.search(
                [
                    (
                        "identification_type_id",
                        "=",
                        records["identification_type"].id,
                    ),
                    ("vat", "=", vat),
                    ("country_id", "=", records["country"].id),
                    (
                        "state",
                        "in",
                        ["draft", "sent", "under_review", "approved", "sync_error"],
                    ),
                ],
                order="id desc",
                limit=1,
            )

        if application and application.state != "approved":
            state_label = dict(application._fields["state"].selection).get(
                application.state, application.state
            )
            raise UserError(
                f"Existe una solicitud CUN activa ({application.name}) "
                f"en estado {state_label}. Revísela antes de migrar este proveedor."
            )

        warning_text = self.message if self.result_state == "warning" else False
        # Retain verified data from the native supplier master when Excel is
        # sparse; migration must not blank a contact that already operates.
        if existing_partner:
            existing_category_ids = existing_partner.category_id.filtered(
                lambda cat: cat.cun_is_provider_category and cat.parent_id
            )
            if not records["categories"] and existing_category_ids:
                records["categories"] = existing_category_ids
            existing_accounts = self.env["res.partner.bank"].sudo().search([
                ("partner_id", "=", existing_partner.id),
            ])
            if not records["bank"] and len(existing_accounts) == 1:
                native_account = existing_accounts[0]
                native_type = getattr(native_account, "cun_account_type", False)
                holder = getattr(native_account, "acc_holder_name", False)
                if all([native_account.bank_id, native_account.acc_number,
                        native_type, holder]):
                    records["bank"] = native_account
                    records["bank_id_override"] = native_account.bank_id.id
                    source["bank"] = {
                        "account_number": native_account.acc_number,
                        "account_type": native_type,
                        "account_name": holder,
                    }
            for key, partner_field in (
                ("email", "email"), ("phone", "phone"),
                ("street", "street"), ("street2", "street2"),
                ("zip", "zip"),
            ):
                if not source.get(key) and existing_partner[partner_field]:
                    source[key] = existing_partner[partner_field]

        bank_source = source.get("bank") or {}
        app_vals = {
            "provider_name": source.get("legal_name"),
            "identification_type_id": records["identification_type"].id,
            "vat": vat,
            "is_company": source.get("person_type") == "J",
            "email": source.get("email"),
            "phone": source.get("phone"),
            "street": source.get("street"),
            "street2": source.get("street2") or False,
            "zip": source.get("zip") or False,
            "country_id": records["country"].id,
            "state_id": records["state"].id,
            "city_id": records["city"].id,
            "company_id": self.env.company.id,
            "economic_sector_id": records["sector"].id,
            "category_ids": [Command.set(records["categories"].ids)],
            "major_contributor": source.get("major_contributor_odoo"),
            "self_retainer": source.get("self_retainer_odoo"),
            "tax_company_type": source.get("company_type"),
            "vat_regime": source.get("vat_regime"),
            "bank_id": records.get("bank_id_override") or records["bank"].id,
            "bank_account_number": bank_source.get("account_number"),
            "bank_account_type": bank_source.get("account_type"),
            "bank_account_name": bank_source.get("account_name"),
            "state": "approved",
            "submitted_at": fields.Datetime.now(),
            "cun_migration_external_id": source.get("external_id"),
            "cun_last_migration_batch_id": self.batch_id.id,
            "cun_migrated_at": fields.Datetime.now(),
            "cun_migration_incomplete": bool(source.get("migration_incomplete")),
            "cun_migration_warning": warning_text,
        }

        if application:
            # A sparse historical Excel must not delete previously verified data.
            if not records["categories"]:
                app_vals.pop("category_ids", None)
            if not records["bank"]:
                for key in ("bank_id", "bank_account_number", "bank_account_type", "bank_account_name"):
                    app_vals.pop(key, None)
            for key in ("email", "phone", "street", "street2", "zip", "city_id", "economic_sector_id"):
                if not app_vals.get(key):
                    app_vals.pop(key, None)
            application.write(app_vals)
        else:
            app_vals["cun_origin"] = "migration"
            application = Application.create(app_vals)

        Document = self.env["cun.erp.provider.document"].sudo()
        for document in source.get("documents") or []:
            doc_type = document.get("document_type")
            official = Document.search(
                [
                    ("application_id", "=", application.id),
                    ("document_type", "=", doc_type),
                ],
                limit=1,
            )
            expedition_date = (
                fields.Date.to_date(document.get("expedition_date"))
                if document.get("expedition_date")
                else False
            )
            doc_vals = {
                "application_id": application.id,
                "document_type": doc_type,
                "storage_key": document.get("s3_key"),
                "s3_custom_name": document.get("s3_key"),
                "s3_bucket": document.get("bucket") or False,
                "filename": document.get("filename"),
                "mime_type": "application/pdf",
                "size": 0,
                "expedition_date": expedition_date,
                "upload_state": "uploaded",
                "error_message": False,
                "uploaded_at": fields.Datetime.now(),
                "s3_response_data": {
                    "migration": True,
                    "fileName": document.get("s3_key"),
                    "bucket": document.get("bucket"),
                    "source_external_id": source.get("external_id"),
                },
            }
            if official:
                official.write(doc_vals)
            else:
                Document.create(doc_vals)

        partner = application.with_context(
            cun_migration_existing_partner_id=existing_partner.id or False
        )._find_or_create_partner().sudo()
        if application.approved_partner_id != partner:
            application.write({"approved_partner_id": partner.id})

        # Spanish is mandatory for historical CUN suppliers, including updates.
        Languages = self.env["res.lang"].sudo().with_context(active_test=False)
        language = Languages.browse()
        for lang_code in ("es_CO", "es_419", "es_ES"):
            language = Languages.search([("code", "=", lang_code)], limit=1)
            if language:
                break
        if not language:
            raise UserError(
                "Instale un idioma español (es_CO, es_419 o es_ES) "
                "antes de ejecutar la migración."
            )
        if not language.active:
            raise UserError(
                f"El idioma {language.code} está archivado. Actívelo antes de migrar."
            )
        language_values = {"lang": language.code}
        # vat_co is an optional field supplied by some Odoo.sh localizations.
        # Never require it, and never create a new field in local environments.
        vat_co_field = partner._fields.get("vat_co")
        if vat_co_field and vat_co_field.type == "char" and not (
            vat_co_field.compute and not vat_co_field.inverse
        ):
            language_values["vat_co"] = vat
        partner.write(language_values)

        # Migration source is authoritative for CUN provider tags only.
        old_cun_categories = partner.category_id.filtered(
            lambda category: category.cun_is_provider_category
        )
        target_categories = records["categories"] | records["categories"].mapped("parent_id")
        category_commands = [Command.unlink(category.id) for category in old_cun_categories]
        category_commands += [Command.link(category.id) for category in target_categories]
        if records["categories"] and category_commands:
            partner.write({"category_id": category_commands})

        # Do not create an empty native bank account for legacy suppliers.
        if all([application.bank_id, application.bank_account_number,
                application.bank_account_type, application.bank_account_name]):
            application._find_or_create_bank_account(partner)

        portal_user = self.env["res.users"].sudo().browse()
        if source.get("portal_access_bool"):
            portal_user = self._ensure_portal_user(
                partner,
                source.get("portal_login"),
                normalized_email,
            )
            portal_user.write({"lang": language.code})

        application._cun_sync_migration_completion()
        snapshot = application._get_partner_source_snapshot()
        snapshot["migration"] = {
            "batch": self.batch_id.name,
            "external_id": source.get("external_id"),
            "source_system": source.get("source_system") or "PORTAL_FINANCIERO",
            "status": "ACTIVO",
            "portal_access": bool(source.get("portal_access_bool")),
            "portal_login": source.get("portal_login"),
            "incomplete": bool(source.get("migration_incomplete")),
        }
        partner.write(
            {
                "cun_financial_portal_id": source.get("external_id"),
                "cun_financial_portal_status": "ACTIVO",
                "cun_sync_state": "synced",
                "cun_last_sync_at": fields.Datetime.now(),
                "cun_sync_error": False,
                "cun_financial_portal_source_data": snapshot,
            }
        )

        application.message_post(
            body=Markup(
                "<p><strong>Proveedor incorporado por migración.</strong></p>"
                "<ul>"
                "<li>Lote: {}</li>"
                "<li>ID externo: {}</li>"
                "<li>Origen: Portal Financiero</li>"
                "<li>Estado origen: ACTIVO</li>"
                "</ul>"
            ).format(
                escape(self.batch_id.name),
                escape(source.get("external_id") or ""),
            )
        )
        partner.message_post(
            body=Markup(
                "<p><strong>Proveedor migrado a Odoo</strong></p>"
                "<ul>"
                "<li><strong>Lote:</strong> {}</li>"
                "<li><strong>ID externo:</strong> {}</li>"
                "<li><strong>Resultado:</strong> proveedor histórico incorporado como aprobado.</li>"
                "<li><strong>Documentos S3 referenciados:</strong> {}</li>"
                "<li><strong>Usuario Portal:</strong> {}</li>"
                "</ul>"
            ).format(
                escape(self.batch_id.name),
                escape(source.get("external_id") or ""),
                len(source.get("documents") or []),
                escape(portal_user.login if portal_user else "No creado"),
            )
        )

        self.write(
            {
                "partner_id": partner.id,
                "application_id": application.id,
                "portal_user_id": portal_user.id or False,
                "action_hint": "Actualizar" if existing_before else "Crear",
            }
        )
        return "updated" if existing_before else "imported"

    def action_open_partner(self):
        self.ensure_one()
        if not self.partner_id:
            return False
        return {
            "type": "ir.actions.act_window",
            "res_model": "res.partner",
            "res_id": self.partner_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_application(self):
        self.ensure_one()
        if not self.application_id:
            return False
        return {
            "type": "ir.actions.act_window",
            "res_model": "cun.erp.provider.application",
            "res_id": self.application_id.id,
            "view_mode": "form",
            "target": "current",
        }
