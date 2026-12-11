import json
import logging
import os
import re

import requests

from .credential_crypto import CunCredentialCrypto, CunCredentialError

_logger = logging.getLogger(__name__)


class CunDocumentAIAgentError(Exception):
    """Safe functional error for the CUN document AI agent."""


class CunDocumentAIAgent:
    """LLM agent for provider document validation.

    Supported providers are Google Gemini and OpenAI.  The provider-specific
    transport is isolated here; the deterministic CUN rules remain outside the
    LLM and always have final precedence.
    """

    PROVIDER_DEFAULTS = {
        "gemini": {
            "model": "gemini-2.5-flash",
            "base_url": "https://generativelanguage.googleapis.com/v1beta",
            "label": "Google Gemini",
        },
        "openai": {
            "model": "gpt-5.4-mini",
            "base_url": "https://api.openai.com/v1",
            "label": "OpenAI",
        },
    }

    SCHEMA = {
        "type": "object",
        "properties": {
            "document_class": {"type": "string"},
            "decision": {"type": "string", "enum": ["valid", "observed", "rejected"]},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            "expected_document_type_match": {"type": "boolean"},
            "identifier_match": {"type": "boolean"},
            "name_match": {"type": "boolean"},
            "bank_match": {"type": "boolean"},
            "account_match": {"type": "boolean"},
            "date_match": {"type": "boolean"},
            "format_status": {"type": "string", "enum": ["current", "old", "unknown", "not_applicable"]},
            "reason": {"type": "string"},
            "observations": {"type": "array", "items": {"type": "string"}},
        },
        "required": [
            "document_class", "decision", "confidence",
            "expected_document_type_match", "identifier_match", "name_match",
            "bank_match", "account_match", "date_match", "format_status",
            "reason", "observations",
        ],
        "additionalProperties": False,
    }

    SYSTEM_PROMPT = """Eres el Agente IA Documental CUN para onboarding de proveedores en Odoo.
Tu función es analizar EXCLUSIVAMENTE el texto extraído del PDF y los datos esperados entregados por Odoo.
No inventes datos ausentes y no afirmes autenticidad legal absoluta.
Clasifica si el archivo corresponde al tipo documental solicitado y si es coherente con los datos del proveedor.

Reglas por tipo:
- rut: distinguir RUT colombiano actual/antiguo o documento tributario extranjero. Verificar señales DIAN, NIT/DV, razón social y formato. Un RUT antiguo o sin suficientes señales actuales debe quedar observed, no valid.
- identity: verificar que sea un documento oficial de identidad y, para persona natural, coherencia de identificación y nombre. Para persona jurídica, no inventar relación con representante legal si Odoo no la suministra.
- bank_reference: verificar que parezca certificación/referencia bancaria, banco, cuenta o últimos dígitos, titular, tipo de cuenta y fecha cuando estén disponibles.

Decisión:
- rejected: tipo documental incorrecto o contradicción clara con datos esperados.
- observed: documento plausible pero incompleto, antiguo, ambiguo o con evidencia insuficiente.
- valid: documento correcto y suficientemente coherente para continuar con las reglas CUN.
Devuelve SOLO un objeto JSON que cumpla exactamente la estructura solicitada."""

    def __init__(self, env, configuration=None):
        self.env = env
        self.configuration = configuration or self._configuration()

    def _configuration(self):
        config = self.env.ref(
            "cun_erp_provider_management.cun_document_ai_configuration_default",
            raise_if_not_found=False,
        )
        if not config:
            config = self.env["cun.document.ai.configuration"].sudo().search([], limit=1)
        return config.sudo() if config else config

    def _provider(self):
        provider = (self.configuration.provider or "gemini").strip().lower()
        if provider not in self.PROVIDER_DEFAULTS:
            raise CunDocumentAIAgentError("Proveedor IA no soportado: %s." % provider)
        return provider

    def _credentials(self):
        config = self.configuration
        if not config or not config.active:
            raise CunDocumentAIAgentError("El Agente IA Documental CUN no está habilitado.")

        provider = self._provider()
        if provider == "gemini":
            for variable in (
                "CUN_PROVIDER_GEMINI_API_KEY",
                "CUN_DOC_GEMINI_API_KEY",
                "GEMINI_API_KEY",
                "GOOGLE_API_KEY",
            ):
                value = (os.getenv(variable) or "").strip()
                if value:
                    return value
        else:
            for variable in ("CUN_PROVIDER_OPENAI_API_KEY", "OPENAI_API_KEY"):
                value = (os.getenv(variable) or "").strip()
                if value:
                    return value

        if not config.api_key_encrypted:
            raise CunDocumentAIAgentError(
                "El Agente IA Documental CUN no tiene API key disponible para %s."
                % self.PROVIDER_DEFAULTS[provider]["label"]
            )
        try:
            key = CunCredentialCrypto.decrypt(config.api_key_encrypted)
        except CunCredentialError as error:
            raise CunDocumentAIAgentError(str(error)) from error
        if not key:
            raise CunDocumentAIAgentError("La API key del Agente IA Documental CUN está vacía.")
        return key

    @staticmethod
    def _error_detail(response):
        try:
            data = response.json() or {}
            error = data.get("error") or {}
            if isinstance(error, dict):
                return str(error.get("message") or error.get("status") or "")[:800]
            return str(error)[:800]
        except Exception:
            return (response.text or "")[:800]

    @staticmethod
    def _extract_openai_output_text(payload):
        if isinstance(payload.get("output_text"), str) and payload.get("output_text"):
            return payload["output_text"]
        chunks = []
        for item in payload.get("output") or []:
            if item.get("type") != "message":
                continue
            for content in item.get("content") or []:
                if content.get("type") == "output_text" and content.get("text"):
                    chunks.append(content["text"])
        return "\n".join(chunks).strip()

    @staticmethod
    def _extract_gemini_output_text(payload):
        chunks = []
        for candidate in payload.get("candidates") or []:
            content = candidate.get("content") or {}
            for part in content.get("parts") or []:
                if part.get("text"):
                    chunks.append(part["text"])
            if chunks:
                break
        return "\n".join(chunks).strip()

    @staticmethod
    def _json_from_text(text):
        raw = (text or "").strip()
        if raw.startswith("```"):
            raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.I)
            raw = re.sub(r"\s*```$", "", raw)
        try:
            return json.loads(raw)
        except Exception:
            match = re.search(r"\{.*\}", raw, flags=re.S)
            if match:
                try:
                    return json.loads(match.group(0))
                except Exception:
                    pass
        raise CunDocumentAIAgentError("El Agente IA no devolvió un JSON válido.")

    @classmethod
    def _validate_result(cls, result):
        if not isinstance(result, dict):
            raise CunDocumentAIAgentError("La respuesta estructurada del Agente IA no es un objeto JSON.")
        missing = [field for field in cls.SCHEMA["required"] if field not in result]
        if missing:
            raise CunDocumentAIAgentError(
                "La respuesta del Agente IA está incompleta. Faltan: %s." % ", ".join(missing)
            )
        if result.get("decision") not in {"valid", "observed", "rejected"}:
            raise CunDocumentAIAgentError("Decisión IA no válida.")
        if result.get("format_status") not in {"current", "old", "unknown", "not_applicable"}:
            raise CunDocumentAIAgentError("Estado de formato IA no válido.")
        try:
            confidence = float(result.get("confidence"))
        except (TypeError, ValueError) as error:
            raise CunDocumentAIAgentError("Confianza IA no válida.") from error
        if confidence < 0 or confidence > 1:
            raise CunDocumentAIAgentError("La confianza IA debe estar entre 0 y 1.")
        result["confidence"] = confidence
        for field in (
            "expected_document_type_match", "identifier_match", "name_match",
            "bank_match", "account_match", "date_match",
        ):
            if not isinstance(result.get(field), bool):
                raise CunDocumentAIAgentError("El campo IA %s debe ser booleano." % field)
        if not isinstance(result.get("observations"), list):
            raise CunDocumentAIAgentError("Las observaciones IA deben ser una lista.")
        result["observations"] = [str(item)[:500] for item in result["observations"][:20]]
        result["document_class"] = str(result.get("document_class") or "")[:120]
        result["reason"] = str(result.get("reason") or "")[:2000]
        return result

    def _request_openai(self, input_payload, api_key, base_url, model, timeout):
        body = {
            "model": model,
            "store": False,
            "input": [
                {"role": "system", "content": [{"type": "input_text", "text": self.SYSTEM_PROMPT}]},
                {"role": "user", "content": [{"type": "input_text", "text": json.dumps(input_payload, ensure_ascii=False)}]},
            ],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "cun_document_validation",
                    "schema": self.SCHEMA,
                    "strict": True,
                }
            },
        }
        try:
            response = requests.post(
                "%s/responses" % base_url,
                headers={"Authorization": "Bearer %s" % api_key, "Content-Type": "application/json"},
                json=body,
                timeout=timeout,
            )
        except requests.RequestException as error:
            raise CunDocumentAIAgentError("No fue posible conectar con OpenAI.") from error
        if response.status_code >= 400:
            detail = self._error_detail(response)
            raise CunDocumentAIAgentError(
                "OpenAI rechazó la solicitud%s" % ((": %s" % detail) if detail else " (HTTP %s)." % response.status_code)
            )
        try:
            payload = response.json()
            result = self._json_from_text(self._extract_openai_output_text(payload))
        except CunDocumentAIAgentError:
            raise
        except Exception as error:
            raise CunDocumentAIAgentError("OpenAI no devolvió una respuesta estructurada válida.") from error
        return self._validate_result(result), payload.get("id") or ""

    def _request_gemini(self, input_payload, api_key, base_url, model, timeout):
        safe_model = requests.utils.quote(model, safe="-._")
        url = "%s/models/%s:generateContent" % (base_url, safe_model)
        body = {
            "contents": [{
                "role": "user",
                "parts": [{"text": json.dumps(input_payload, ensure_ascii=False)}],
            }],
            "systemInstruction": {"parts": [{"text": self.SYSTEM_PROMPT}]},
            "generationConfig": {
                "temperature": 0.0,
                "maxOutputTokens": 1800,
                "responseMimeType": "application/json",
            },
        }
        try:
            response = requests.post(
                url,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=body,
                timeout=timeout,
            )
        except requests.RequestException as error:
            raise CunDocumentAIAgentError("No fue posible conectar con Google Gemini.") from error
        if response.status_code >= 400:
            detail = self._error_detail(response)
            raise CunDocumentAIAgentError(
                "Google Gemini rechazó la solicitud%s"
                % ((": %s" % detail) if detail else " (HTTP %s)." % response.status_code)
            )
        try:
            payload = response.json()
            output_text = self._extract_gemini_output_text(payload)
            if not output_text:
                feedback = payload.get("promptFeedback") or {}
                raise CunDocumentAIAgentError(
                    "Google Gemini respondió sin contenido utilizable. Detalle: %s"
                    % json.dumps(feedback, ensure_ascii=False)[:800]
                )
            result = self._json_from_text(output_text)
        except CunDocumentAIAgentError:
            raise
        except Exception as error:
            raise CunDocumentAIAgentError("Google Gemini no devolvió una respuesta estructurada válida.") from error
        return self._validate_result(result), payload.get("responseId") or payload.get("id") or ""

    def _request(self, input_payload):
        config = self.configuration
        provider = self._provider()
        defaults = self.PROVIDER_DEFAULTS[provider]
        api_key = self._credentials()
        base_url = (config.base_url or defaults["base_url"]).rstrip("/")
        model = (config.model_name or defaults["model"]).strip()
        timeout = max(10, int(config.timeout_seconds or 45))

        if provider == "gemini":
            result, response_id = self._request_gemini(input_payload, api_key, base_url, model, timeout)
        else:
            result, response_id = self._request_openai(input_payload, api_key, base_url, model, timeout)
        return result, response_id, model, provider

    def analyze(self, document_type, extracted_text, context, local_result=None):
        text = str(extracted_text or "")
        max_chars = max(4000, int(self.configuration.max_input_chars or 24000))
        expected = {
            "document_type": document_type,
            "vat": str(context.get("vat") or ""),
            "provider_name": str(context.get("provider_name") or ""),
            "person_type": str(context.get("person_type") or ""),
            "country_code": str(context.get("country_code") or ""),
            "bank_name": str(context.get("bank_name") or ""),
            "bank_account_last4": str(context.get("bank_account_number") or "")[-4:],
            "bank_account_type": str(context.get("bank_account_type") or ""),
            "bank_account_name": str(context.get("bank_account_name") or ""),
            "expedition_date": str(context.get("expedition_date") or ""),
        }
        input_payload = {
            "task": "validate_provider_document",
            "output_contract": self.SCHEMA,
            "expected": expected,
            "deterministic_rule_result": {
                "decision": (local_result or {}).get("validation_state") or "",
                "document_class": (local_result or {}).get("document_class") or "",
                "summary": (local_result or {}).get("validation_summary") or "",
            },
            "document_text": text[:max_chars],
        }
        result, response_id, model, provider = self._request(input_payload)
        return {
            **result,
            "response_id": response_id,
            "model": model,
            "provider": provider,
        }

    def test_connection(self):
        result, response_id, model, provider = self._request({
            "task": "validate_provider_document",
            "output_contract": self.SCHEMA,
            "expected": {
                "document_type": "rut",
                "vat": "9000000000",
                "provider_name": "PRUEBA CUN",
                "person_type": "legal",
                "country_code": "CO",
                "bank_name": "",
                "bank_account_last4": "",
                "bank_account_type": "",
                "bank_account_name": "",
                "expedition_date": "",
            },
            "deterministic_rule_result": {
                "decision": "observed",
                "document_class": "test",
                "summary": "Prueba técnica de conectividad.",
            },
            "document_text": "DOCUMENTO DE PRUEBA TECNICA CUN. No corresponde a un RUT real.",
        })
        return {
            "response_id": response_id,
            "model": model,
            "provider": provider,
            "provider_label": self.PROVIDER_DEFAULTS[provider]["label"],
            "decision": result.get("decision"),
        }
