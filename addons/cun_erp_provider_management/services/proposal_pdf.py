import base64
import io
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _money(value, symbol):
    numeric = float(value or 0.0)
    rendered = f"{numeric:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{symbol} {rendered}".strip()


def _text(value):
    return xml_escape(str(value or ""))


def build_structured_proposal_pdf(payload):
    """Build the official immutable PDF evidence for a structured CUN proposal."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=14 * mm,
        leftMargin=14 * mm,
        topMargin=13 * mm,
        bottomMargin=13 * mm,
        title=f"Propuesta {payload.get('requisition', '')}",
        author=payload.get("provider_name", "Proveedor"),
    )
    styles = getSampleStyleSheet()
    small = ParagraphStyle("cun_small", parent=styles["Normal"], fontSize=8.5, leading=11)
    right = ParagraphStyle("cun_right", parent=small, alignment=TA_RIGHT)
    title = ParagraphStyle("cun_title", parent=styles["Title"], fontSize=17, leading=21)
    story = []

    logo = None
    logo_value = payload.get("company_logo")
    if logo_value:
        try:
            raw = base64.b64decode(logo_value)
            logo = Image(io.BytesIO(raw), width=42 * mm, height=18 * mm, kind="proportional")
        except Exception:
            logo = None

    header_left = logo or Paragraph(f"<b>{_text(payload.get('company_name') or 'CUN')}</b>", title)
    header = Table(
        [
            [header_left, Paragraph("<b>PROPUESTA COMERCIAL</b>", title)],
            [
                Paragraph(
                    f"<b>{_text(payload.get('company_name') or 'CUN')}</b><br/>"
                    f"NIT {_text(payload.get('company_vat') or '')}",
                    small,
                ),
                Paragraph(
                    f"<b>Requisición:</b> {_text(payload.get('requisition') or '')}<br/>"
                    f"<b>Presentada:</b> {_text(payload.get('submitted_at') or '')}<br/>"
                    f"<b>Fecha límite:</b> {_text(payload.get('deadline') or '')}",
                    right,
                ),
            ],
        ],
        colWidths=[90 * mm, 90 * mm],
    )
    header.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, 0), 1.2, colors.HexColor("#17659b")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.extend([header, Spacer(1, 7 * mm)])

    provider_table = Table(
        [
            [Paragraph("<b>Proveedor / candidato</b>", small), Paragraph(_text(payload.get("provider_name") or ""), small)],
            [Paragraph("<b>NIT / documento</b>", small), Paragraph(_text(payload.get("provider_vat") or ""), small)],
            [Paragraph("<b>Correo</b>", small), Paragraph(_text(payload.get("provider_email") or ""), small)],
            [Paragraph("<b>Teléfono</b>", small), Paragraph(_text(payload.get("provider_phone") or ""), small)],
            [Paragraph("<b>Moneda</b>", small), Paragraph(_text(payload.get("currency_name") or "COP"), small)],
        ],
        colWidths=[48 * mm, 132 * mm],
    )
    provider_table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#cbd5e1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#e2e8f0")),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f8fafc")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.extend([provider_table, Spacer(1, 7 * mm)])

    symbol = payload.get("currency_symbol") or "$"
    rows = [["Descripción", "Unidad", "Cantidad", "Precio unitario", "IVA", "Total"]]
    subtotal = tax_total = grand_total = 0.0
    for line in payload.get("lines") or []:
        qty = float(line.get("quantity") or 0.0)
        price = float(line.get("price_unit") or 0.0)
        tax_percent = float(line.get("tax_percent") or 0.0)
        base = qty * price
        tax = base * tax_percent / 100.0
        total = base + tax
        subtotal += base
        tax_total += tax
        grand_total += total
        rows.append(
            [
                Paragraph(_text(line.get("description") or ""), small),
                Paragraph(_text(line.get("uom") or ""), small),
                f"{qty:g}",
                _money(price, symbol),
                f"{tax_percent:g}%",
                _money(total, symbol),
            ]
        )

    detail = Table(rows, colWidths=[64 * mm, 22 * mm, 18 * mm, 31 * mm, 14 * mm, 31 * mm], repeatRows=1)
    detail.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9f2f7")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#94a3b8")),
                ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.extend([detail, Spacer(1, 6 * mm)])

    totals = Table(
        [
            ["Subtotal", _money(subtotal, symbol)],
            ["Impuestos", _money(tax_total, symbol)],
            [Paragraph("<b>TOTAL PROPUESTA</b>", small), Paragraph(f"<b>{_money(grand_total, symbol)}</b>", right)],
        ],
        colWidths=[110 * mm, 70 * mm],
        splitByRow=0,
    )
    totals.setStyle(
        TableStyle(
            [
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("LINEABOVE", (0, 2), (-1, 2), 1.1, colors.HexColor("#17659b")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.extend([totals, Spacer(1, 5 * mm)])

    try:
        total_in_words = payload.get("total_in_words") or ""
    except Exception:
        total_in_words = ""

    min_validity = payload.get("min_validity_days") or 0
    validity = payload.get("validity_days") or 0
    delivery = payload.get("delivery_days") or 0
    min_warranty = payload.get("min_warranty_months") or 0
    warranty = payload.get("warranty_months") or 0

    commercial_rows = [
        ["Lugar de entrega CUN", payload.get("delivery_location") or "Por definir"],
        ["Validez de referencia CUN", f"{min_validity} días calendario" if min_validity else "Sin referencia definida"],
        ["Validez ofrecida", f"{validity} días calendario" if validity else "No informada"],
        ["Forma de pago ofrecida", payload.get("payment_term") or "No informada"],
        ["Plazo de entrega", f"{delivery} días calendario desde la OC" if delivery else "No informado"],
        ["Transporte, cargue y descargue", payload.get("transport_included") or "No informado"],
        ["Garantía de referencia CUN", f"{min_warranty} meses" if min_warranty else "Sin referencia definida"],
        ["Garantía ofrecida", f"{warranty} meses" if warranty else "No informada"],
        ["Tipo de garantía", (payload.get("warranty_type_other") if payload.get("warranty_type_code") == "other" else payload.get("warranty_type")) or "No informada"],
        ["Cobertura de la garantía", payload.get("warranty_coverage") or "No informada"],
        ["Centro de servicio técnico", " · ".join(filter(None, [payload.get("service_center_city"), payload.get("service_center_address")])) or "No informado"],
        ["Mantenimiento preventivo durante garantía", payload.get("preventive_maintenance") or "No informado"],
        ["Distribuidor autorizado", payload.get("authorized_distributor") or "No informado"],
        ["Valor total en letras", total_in_words or "Se determina con el total económico registrado"],
    ]
    commercial = Table(
        [[Paragraph("<b>Condiciones comerciales</b>", small), ""]]
        + [[Paragraph(f"<b>{_text(label)}</b>", small), Paragraph(_text(value), small)] for label, value in commercial_rows],
        colWidths=[66 * mm, 114 * mm],
    )
    commercial.setStyle(
        TableStyle(
            [
                ("SPAN", (0, 0), (1, 0)),
                ("BACKGROUND", (0, 0), (1, 0), colors.HexColor("#e9f2f7")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("INNERGRID", (0, 1), (-1, -1), 0.25, colors.HexColor("#e2e8f0")),
                ("BACKGROUND", (0, 1), (0, -1), colors.HexColor("#f8fafc")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.extend([commercial, Spacer(1, 7 * mm)])

    notes = payload.get("notes") or ""
    story.append(Paragraph("<b>Observaciones del proveedor</b>", small))
    story.append(Paragraph(_text(notes).replace("\n", "<br/>") if notes else "Sin observaciones.", small))
    story.extend([Spacer(1, 8 * mm)])
    story.append(
        Paragraph(
            "Documento generado automáticamente por el Portal de Cotizaciones CUN a partir de la información "
            "diligenciada por el proveedor/candidato. Los valores registrados en el portal constituyen la propuesta "
            "presentada para esta versión.",
            small,
        )
    )

    doc.build(story)
    return buffer.getvalue()
