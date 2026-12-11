"""Regressions for CUN requisitions submitted on behalf of another employee.

These structural tests run without a database. End-to-end HR access, onchange
and approval lifecycle still require Odoo 19 runtime tests.
"""
from pathlib import Path
import ast
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "models/approval_cpefo02.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)
APPROVAL_REQUEST = next(
    node for node in TREE.body
    if isinstance(node, ast.ClassDef) and node.name == "ApprovalRequest"
)
METHODS = {
    node.name: node for node in APPROVAL_REQUEST.body
    if isinstance(node, ast.FunctionDef)
}


class TestCunOnBehalfRequisition(unittest.TestCase):
    def test_form_allows_employee_selection_in_draft(self):
        root = ET.parse(ROOT / "views/approval_cpefo02_views.xml").getroot()
        fields = [x for x in root.iter("field") if x.get("name") == "cun_requester_employee_id"]
        self.assertEqual(len(fields), 1)
        self.assertEqual(fields[0].get("readonly"), "request_status != 'new'")
        self.assertIn("company_id", fields[0].get("domain", ""))

    def test_selected_employee_is_prioritized_over_creator(self):
        source = ast.get_source_segment(SOURCE, METHODS["_cun_get_requester_employee"])
        self.assertLess(source.index("selected = self.cun_requester_employee_id"),
                        source.index("owner = self.request_owner_id or self.env.user"))
        self.assertIn("return selected.sudo()", source)

    def test_automatic_approvers_use_selected_employee(self):
        for method in ("_cun_get_auto_approver_specs", "_compute_cun_approver_preview"):
            source = ast.get_source_segment(SOURCE, METHODS[method])
            self.assertIn("_cun_get_requester_employee()", source)

    def test_integral_shortcut_not_applied_on_behalf(self):
        source = ast.get_source_segment(SOURCE, METHODS["_cun_get_integral_flow_user"])
        self.assertIn("requester.user_id != owner", source)

    def test_change_only_in_draft_and_refreshes_approvers(self):
        source = ast.get_source_segment(SOURCE, METHODS["write"])
        self.assertIn('"cun_requester_employee_id" in vals', source)
        self.assertIn('request.request_status != "new"', source)
        self.assertIn('_cun_sync_auto_approvers_persisted()', source)


if __name__ == '__main__':
    unittest.main()
