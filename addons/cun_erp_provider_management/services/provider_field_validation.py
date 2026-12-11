"""Validaciones del formulario público CUN, independientes de la interfaz web.
No se impone un patrón de sólo letras a razones sociales: existen nombres
comerciales legítimos con números, puntos, & y guiones.
"""
import re
import unicodedata

LIMITS = {"provider_name": 160, "email": 254, "phone": 20, "street": 160,
          "street2": 100, "zip": 10, "bank_account_name": 160,
          "bank_account_number": 30}


def validate_field(name, raw_value):
    value = unicodedata.normalize("NFC", str(raw_value or "")).strip()
    if len(value) > LIMITS.get(name, 500):
        return "Has escrito %s caracteres. El máximo permitido es %s; elimina %s." % (len(value), LIMITS[name], len(value) - LIMITS[name])
    if name in ("provider_name", "bank_account_name"):
        if name == "provider_name" and len(value) < 2:
            return "Nombre / razón social demasiado corto: mínimo 2 caracteres."
        if not value or not re.fullmatch(r"[\wÀ-ÿ .,&'()/#°+\-]+", value, re.UNICODE) or "_" in value:
            return "Usa un nombre válido (letras, tildes, números comerciales y puntuación habitual)."
        if name == "provider_name":
            if not any(character.isalpha() for character in value):
                return "Nombre / razón social: incluye al menos una letra."
            if re.search(r"(.)\1{5,}", value, re.IGNORECASE) or re.search(
                r"([.,&'()/#°+\-])\1{2,}", value
            ):
                return "Nombre / razón social: contiene caracteres repetidos de forma inusual."
    elif name == "email":
        # Estructura de correo y plausibilidad de dominio, no verificación DNS.
        # Un correo como usuario@gmail.comaaaaaaa supera un regex simple, pero
        # contiene una repetición de caracteres sospechosa en el dominio.
        if value.count("@") != 1:
            return "Correo no válido. Usa el formato usuario@empresa.com."
        local_part, domain = value.rsplit("@", 1)
        if (not 1 <= len(local_part) <= 64
                or not re.fullmatch(r"[A-Za-z0-9._%+\-]+", local_part)
                or local_part.startswith(".") or local_part.endswith(".")
                or ".." in local_part):
            return "Correo no válido. Revisa el usuario antes de @ (máximo 64 caracteres)."
        if (not 4 <= len(domain) <= 253 or domain.startswith(".")
                or domain.endswith(".") or ".." in domain):
            return "Correo no válido. Revisa el dominio después de @."
        labels = domain.split(".")
        if (len(labels) < 2 or any(
            not 1 <= len(label) <= 63
            or not re.fullmatch(r"[A-Za-z0-9-]+", label)
            or label.startswith("-") or label.endswith("-")
            for label in labels
        )):
            return "Correo no válido. Revisa el dominio (ej.: empresa.com)."
        tld = labels[-1]
        if not (re.fullmatch(r"[A-Za-z]{2,24}", tld)
                or re.fullmatch(r"xn--[a-zA-Z0-9-]{2,59}", tld)):
            return "Correo no válido. Revisa la terminación del dominio (.com, .co, .edu.co)."
        if re.search(r"([A-Za-z])\1{4,}", domain, re.IGNORECASE):
            return "El dominio del correo contiene letras repetidas de forma inusual. Revísalo."
    elif name == "phone":
        digits = re.sub(r"\D", "", value)
        if not re.fullmatch(r"\+?[0-9 ()\-]+", value) or not 7 <= len(digits) <= 15:
            return "Teléfono: entre 7 y 15 dígitos (se permiten +, espacios y guiones)."
    elif name in ("street", "street2"):
        # Validación estructural, no geocodificación. Acepta nomenclatura urbana
        # colombiana y direcciones rurales (veredas, fincas, kilómetros, lotes).
        # No impone prefijos tipo "Calle" ni exige un número de puerta.
        if not value:
            return "La dirección es obligatoria." if name == "street" else ""
        if name == "street" and len(value) < 8:
            return "Dirección demasiado corta: mínimo 8 caracteres."
        if name == "street2" and len(value) < 3:
            return "Complemento demasiado corto: mínimo 3 caracteres, o déjalo vacío."
        # No se permiten HTML, emojis, símbolos aleatorios, controles o guiones bajos.
        allowed_punctuation = " .,#/-º°ª'’()–"
        if any(not (char.isalnum() or char in allowed_punctuation) for char in value):
            return "Usa letras, números y signos habituales de dirección (#, -, /, coma o punto)."
        if re.search(r"(.)\1{5,}", value, re.IGNORECASE) or re.search(
            r"([#.,/\-º°ª'’()–])\1{2,}", value
        ):
            return "La dirección contiene caracteres repetidos de forma inusual."
        if name == "street" and (
            sum(char.isalpha() for char in value) < 2
            or len(re.findall(r"[^\W_]+", value, re.UNICODE)) < 2
        ):
            return "Incluye una referencia de vía, barrio, vereda, finca o ubicación y su detalle."
        if name == "street2" and sum(char.isalnum() for char in value) < 2:
            return "Indica un complemento reconocible (apto, interior, torre o local)."
    elif name == "zip":
        if value and (not value.isascii() or not value.isdigit() or not 3 <= len(value) <= 10):
            return "Código postal: solo números (3 a 10 dígitos); en Colombia normalmente 6."
    elif name == "bank_account_number":
        if not re.fullmatch(r"[0-9]{4,30}", value):
            return "Número de cuenta: únicamente dígitos (4 a 30). Conserva los ceros iniciales."
    return ""


def validate_fields(values, field_names):
    return {name: msg for name in field_names
            if (msg := validate_field(name, values.get(name))) }
