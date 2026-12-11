"""Exportación Excel de resultados de simulación CUN (sin escrituras en Odoo).

El XLSX se construye únicamente con las líneas ya validadas del lote, no
revalida el archivo ni consulta/expone contraseñas, tokens o metadatos S3.
"""

from io import BytesIO


COLUMNS = [
    ("ID externo", "external_id", 18),
    ("Proveedor", "provider_name", 42),
    ("NIT / Identificación", "vat", 24),
    ("Correo", "email", 38),
    ("Estado en origen", "source_status", 20),
    ("País (Excel)", "country_code", 16),
    ("Departamento/estado (Excel)", "state_code", 24),
    ("Situación de ubicación", "location_issue", 27),
    ("Acción de ubicación", "location_note", 62),
    ("Acción simulada", "action_hint", 22),
    ("Resultado", "result_state", 19),
    ("Errores o advertencias", "message", 90),
    ("ID contacto Odoo", "partner_id", 18),
    ("ID solicitud CUN", "application_id", 18),
]

LOCATION_LABELS = {
    "ok": "Ubicación identificada",
    "missing_country": "Falta país",
    "invalid_country": "País no reconocido",
    "missing_state": "Falta departamento/estado",
    "invalid_state": "Departamento/estado no reconocido",
}

STATE_LABELS = {
    "valid": "Válido",
    "warning": "Advertencia",
    "error": "Error",
    "skipped": "Omitido",
    "imported": "Importado",
    "updated": "Actualizado",
}


def _safe(value):
    """Forzar texto literal: evita inyección de fórmulas desde datos de origen."""
    if value is None or value is False:
        return ""
    return str(value)[:32760]


def build_migration_xlsx(batch_name, group, lines):
    """Devuelve bytes XLSX; lines son diccionarios, sin requerir ORM."""
    import xlsxwriter

    titles = {
        "importables": "Aptos para importar",
        "errores": "Bloqueados por errores",
        "ubicaciones": "Ubicaciones pendientes (incluye aptos y errores)",
        "todos": "Diagnóstico completo del lote",
    }
    if group not in titles:
        raise ValueError("Grupo inválido")
    title = titles[group]
    buffer = BytesIO()
    workbook = xlsxwriter.Workbook(buffer, {
        "in_memory": True,
        "strings_to_formulas": False,
        "strings_to_urls": False,
    })
    sheet = workbook.add_worksheet({
        "importables": "Aptos", "errores": "Errores",
        "ubicaciones": "Ubicaciones", "todos": "Todos",
    }[group])
    navy = "#283246"
    teal = "#126A69"
    danger = "#B91C1C"
    title_fmt = workbook.add_format({"bold": True, "font_size": 16, "font_color": "#FFFFFF", "bg_color": navy, "valign": "vcenter"})
    subtitle_fmt = workbook.add_format({"font_color": "#64748B", "font_size": 10})
    head_fmt = workbook.add_format({"bold": True, "bg_color": danger if group == "errores" else teal,
                                    "font_color": "#FFFFFF", "text_wrap": True, "valign": "vcenter"})
    txt_fmt = workbook.add_format({"valign": "top", "text_wrap": False})
    msg_fmt = workbook.add_format({"valign": "top", "text_wrap": True})
    warning_fmt = workbook.add_format({"font_color": "#A16207", "valign": "top"})
    error_fmt = workbook.add_format({"font_color": danger, "valign": "top"})
    good_fmt = workbook.add_format({"font_color": teal, "valign": "top"})
    last_col = len(COLUMNS) - 1
    sheet.merge_range(0, 0, 0, last_col, f"Migración CUN · {title}", title_fmt)
    sheet.set_row(0, 32)
    sheet.merge_range(1, 0, 1, last_col,
                      f"Lote: {_safe(batch_name)} · {len(lines)} registros · Exportación de los resultados de validación",
                      subtitle_fmt)
    descriptions = {
        "importables": "Incluye válidos y advertencias. Los históricos incompletos deben completar su expediente en el portal.",
        "errores": "No se importan hasta corregir los errores y volver a validar.",
        "ubicaciones": "Falta país = bloquea. Falta estado con país válido = advertencia; puede coexistir con otros errores.",
        "todos": "Decisión efectiva del validador Odoo: Válido/Advertencia = apto; Error = bloqueado; Omitido = excluido.",
    }
    sheet.merge_range(2, 0, 2, last_col, descriptions[group], subtitle_fmt)
    for col, (header, _, width) in enumerate(COLUMNS):
        sheet.write_string(4, col, header, head_fmt)
        sheet.set_column(col, col, width)
    sheet.set_row(4, 30)
    for idx, record in enumerate(lines):
        row = idx + 5
        for col, (_, key, _) in enumerate(COLUMNS):
            value = record.get(key)
            if key == "result_state":
                state = _safe(value)
                fmt = error_fmt if state == "error" else warning_fmt if state == "warning" else good_fmt
                sheet.write_string(row, col, STATE_LABELS.get(state, state), fmt)
            elif key == "location_issue":
                sheet.write_string(row, col, LOCATION_LABELS.get(value, _safe(value)),
                                   error_fmt if value in ("missing_country", "invalid_country", "invalid_state")
                                   else warning_fmt if value == "missing_state" else good_fmt)
            elif key in ("message", "location_note"):
                sheet.write_string(row, col, _safe(value), msg_fmt)
            else:
                sheet.write_string(row, col, _safe(value), txt_fmt)
        sheet.set_row(row, 32 if record.get("message") else 20)
    sheet.freeze_panes(5, 3)
    if lines:
        sheet.autofilter(4, 0, 4 + len(lines), last_col)
    workbook.close()
    return buffer.getvalue()
