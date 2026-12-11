#!/usr/bin/env python3
from pathlib import Path
from lxml import etree
import ast
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
manifest = ast.literal_eval((ROOT / "__manifest__.py").read_text(encoding="utf-8"))
errors = []

for rel in manifest.get("data", []):
    if not (ROOT / rel).exists():
        errors.append(f"Manifest data missing: {rel}")

for bundle, paths in manifest.get("assets", {}).items():
    for asset in paths:
        prefix = ROOT.name + "/"
        rel = asset[len(prefix):] if asset.startswith(prefix) else asset
        if not (ROOT / rel).exists():
            errors.append(f"Asset missing ({bundle}): {asset}")

for xml_path in ROOT.rglob("*.xml"):
    try:
        etree.parse(str(xml_path))
    except Exception as exc:
        errors.append(f"Invalid XML {xml_path.relative_to(ROOT)}: {exc}")

for rel in manifest.get("data", []):
    if not rel.endswith(".xml"):
        continue
    tree = etree.parse(str(ROOT / rel))
    for record in tree.xpath("//record[@model='ir.ui.menu']"):
        fields = {field.get("name") for field in record.xpath("./field")}
        if "name" not in fields:
            errors.append(
                f"Unsafe partial ir.ui.menu record: {rel}::{record.get('id')}"
            )

for package in ("models", "wizard", "controllers"):
    package_dir = ROOT / package
    init_text = (package_dir / "__init__.py").read_text(encoding="utf-8")
    imported = set(re.findall(r"from \. import ([A-Za-z0-9_]+)", init_text))
    files = {
        path.stem
        for path in package_dir.glob("*.py")
        if path.name != "__init__.py"
    }
    for missing in sorted(files - imported):
        errors.append(f"Python file not imported: {package}/{missing}.py")
    for missing_file in sorted(imported - files):
        errors.append(f"Imported Python file missing: {package}/{missing_file}.py")

for old_view in (
    "views/provider_portal_profile_v154_templates.xml",
    "views/provider_portal_profile_v156_templates.xml",
    "views/provider_portal_profile_v157_templates.xml",
):
    if old_view in manifest.get("data", []):
        errors.append(f"Historical view still loaded: {old_view}")

if "website" not in manifest.get("depends", []):
    errors.append("Missing explicit dependency: website")

if "account_payment" in manifest.get("depends", []):
    errors.append("account_payment should be optional, not mandatory")


# v177: el catálogo presupuestal eliminado no puede reaparecer en clean install.
for forbidden in (
    "models/cun_budget_catalog.py",
    "views/cun_budget_catalog_views.xml",
    "data/cun_budget_sequence_data.xml",
):
    if (ROOT / forbidden).exists():
        errors.append(f"Obsolete budget artifact still present: {forbidden}")

loaded_text = "\n".join(
    (ROOT / rel).read_text(encoding="utf-8", errors="ignore")
    for rel in manifest.get("data", [])
    if (ROOT / rel).is_file()
)
for forbidden_token in (
    'name="cun_fund"',
    'name="cun_function"',
    'name="cun_budget_item"',
    'name="cun_budget_sequence"',
    'name="cun_budget_code_id"',
):
    if forbidden_token in loaded_text:
        errors.append(f"Removed budget field still loaded in XML: {forbidden_token}")

access_text = (ROOT / "security/ir.model.access.csv").read_text(encoding="utf-8")
if "access_cun_budget_" in access_text:
    errors.append("Obsolete budget ACLs still present")

if "purchase_requisition_form_cun_contract" not in loaded_text:
    errors.append("CUN controlled contract view is missing")


# v178: quotation existing providers come from native Odoo vendor master.
quotation_text = (ROOT / "models/cun_requisition_quotation.py").read_text(
    encoding="utf-8"
)
quotation_view_text = (ROOT / "views/approval_cpefo02_views.xml").read_text(
    encoding="utf-8"
)
if "cun_eligible_provider_ids" in quotation_text or "cun_eligible_provider_ids" in quotation_view_text:
    errors.append("Legacy CUN-only provider eligibility is still loaded")
