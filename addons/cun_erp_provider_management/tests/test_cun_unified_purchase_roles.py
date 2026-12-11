"""Static safeguards for v137 unified CUN purchasing roles.

Functional security still needs execution in Odoo 19 on the local database.
"""
from pathlib import Path
from xml.etree import ElementTree as ET
import unittest

ROOT = Path(__file__).resolve().parents[1]
XML = ROOT / "security/cun_erp_provider_management_groups.xml"


class TestUnifiedPurchaseRoles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = ET.parse(XML).getroot()

    @classmethod
    def record(cls, xmlid):
        return next(r for r in cls.root.iter("record") if r.get("id") == xmlid)

    @classmethod
    def field(cls, xmlid, name):
        return next(f for f in cls.record(xmlid).findall("field") if f.get("name") == name)

    def test_single_visible_operational_role(self):
        role = self.field("group_cun_purchase_operator", "privilege_id")
        self.assertEqual(role.get("ref"), "privilege_cun_purchase_operations")
        for role_id in (
            "group_cun_requisition_quoting_user",
            "group_cun_adjudication_validator",
            "group_cun_act_signer",
        ):
            with self.subTest(role=role_id):
                self.assertEqual(self.field(role_id, "privilege_id").get("eval"), "False")

    def test_legacy_permissions_remain_implied(self):
        permissions = self.field("group_cun_purchase_operator", "implied_ids").get("eval")
        for group in (
            "group_cun_requisition_quoting_user",
            "group_cun_adjudication_validator",
            "group_cun_act_signer",
        ):
            self.assertIn(group, permissions)
        for protected_group in (
            "group_cun_integral_flow_manager",
            "group_cun_accounting_flow_user",
            "group_cun_s3_admin",
            "group_cun_erp_provider_approver",
            "stock.group_stock_user",
            "account.group_account_user",
        ):
            self.assertNotIn(protected_group, permissions)

    def test_no_administrator_auto_membership(self):
        text = self.field("group_cun_purchase_operator", "implied_ids").get("eval")
        self.assertNotIn("base.group_system", text)
        self.assertNotIn("base.group_system", self.record("group_cun_purchase_operator").attrib)

    def test_requisition_approvals_not_changed(self):
        source = (ROOT / "models/approval_cpefo02.py").read_text(encoding="utf-8")
        self.assertIn("_cun_get_active_quoting_users", source)
        self.assertIn('("all_group_ids", "in", group.id)', source)
        self.assertIn("group_cun_integral_flow_manager", source)

    def test_automatic_assignments_support_implied_roles(self):
        for path in (
            ROOT / "models/cun_requisition_quotation.py",
            ROOT / "models/cun_multi_award.py",
        ):
            source = path.read_text(encoding="utf-8")
            self.assertNotIn("validator.group_ids", source)
            self.assertIn("validator.all_group_ids", source)
        assignment_source = (ROOT / "models/cun_purchase_order.py").read_text(encoding="utf-8")
        self.assertIn('("all_group_ids", "in", group.id)', assignment_source)


if __name__ == "__main__":
    unittest.main()
