"""Isolated role-matrix regressions for CUN supplier evaluations.

No Odoo database is required. A live Odoo 19 test is required before release.
"""
import ast
import copy
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'models/cun_supplier_evaluation.py').read_text(encoding='utf-8')
TREE = ast.parse(SOURCE)
CLASS = next(node for node in TREE.body if isinstance(node, ast.ClassDef)
             and node.name == 'CunSupplierEvaluation')
METHOD = next(node for node in CLASS.body
              if isinstance(node, ast.FunctionDef) and node.name == '_cun_user_can_answer')


def get_check():
    fn = copy.deepcopy(METHOD)
    fn.decorator_list = []
    mod = ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[]))
    env = {}
    exec(compile(mod, '<eval-role-check>', 'exec'), env)
    return env[fn.name]


OPERATOR = 'cun_erp_provider_management.group_cun_purchase_operator'
INTEGRAL = 'cun_erp_provider_management.group_cun_integral_flow_manager'


class Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class User:
    def __init__(self, groups=(), active=True, share=False, companies=(1,)):
        self.groups = set(groups)
        self.active = active
        self.share = share
        self.company_ids = set(companies)

    def has_group(self, group):
        return group in self.groups


class Evaluation:
    _cun_user_can_answer = get_check()

    def __init__(self, user, phase, responsible=None, company=1, requisition=True):
        self.env = Obj(user=user)
        self.phase = phase
        self.responsible_id = responsible
        self.order_id = Obj(company_id=company,
                            cun_requisition_id=Obj(id=10) if requisition else None)

    def ensure_one(self):
        return None


class RoleMatrix(unittest.TestCase):
    def test_operator_can_answer_purchase_phases_without_assignment(self):
        user = User([OPERATOR])
        for phase in ('initial', 'closing'):
            with self.subTest(phase=phase):
                self.assertTrue(Evaluation(user, phase)._cun_user_can_answer())

    def test_operator_cannot_answer_area_without_assignment(self):
        self.assertFalse(Evaluation(User([OPERATOR]), 'requester')._cun_user_can_answer())

    def test_integral_can_answer_all_phases(self):
        user = User([INTEGRAL])
        for phase in ('initial', 'requester', 'closing'):
            with self.subTest(phase=phase):
                self.assertTrue(Evaluation(user, phase)._cun_user_can_answer())

    def test_assigned_evaluator_still_works_without_purchase_role(self):
        user = User()
        self.assertTrue(Evaluation(user, 'requester', responsible=user)._cun_user_can_answer())

    def test_admin_not_integral_by_default(self):
        user = User(['base.group_system'])
        self.assertFalse(Evaluation(user, 'initial')._cun_user_can_answer())

    def test_portal_user_cannot_answer(self):
        user = User([INTEGRAL], share=True)
        self.assertFalse(Evaluation(user, 'closing', responsible=user)._cun_user_can_answer())

    def test_operator_cannot_answer_other_company_or_external_order(self):
        user = User([OPERATOR], companies=(1,))
        self.assertFalse(Evaluation(user, 'initial', company=2)._cun_user_can_answer())
        self.assertFalse(Evaluation(user, 'closing', requisition=False)._cun_user_can_answer())

    def test_integral_cannot_answer_other_company_or_external_order(self):
        user = User([INTEGRAL], companies=(1,))
        self.assertFalse(Evaluation(user, 'requester', company=2)._cun_user_can_answer())
        self.assertFalse(Evaluation(user, 'requester', requisition=False)._cun_user_can_answer())

    def test_invoice_evaluation_keeps_responsible_and_records_actual_actor(self):
        submit = next(node for node in CLASS.body
                      if isinstance(node, ast.FunctionDef) and node.name == 'action_submit')
        segment = ast.get_source_segment(SOURCE, submit)
        self.assertIn("'submitted_by': self.env.uid", segment)
        self.assertNotIn("'responsible_id': self.env.uid", segment)

    def test_opening_modal_and_order_buttons_use_role_validation(self):
        for name in ('_action_evaluation_modal',):
            fn = next(node for node in CLASS.body
                      if isinstance(node, ast.FunctionDef) and node.name == name)
            self.assertIn('_check_evaluator()', ast.get_source_segment(SOURCE, fn))
        self.assertIn('evaluation._cun_user_can_answer()', SOURCE)

    def test_xml_rules_exist_for_evaluations_and_lines(self):
        root = ET.parse(ROOT / 'security/cun_supplier_evaluation_security.xml').getroot()
        ids = {el.get('id') for el in root.iter('record')}
        for name in ('rule_cun_supplier_eval_operator', 'rule_cun_supplier_eval_integral',
                     'rule_cun_supplier_eval_line_operator', 'rule_cun_supplier_eval_line_integral'):
            self.assertIn(name, ids)


if __name__ == '__main__':
    unittest.main()
