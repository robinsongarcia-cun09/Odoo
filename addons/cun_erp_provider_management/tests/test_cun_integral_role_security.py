"""Static regression checks for optional CUN integral role in Odoo 19.

Actual user/group behavior must also be tested in an Odoo database.
"""
import ast
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


class TestIntegralRoleSecurity(unittest.TestCase):
    def setUp(self):
        self.root = ET.parse(ROOT / "security/cun_erp_provider_management_groups.xml").getroot()
        self.group = next(
            record for record in self.root.iter("record")
            if record.get("id") == "group_cun_integral_flow_manager"
        )

    def test_integral_role_is_not_automatically_implied_by_admin(self):
        fields = {field.get("name"): field for field in self.group.findall("field")}
        self.assertIn("implied_by_ids", fields)
        self.assertEqual(fields["implied_by_ids"].get("eval"),
                         "[(3, ref('base.group_system'))]")

    def test_integral_role_keeps_explicit_operational_permissions(self):
        fields = {field.get("name"): field for field in self.group.findall("field")}
        permission_relations = fields["implied_ids"].get("eval")
        for ref in ("group_cun_requisition_quoting_user", "group_cun_adjudication_validator",
                    "group_cun_erp_provider_approver", "group_cun_accounting_flow_user",
                    "group_cun_act_signer", "purchase.group_purchase_manager"):
            with self.subTest(group=ref):
                self.assertIn(ref, permission_relations)

    def test_integral_workflow_still_checks_explicit_integral_role(self):
        source = (ROOT / "models/approval_cpefo02.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        methods = {fn.name: fn for node in ast.walk(tree)
                   if isinstance(node, ast.ClassDef) for fn in node.body
                   if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))}
        for method_name in ("_cun_get_integral_flow_user", "action_cun_integral_approve_request"):
            self.assertIn(method_name, methods)
            self.assertIn("group_cun_integral_flow_manager", ast.get_source_segment(
                source, methods[method_name]))


if __name__ == "__main__":
    unittest.main()