if "partner_id.cun_is_approved_provider" in quotation_text:
    errors.append("Existing quotation vendors are still restricted by cun_is_approved_provider")
if "('supplier_rank', '>', 0)" not in quotation_view_text:
    errors.append("Native Odoo vendor domain is missing from quotation selector")


# v179: native supplier status, not CUN onboarding, controls operations/Portal.
partner_text = (ROOT / "models/res_partner.py").read_text(encoding="utf-8")
portal_controller_text = (ROOT / "controllers/provider_portal.py").read_text(encoding="utf-8")
quotation_controller_text = (ROOT / "controllers/requisition_quotation.py").read_text(encoding="utf-8")
purchase_text = (ROOT / "models/cun_purchase_order.py").read_text(encoding="utf-8")
portal_templates_text = "\n".join(
    (ROOT / rel).read_text(encoding="utf-8")
    for rel in (
        "views/provider_portal_dashboard_templates.xml",
        "views/provider_portal_v168_templates.xml",
        "views/requisition_quotation_templates.xml",
    )
)

if "cun_is_operational_supplier" not in partner_text:
    errors.append("Operational native supplier flag missing")
if "partner_sudo.cun_is_approved_provider" in portal_controller_text:
    errors.append("Provider Portal still gated by CUN onboarding")
if "partner.cun_is_approved_provider" in quotation_controller_text:
    errors.append("Quotation Portal still gated by CUN onboarding")
if "not partner.cun_is_approved_provider" in purchase_text:
    errors.append("RFQ preparation still gated by CUN onboarding")
if ".cun_is_approved_provider" in portal_templates_text:
    errors.append("Portal templates still gated by CUN onboarding")


# v180: supplier support PDF must stay isolated from official proposal PDF.
quotation_text = (ROOT / "models/cun_requisition_quotation.py").read_text(encoding="utf-8")
controller_text = (ROOT / "controllers/requisition_quotation.py").read_text(encoding="utf-8")
quotation_tpl = (ROOT / "views/requisition_quotation_templates.xml").read_text(encoding="utf-8")

for required in (
    "proposal_source_pdf_storage_key",
    "_cun_prefill_draft_from_source_pdf",
    "_cun_get_source_pdf_content",
):
    if required not in quotation_text:
        errors.append(f"Missing supplier source PDF feature: {required}")

if 'name="proposal_source_pdf"' not in quotation_tpl:
    errors.append("Supplier source PDF upload input missing")

if 'enctype="multipart/form-data"' not in quotation_tpl:
    errors.append("Quotation form is not multipart")

if "pdf-proveedor" not in controller_text:
    errors.append("Supplier source PDF download routes missing")

# Source PDF must not replace official proposal fields.
source_method_start = quotation_text.find("def _cun_prefill_draft_from_source_pdf")
source_method_end = quotation_text.find("def action_view_source_pdf", source_method_start)
source_method = quotation_text[source_method_start:source_method_end]
for forbidden in (
    '"proposal_storage_key":',
    '"proposal_source":',
    '"provider_price_unit":',
    '"price_unit":',
):
    if forbidden in source_method:
        errors.append(
            f"Supplier PDF prefill writes an official/comparator field: {forbidden}"
        )


# v182: all commercial fields are optional; only "Other" warranty is contextual.
controller_text = (ROOT / "controllers/requisition_quotation.py").read_text(encoding="utf-8")
quotation_text = (ROOT / "models/cun_requisition_quotation.py").read_text(encoding="utf-8")
quotation_tpl = (ROOT / "views/requisition_quotation_templates.xml").read_text(encoding="utf-8")
quotation_js = (ROOT / "static/src/js/cun_quotation_structured.js").read_text(encoding="utf-8")

if "Complete las condiciones comerciales obligatorias" in controller_text:
    errors.append("Global mandatory commercial conditions validation still exists")
