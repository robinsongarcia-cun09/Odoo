import re
import unicodedata
from datetime import date, datetime
from difflib import SequenceMatcher
from io import BytesIO

try:
    from PyPDF2 import PdfReader
except ImportError:  # Odoo/Python newer environments may expose pypdf instead.
    try:
        from pypdf import PdfReader
    except ImportError:
        PdfReader = None

from stdnum.co import nit as co_nit

from .s3_service import CunS3Error, CunS3Service


class CunDocumentValidationError(Exception):
    """Raised when a provider document cannot be formally validated."""


class CunProviderDocumentValidator:
    """Formal/coherence validator for onboarding provider PDFs.

    Scope intentionally stops short of claiming legal authenticity when no
    authoritative issuer service is consulted.  The objective is to reject a
    random PDF and require evidence coherent with the business data entered in
    Odoo.

    Text extraction order:
      1. PyPDF2/pypdf for digitally-generated PDFs.
      2. Amazon Textract DetectDocumentText for a scanned single-page PDF when
         the configured AWS identity is allowed to call Textract.

    Only derived validation metadata is persisted.  The OCR/full extracted
    text is never written to PostgreSQL or chatter.
    """

    MIN_TEXT_LENGTH = 70
    TEXTRACT_MAX_BYTES = 10 * 1024 * 1024

    CO_RUT_CORE_MARKERS = (
        "registro unico tributario",
        "direccion de impuestos y aduanas nacionales",
        "dian",
    )
    CO_RUT_CURRENT_MARKERS = (
        "la dian certifica",
        "codigo de verificacion",
        "fecha generacion",
        "fecha de generacion",
    )
    FOREIGN_TAX_MARKERS = (
        "tax identification",
        "taxpayer identification",
        "tax registration",
        "vat registration",
        "tax certificate",
        "fiscal identification",
        "identificacion fiscal",
        "registro fiscal",
        "registro tributario",
    )
    CO_ID_MARKERS = (
        "republica de colombia",
        "cedula de ciudadania",
        "registraduria",
        "cedula digital",
        "cedula de ciudadania digital",
    )
    FOREIGN_ID_MARKERS = (
        "passport",
        "pasaporte",
        "identity card",
        "identity document",
        "documento de identidad",
        "national identity",
        "documento nacional",
    )
    BANK_MARKERS = (
        "certificacion bancaria",
        "certifica",
        "cuenta",
        "titular",
        "entidad bancaria",
    )

    def __init__(self, env):
        self.env = env

    @staticmethod
    def _ascii(value):
        text = unicodedata.normalize("NFKD", str(value or ""))
        text = text.encode("ascii", "ignore").decode("ascii").lower()
        text = re.sub(r"\s+", " ", text)
        return text.strip()

    @classmethod
    def _alnum(cls, value):
        return re.sub(r"[^a-z0-9]+", "", cls._ascii(value))

    @classmethod
    def _digits(cls, value):
        return re.sub(r"\D+", "", str(value or ""))

    @classmethod
    def _name_score(cls, expected, text):
        expected_norm = cls._ascii(expected)
        text_norm = cls._ascii(text)
        if not expected_norm:
            return 0.0
        if expected_norm in text_norm:
            return 1.0

        important_tokens = [
            token
            for token in re.findall(r"[a-z0-9]+", expected_norm)
            if len(token) >= 3
            and token not in {"sas", "s", "sa", "ltda", "limitada", "the", "de", "del"}
        ]
        if important_tokens:
            matched = sum(1 for token in important_tokens if token in text_norm)
            token_score = matched / len(important_tokens)
        else:
            token_score = 0.0

        # Sequence matching against a complete OCR page tends to be weak, so it
        # is only a secondary signal behind token coverage.
        seq_score = SequenceMatcher(None, expected_norm, text_norm[: max(500, len(expected_norm) * 8)]).ratio()
        return max(token_score, seq_score)

    @staticmethod
    def _marker_count(text, markers):
        return sum(1 for marker in markers if marker in text)

    @staticmethod
    def _safe_date(value):
        if not value:
            return False
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        try:
            return date.fromisoformat(str(value))
        except (TypeError, ValueError):
            return False

    @classmethod
    def _date_variants(cls, value):
        value = cls._safe_date(value)
        if not value:
            return []
        months_es = [
            "enero", "febrero", "marzo", "abril", "mayo", "junio",
            "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
        ]
        month = months_es[value.month - 1]
        variants = {
            value.strftime("%d/%m/%Y"),
            value.strftime("%d-%m-%Y"),
            value.strftime("%Y-%m-%d"),
            value.strftime("%d.%m.%Y"),
            value.strftime("%d/%m/%y"),
            f"{value.day} de {month} de {value.year}",
            f"{value.day} de {month} del {value.year}",
            f"{value.day} {month} {value.year}",
        }
        return [cls._ascii(item) for item in variants]

    def _extract_pdf_text(self, content):
        text = ""
        page_count = 0
        engine = "none"
        local_error = False

        if PdfReader is not None:
            try:
                reader = PdfReader(BytesIO(content))
                page_count = len(reader.pages)
                chunks = []
                for page in reader.pages[:8]:
                    chunks.append(page.extract_text() or "")
                text = "\n".join(chunks).strip()
                engine = "pypdf"
            except Exception as error:  # malformed but technically signed PDFs are handled here too
                local_error = str(error)

        if len(self._ascii(text)) >= self.MIN_TEXT_LENGTH:
            return text, engine, page_count, False

        # OCR fallback for scans.  Textract synchronous PDF processing is kept
        # deliberately bounded: single page and <=10MB.  Larger/multipage scans
        # need asynchronous infrastructure and are reported as observed rather
        # than silently trusted.
        if page_count and page_count > 1:
            return text, engine, page_count, "El PDF es escaneado/multipágina y no contiene texto suficiente para una validación automática segura."
        if len(content) > self.TEXTRACT_MAX_BYTES:
            return text, engine, page_count, "El PDF requiere OCR pero supera 10 MB, límite del OCR sincrónico configurado."

        try:
            service = CunS3Service(self.env)
            textract = service.aws_client("textract")
            response = textract.detect_document_text(Document={"Bytes": content})
            lines = [
                block.get("Text", "")
                for block in response.get("Blocks", [])
                if block.get("BlockType") == "LINE" and block.get("Text")
            ]
            ocr_text = "\n".join(lines).strip()
            if ocr_text:
                text = ocr_text
                engine = "aws_textract"
                page_count = page_count or 1
        except Exception as error:
            return text, engine, page_count, (
                "No fue posible leer suficiente contenido del PDF para validar el documento. "
                "Cargue un PDF digital legible o contacte al equipo CUN si el documento es escaneado."
            )

        if len(self._ascii(text)) < self.MIN_TEXT_LENGTH:
            return text, engine, page_count, "El documento no contiene texto legible suficiente para validar su contenido."
        return text, engine, page_count, False

    def validate(self, document_type, content, context):
        if document_type not in {"rut", "identity", "bank_reference"}:
            raise CunDocumentValidationError("Tipo documental CUN no soportado.")

        text, engine, page_count, extraction_observation = self._extract_pdf_text(content)
        normalized = self._ascii(text)
        # Nunca elevar certificados declarados expresamente ficticios a "valid".
        # Las antiguas muestras del kit QA no son documentos emitidos por bancos.
        if any(marker in normalized for marker in (
            "documento ficticio", "prueba de software - no oficial",
            "documento simulado - no oficial", "plantilla de validacion de reconocimiento documental",
        )):
            return self._result(
                "rejected", "documento_simulado",
                "Archivo identificado expresamente como documento ficticio o de pruebas: no es válido para registrar un proveedor real.",
                engine, page_count, {"synthetic_document": True},
            )
        if extraction_observation:
            local_result = self._result(
                state="observed",
                document_class="unreadable",
                summary=extraction_observation,
                engine=engine,
                page_count=page_count,
                signals={"text_readable": False},
            )
            return local_result

        if document_type == "rut":
            local_result = self._validate_tax_document(normalized, engine, page_count, context)
        elif document_type == "identity":
            local_result = self._validate_identity(normalized, engine, page_count, context)
        else:
            local_result = self._validate_bank_reference(normalized, engine, page_count, context)

        # Política CUN: sin servicios de inteligencia artificial externos.
        # Mantener OCR y reglas locales, incluso si no se puede extraer texto.
        return local_result

    @staticmethod
    def _agent_unavailable_result(local_result, reason):
        result = dict(local_result)
        data = dict(result.get("validation_data") or {})
        data["ai"] = {
            "used": False,
            "decision": "observed",
            "confidence": 0.0,
            "reason": reason,
        }
        result["validation_data"] = data
        result["validation_state"] = (
            "rejected" if local_result.get("validation_state") == "rejected" else "observed"
        )
        result["validation_summary"] = (
            f"{local_result.get('validation_summary') or ''} "
            f"Agente IA obligatorio no disponible: {reason}"
        ).strip()
        result["ai_agent_used"] = False
        result["ai_provider"] = False
        result["ai_model"] = False
        result["ai_decision"] = "observed"
        result["ai_confidence"] = 0.0
        result["ai_response_id"] = False
        result["ai_validation_reason"] = reason
        return result

    @staticmethod
    def _merge_agent_result(local_result, ai_result):
        severity = {"valid": 0, "observed": 1, "rejected": 2}
        local_state = local_result.get("validation_state") or "observed"
        ai_state = ai_result.get("decision") or "observed"
        final_state = max((local_state, ai_state), key=lambda value: severity.get(value, 1))

        data = dict(local_result.get("validation_data") or {})
        data["ai"] = {
            "used": True,
            "provider": ai_result.get("provider") or "ai",
            "model": ai_result.get("model") or "",
            "response_id": ai_result.get("response_id") or "",
            "decision": ai_state,
            "confidence": ai_result.get("confidence") or 0.0,
            "document_class": ai_result.get("document_class") or "",
            "expected_document_type_match": bool(ai_result.get("expected_document_type_match")),
            "identifier_match": bool(ai_result.get("identifier_match")),
            "name_match": bool(ai_result.get("name_match")),
            "bank_match": bool(ai_result.get("bank_match")),
            "account_match": bool(ai_result.get("account_match")),
            "date_match": bool(ai_result.get("date_match")),
            "format_status": ai_result.get("format_status") or "unknown",
            "reason": ai_result.get("reason") or "",
            "observations": ai_result.get("observations") or [],
        }

        ai_reason = (ai_result.get("reason") or "").strip()
        local_summary = (local_result.get("validation_summary") or "").strip()
        summary = "Agente IA CUN: %s" % (ai_reason or "análisis estructurado completado")
        if local_summary:
            summary += " | Reglas CUN: %s" % local_summary

        return {
            **local_result,
            "validation_state": final_state,
            "document_class": local_result.get("document_class") or ai_result.get("document_class") or "unknown",
            "validation_summary": summary,
            "validation_engine": "%s + %s:%s" % (
                local_result.get("validation_engine") or "none",
                ai_result.get("provider") or "ai",
                ai_result.get("model") or "model",
            ),
            "validation_data": data,
            "ai_agent_used": True,
            "ai_provider": ai_result.get("provider") or "ai",
            "ai_model": ai_result.get("model") or "",
            "ai_decision": ai_state,
            "ai_confidence": float(ai_result.get("confidence") or 0.0),
            "ai_response_id": ai_result.get("response_id") or "",
            "ai_validation_reason": ai_reason,
        }

    def _validate_tax_document(self, text, engine, page_count, context):
        expected_vat = str(context.get("vat") or "").strip()
        expected_digits = self._digits(expected_vat)
        expected_name = context.get("provider_name") or ""
        country_code = (context.get("country_code") or "CO").upper()
        name_score = self._name_score(expected_name, text)
        text_digits = self._digits(text)
        id_match = bool(expected_digits and expected_digits in text_digits)

        co_markers = self._marker_count(text, self.CO_RUT_CORE_MARKERS)
        current_markers = self._marker_count(text, self.CO_RUT_CURRENT_MARKERS)

        if co_markers >= 2:
            # Portal NIT format already enforces a valid DIAN modulus-11 DV.  We
            # repeat the check here so the document validation result is
            # self-contained and traceable.
            dv_valid = False
            if expected_digits:
                try:
                    dv_valid = co_nit.is_valid(expected_digits)
                except Exception:
                    dv_valid = False

            if not id_match:
                return self._result(
                    "rejected", "rut_colombia", "El NIT/DV del PDF no coincide con el NIT registrado en la solicitud.",
                    engine, page_count,
                    {"dian_markers": co_markers, "nit_match": False, "name_score": round(name_score, 3), "dv_valid": dv_valid},
                )
            if not dv_valid:
                return self._result(
                    "rejected", "rut_colombia", "El NIT/DV asociado a la solicitud no supera la validación módulo 11 DIAN.",
                    engine, page_count,
                    {"dian_markers": co_markers, "nit_match": True, "name_score": round(name_score, 3), "dv_valid": False},
                )
            if name_score < 0.60:
                return self._result(
                    "rejected", "rut_colombia", "La razón social/nombre detectado en el RUT no coincide suficientemente con la solicitud.",
                    engine, page_count,
                    {"dian_markers": co_markers, "nit_match": True, "name_score": round(name_score, 3), "dv_valid": True},
                )
            if current_markers < 1:
                # El RUT es indefinido (DIAN); las versiones previas a 2025 no
                # necesariamente contienen el pie de generación ni marcadores
                # contemporáneos. Se valida consistencia, no autenticidad.
                return self._result(
                    "valid", "rut_colombia_historico",
                    "RUT de formato anterior: DIAN, NIT/DV y nombre coherentes. Su antigüedad no invalida el RUT; la autenticidad requiere revisión de CUN.",
                    engine, page_count,
                    {"dian_markers": co_markers, "current_markers": current_markers, "nit_match": True, "name_score": round(name_score, 3), "dv_valid": True, "historical_review": True},
                )
            return self._result(
                "valid", "rut_colombia_actual",
                "RUT colombiano reconocido: DIAN, NIT/DV y razón social son coherentes con la solicitud. La revisión humana conserva la verificación de autenticidad/QR.",
                engine, page_count,
                {"dian_markers": co_markers, "current_markers": current_markers, "nit_match": True, "name_score": round(name_score, 3), "dv_valid": True},
            )

        foreign_markers = self._marker_count(text, self.FOREIGN_TAX_MARKERS)
        if foreign_markers >= 1:
            if country_code == "CO":
                return self._result(
                    "rejected", "tax_foreign",
                    "El archivo parece ser un documento tributario extranjero, pero la solicitud está registrada en Colombia.",
                    engine, page_count,
                    {"foreign_tax_markers": foreign_markers, "id_match": id_match, "name_score": round(name_score, 3)},
                )
            if not id_match or name_score < 0.60:
                return self._result(
                    "rejected", "tax_foreign",
                    "El documento tributario extranjero no coincide con el identificador fiscal y/o nombre informado por el proveedor.",
                    engine, page_count,
                    {"foreign_tax_markers": foreign_markers, "id_match": id_match, "name_score": round(name_score, 3)},
                )
            return self._result(
                "valid", "tax_foreign",
                "Documento tributario extranjero reconocido formalmente y coherente con el identificador/nombre informado. La autenticidad del emisor requiere revisión o integración con la autoridad del país.",
                engine, page_count,
                {"foreign_tax_markers": foreign_markers, "id_match": True, "name_score": round(name_score, 3)},
            )

        return self._result(
            "rejected", "unknown_tax_document",
            "El PDF no presenta elementos suficientes para reconocerlo como RUT DIAN ni como documento tributario oficial equivalente.",
            engine, page_count,
            {"dian_markers": co_markers, "foreign_tax_markers": foreign_markers},
        )

    def _validate_identity(self, text, engine, page_count, context):
        expected_vat = str(context.get("vat") or "").strip()
        expected_digits = self._digits(expected_vat)
        expected_name = context.get("provider_name") or ""
        person_type = context.get("person_type") or ("legal" if context.get("is_company") else "natural")
        country_code = (context.get("country_code") or "CO").upper()
        text_digits = self._digits(text)
        id_match = bool(expected_digits and expected_digits in text_digits)
        name_score = self._name_score(expected_name, text)

        co_markers = self._marker_count(text, self.CO_ID_MARKERS)
        foreign_markers = self._marker_count(text, self.FOREIGN_ID_MARKERS)

        if country_code == "CO" and co_markers < 2:
            return self._result(
                "rejected", "identity_unknown",
                "El PDF no presenta elementos suficientes para reconocer un documento de identidad colombiano.",
                engine, page_count,
                {"colombia_id_markers": co_markers, "foreign_id_markers": foreign_markers},
            )
        if country_code != "CO" and foreign_markers < 1 and co_markers < 2:
            return self._result(
                "rejected", "identity_unknown",
                "El PDF no presenta elementos suficientes para reconocer un documento de identidad oficial.",
                engine, page_count,
                {"colombia_id_markers": co_markers, "foreign_id_markers": foreign_markers},
            )

        # For natural persons the identity number/name are business data already
        # known by the registration and therefore must agree with the document.
        # For a legal entity this PDF normally belongs to the legal
        # representative, whose identity is not captured by the current wizard;
        # in that case we validate document form and leave person matching to
        # the CUN approver instead of inventing a correlation.
        if person_type == "natural":
            if not id_match:
                return self._result(
                    "rejected", "identity_colombia" if co_markers >= 2 else "identity_foreign",
                    "El número del documento de identidad no coincide con el registrado en la solicitud.",
                    engine, page_count,
                    {"id_match": False, "name_score": round(name_score, 3), "colombia_id_markers": co_markers},
                )
            if name_score < 0.50:
                return self._result(
                    "rejected", "identity_colombia" if co_markers >= 2 else "identity_foreign",
                    "El nombre detectado en el documento de identidad no coincide suficientemente con la solicitud.",
                    engine, page_count,
                    {"id_match": True, "name_score": round(name_score, 3), "colombia_id_markers": co_markers},
                )

        return self._result(
            "valid", "identity_colombia" if co_markers >= 2 else "identity_foreign",
            (
                "Documento de identidad reconocido y coherente con la solicitud."
                if person_type == "natural"
                else "Documento de identidad reconocido formalmente. Para persona jurídica, la correspondencia con el representante legal se conserva para revisión CUN porque ese dato no hace parte todavía del formulario público."
            ),
            engine, page_count,
            {"id_match": id_match if person_type == "natural" else None, "name_score": round(name_score, 3) if person_type == "natural" else None, "colombia_id_markers": co_markers, "foreign_id_markers": foreign_markers},
        )

    @classmethod
    def _bank_aliases(cls, bank_name):
        """Equivalencias de marca reconocibles en certificaciones históricas.
        Nunca se usan para equiparar DAVIbank con Davivienda: son bancos distintos.
        """
        bank = cls._ascii(bank_name)
        aliases = {
            "bancolombia": ("bancolombia",),
            "davivienda": ("banco davivienda", "davivienda"),
            "davibank": ("davibank", "scotiabank colpatria", "banco colpatria", "red multibanca colpatria"),
            "scotiabank colpatria": ("davibank", "scotiabank colpatria", "banco colpatria", "red multibanca colpatria"),
            "bbva": ("bbva", "banco bilbao vizcaya argentaria"),
            "itau": ("itau", "itau corpbanca", "banco corpbanca"),
            "banco caja social": ("banco caja social", "caja social"),
            "caja social": ("banco caja social", "caja social"),
            "banco agrario de colombia": ("banco agrario de colombia", "banagrario", "banco agrario"),
            "banco de bogota": ("banco de bogota", "banco bogota"),
            "banco gnb sudameris": ("banco gnb sudameris", "gnb sudameris"),
        }
        for key, names in aliases.items():
            if key in bank:
                return tuple(cls._ascii(name) for name in names)
        return (bank,) if bank else ()

    @classmethod
    def _bank_matches(cls, bank_name, text):
        return any(re.search(r"(?<![a-z])" + re.escape(alias) + r"(?![a-z])", text)
                   for alias in cls._bank_aliases(bank_name))

    def _validate_bank_reference(self, text, engine, page_count, context):
        bank_name = context.get("bank_name") or ""
        account_number = str(context.get("bank_account_number") or "").strip()
        account_type = self._ascii(context.get("bank_account_type") or "")
        account_name = context.get("bank_account_name") or context.get("provider_name") or ""
        expedition_date = context.get("expedition_date")

        bank_score = 1.0 if self._bank_matches(bank_name, text) else 0.0
        holder_score = self._name_score(account_name, text)
        marker_count = self._marker_count(text, self.BANK_MARKERS)

        account_digits = self._digits(account_number)
        text_digits = self._digits(text)
        account_match = bool(account_digits and account_digits in text_digits)
        masked_match = bool(
            account_digits
            and len(account_digits) >= 4
            and re.search(r"(?:[x*#]{2,})\s*[-:]?\s*" + re.escape(account_digits[-4:]) + r"\b", text)
        )
        type_match = bool(account_type and (
            account_type in text
            or (account_type == "ahorros" and re.search(r"\bahorro\b", text))
            or (account_type == "corriente" and re.search(r"\bcuenta\s+corriente\b", text))
        ))
        date_match = any(variant in text for variant in self._date_variants(expedition_date))

        reasons = []
        if marker_count < 2:
            reasons.append("no se reconoce como certificación/referencia bancaria")
        if not bank_name or bank_score < 0.45:
            reasons.append("el banco del documento no coincide con el banco seleccionado")
        if not (account_match or masked_match):
            reasons.append("no se pudo relacionar el número de cuenta con la cuenta registrada")
        if account_name and holder_score < 0.50:
            reasons.append("el titular del documento no coincide suficientemente con el nombre de la cuenta")
        if account_type and not type_match:
            reasons.append("no se identifica el tipo de cuenta seleccionado")
        if expedition_date and not date_match:
            reasons.append("la fecha de expedición informada no fue localizada en el documento")

        signals = {
            "bank_markers": marker_count,
            "bank_score": round(bank_score, 3),
            "holder_score": round(holder_score, 3),
            "account_match": account_match,
            "masked_account_match": masked_match,
            "account_type_match": type_match,
            "expedition_date_match": date_match,
        }
        if reasons:
            return self._result(
                "rejected", "bank_certificate",
                "La referencia/certificación bancaria no supera la validación documental: " + "; ".join(reasons) + ".",
                engine, page_count, signals,
            )

        if masked_match and not account_match:
            return self._result(
                "observed", "bank_certificate_masked",
                "La cuenta aparece parcialmente oculta. CUN debe verificar el número completo con el banco; no se valida automáticamente.",
                engine, page_count, signals,
            )

        return self._result(
            "valid", "bank_certificate",
            "Certificación/referencia bancaria reconocida y coherente con banco, titular, cuenta, tipo de cuenta y fecha informados.",
            engine, page_count, signals,
        )

    @staticmethod
    def _result(state, document_class, summary, engine, page_count, signals):
        return {
            "validation_state": state,
            "document_class": document_class,
            "validation_summary": summary,
            "validation_engine": engine or "none",
            "validation_data": {
                "page_count": page_count or 0,
                **(signals or {}),
            },
        }