if "min_validity > 0 and validity_days < min_validity" in controller_text:
    errors.append("Validity reference still blocks submit")
if "min_warranty > 0 and warranty_months < min_warranty" in controller_text:
    errors.append("Warranty reference still blocks submit")
if 'warranty_type == "other" and not warranty_type_other' not in controller_text:
    errors.append("Contextual Other warranty validation missing")
if "No reemplaza el formulario" in quotation_tpl:
    errors.append("Technical PDF explanation is still visible to provider")
if "o_cun_warranty_other_dialog" not in quotation_tpl:
    errors.append("Other warranty dialog missing")
if "o_cun_warranty_other_input" not in quotation_tpl:
    errors.append("Other warranty dialog input missing")
if "initCollapsibleSections" not in quotation_js:
    errors.append("Collapsible quote sections missing")
if "Referencia CUN:" not in quotation_text:
    errors.append("Comparator reference note missing")


# v183: PDF modal, invoice clarity and comparator enrichment.
viewer_text = (ROOT / "wizard/cun_requisition_pdf_viewer_wizard.py").read_text(encoding="utf-8")
comparison_text = (ROOT / "wizard/cun_requisition_price_comparison_wizard.py").read_text(encoding="utf-8")
comparison_view_text = (ROOT / "wizard/cun_requisition_price_comparison_wizard_views.xml").read_text(encoding="utf-8")
invoice_tpl_text = (ROOT / "views/provider_portal_invoice_v172_templates.xml").read_text(encoding="utf-8")
portal_js_text = (ROOT / "static/src/js/provider_registration.js").read_text(encoding="utf-8")
quote_tpl_text = (ROOT / "views/requisition_quotation_templates.xml").read_text(encoding="utf-8")
quote_js_text = (ROOT / "static/src/js/cun_quotation_structured.js").read_text(encoding="utf-8")

if "invitation_pdf_kind" not in viewer_text:
    errors.append("Internal PDF viewer does not support source/official proposal PDFs")
# v184: provider summary is rendered directly in comparison_html.
# Do not require an auxiliary TransientModel/One2many.
if "Contexto nativo de Odoo" not in comparison_text:
    errors.append("Comparator native Odoo context missing from HTML")
if "Órdenes de compra previas" not in comparison_text:
    errors.append("Comparator native purchase-order history missing")
if "invoice.payment_state == 'partial'" not in invoice_tpl_text:
    errors.append("Invoice partial-payment state is not rendered in QWeb")
if "Pago parcial" not in invoice_tpl_text or "Próxima cuota" not in invoice_tpl_text:
    errors.append("Portal invoice state/installment labels missing")
if "o_cun_quote_pdf_dialog" not in quote_tpl_text or "initPdfDialog" not in quote_js_text:
    errors.append("Portal/public PDF modal viewer missing")


# v184: the removed temporary provider-summary model must not appear in ACL/view/code.
access_text = (ROOT / "security/ir.model.access.csv").read_text(encoding="utf-8")
comparison_py = (
    ROOT / "wizard/cun_requisition_price_comparison_wizard.py"
).read_text(encoding="utf-8")
comparison_xml = (
    ROOT / "wizard/cun_requisition_price_comparison_wizard_views.xml"
).read_text(encoding="utf-8")

obsolete_provider_model = "cun.requisition.price.comparison.provider.line"
obsolete_provider_model_xmlid = "model_cun_requisition_price_comparison_provider_line"

if obsolete_provider_model_xmlid in access_text:
    errors.append("Obsolete price comparison provider-line ACL still exists")
if obsolete_provider_model in comparison_py:
    errors.append("Obsolete price comparison provider-line model still exists")
if "provider_summary_line_ids" in comparison_py or "provider_summary_line_ids" in comparison_xml:
    errors.append("Obsolete provider summary One2many still exists")


# v185: invoice columns, comparator HTML and requisition palette.
invoice_js = (ROOT / "static/src/js/provider_registration.js").read_text(encoding="utf-8")
comparison_py = (
    ROOT / "wizard/cun_requisition_price_comparison_wizard.py"
).read_text(encoding="utf-8")
requisition_xml = (ROOT / "views/purchase_requisition_views.xml").read_text(encoding="utf-8")

if 'document.createElement("th")' in invoice_js:
    errors.append("Invoice JS must not create table headers in v186")
if "cun-v186-invoice-head" not in invoice_tpl_text:
    errors.append("Stable QWeb invoice header missing")
if "cun-v185-comparison-table" not in comparison_py:
    errors.append("Readable comparison table class missing")
if (
    '"+ escape(_("Contexto nativo de Odoo"))' in comparison_py
    or "+ escape(_('Contexto nativo de Odoo'))" in comparison_py
):
    errors.append("Unsafe Markup concatenation remains in comparator")
if 'decoration-danger="cun_my_action_state == \'required\'"' in requisition_xml.split("<list", 1)[1].split(">", 1)[0]:
    errors.append("Requisition row-level danger decoration still exists")


# v186: QWeb owns invoice column order.
if 'priority="999"' not in invoice_tpl_text:
    errors.append("Invoice QWeb final priority missing")
for required in (
    "cun-v186-status",
    "cun-v186-installment",
    "invoice_data.get('next_amount_to_pay'",
):
    if required not in invoice_tpl_text:
        errors.append(f"Stable invoice QWeb missing: {required}")

for forbidden in (
    'insertAdjacentElement("afterend"',
    "statusIndex + 1",
    "statusIndex + 2",
):
    if forbidden in invoice_js:
        errors.append(f"Invoice JS still guesses column positions: {forbidden}")


# v187: native supplier management baseline, Actas empty state, modal guard,
# and selective quotation reopening.
partner_py = (ROOT / "models/res_partner.py").read_text(encoding="utf-8")
partner_xml = (ROOT / "views/res_partner_views.xml").read_text(encoding="utf-8")
portal_py = (ROOT / "controllers/provider_portal.py").read_text(encoding="utf-8")
reopen_py = (ROOT / "wizard/cun_requisition_quotation_reopen_wizard.py").read_text(encoding="utf-8")
reopen_xml = (ROOT / "wizard/cun_requisition_quotation_reopen_wizard_views.xml").read_text(encoding="utf-8")
quotation_py = (ROOT / "models/cun_requisition_quotation.py").read_text(encoding="utf-8")
modal_guard = (ROOT / "static/src/js/cun_backend_pdf_modal_guard.js").read_text(encoding="utf-8")

for required in (
    "cun_financial_portal_source_data_pretty",
    "_cun_create_management_application",
    "cun_provider_application_id",
):
    if required not in partner_py:
        errors.append(f"Native provider management feature missing: {required}")

if "cun_financial_portal_source_data_pretty" not in partner_xml:
    errors.append("Pretty JSON field is not used in Contact view")
if "_cun_portal_act_domain" not in portal_py:
    errors.append("Robust Portal Acts domain missing")
if "selected_invitation_ids" not in reopen_py or "selected_invitation_ids" not in reopen_xml:
    errors.append("Selective reopen supplier selector missing")
if '("closed", "Recepción cerrada")' not in quotation_py:
    errors.append("Closed invitation state missing")
if "o_cun_modal_suspended_by_pdf" not in modal_guard:
    errors.append("PDF modal stack guard missing")

if errors:
    print("CLEAN INSTALL AUDIT: FAILED")
    for error in errors:
        print(f" - {error}")
    sys.exit(1)

print("CLEAN INSTALL AUDIT: OK")
print(f"Version: {manifest.get('version')}")
print("Manifest files/assets: OK")
print("XML syntax: OK")
print("ir.ui.menu partial records: OK")
print("Python package imports: OK")
print("Historical profile snapshots excluded: OK")
print("website dependency: OK")
print("account_payment optional: OK")
