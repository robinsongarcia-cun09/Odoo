"""Isolated ACL regression checks for the CUN quotation helper on requisition forms.

They do not need an Odoo database, but they do not replace real-user browser tests.
"""
import ast
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'models/cun_requisition_quotation.py').read_text(encoding='utf-8')
TREE = ast.parse(SOURCE)
METHOD = next(
    node for klass in TREE.body
    if isinstance(klass, ast.ClassDef)
    for node in klass.body
    if isinstance(node, ast.FunctionDef)
    and node.name == '_compute_cun_has_pending_quotation_invitations'
)


def load_standalone_method():
    import copy
    function = copy.deepcopy(METHOD)
    function.decorator_list = []
    module = ast.fix_missing_locations(ast.Module(body=[function], type_ignores=[]))
    namespace = {}
    exec(compile(module, '<cun-test>', 'exec'), namespace)
    return namespace[function.name]


class User:
    def __init__(self, groups=()):
        self.groups = set(groups)

    def has_group(self, name):
        return name in self.groups


class Env:
    def __init__(self, user):
        self.user = user


class Requests:
    def __init__(self, user, records):
        self.env = Env(user)
        self.records = records

    def __iter__(self):
        return iter(self.records)


class ForbiddenRequest:
    def __init__(self):
        self.cun_has_pending_quotation_invitations = None

    def sudo(self):
        raise AssertionError('Normal requisition requester must never read quotation vendors')


class Invitation:
    invitation_state = 'draft'
    email_state = 'pending'
    whatsapp_state = 'pending'

    def _cun_get_whatsapp_quotation_template(self):
        return None


class InvitationList(list):
    def __getitem__(self, index):
        return InvitationList(super().__getitem__(index)) if isinstance(index, slice) else super().__getitem__(index)

    def _cun_get_whatsapp_quotation_template(self):
        return None


class AllowedRequest:
    def __init__(self, invitations):
        self.cun_quotation_vendor_ids = InvitationList(invitations)
        self.cun_has_pending_quotation_invitations = None
        self.was_sudo = False

    def sudo(self):
        self.was_sudo = True
        return self


class TestCunQuotationFormAcl(unittest.TestCase):
    def test_requester_does_not_traverse_quotation_records(self):
        request = ForbiddenRequest()
        load_standalone_method()(Requests(User(), [request]))
        self.assertIs(request.cun_has_pending_quotation_invitations, False)

    def test_authorized_quoting_role_still_gets_pending_indicator(self):
        request = AllowedRequest([Invitation()])
        role = 'cun_erp_provider_management.group_cun_requisition_quoting_user'
        load_standalone_method()(Requests(User([role]), [request]))
        self.assertTrue(request.was_sudo)
        self.assertIs(request.cun_has_pending_quotation_invitations, True)

    def test_quotation_views_remain_group_restricted(self):
        xml = ET.parse(ROOT / 'views/approval_cpefo02_views.xml').getroot()
        fields = [element for element in xml.iter('field')
                  if element.get('name') == 'cun_quotation_vendor_ids']
        self.assertEqual(len(fields), 2)
        self.assertTrue(fields[0].get('groups'))
        pages = [page for page in xml.iter('page') if page.get('name') == 'cun_comparator_pdf']
        self.assertEqual(len(pages), 1)
        self.assertTrue(pages[0].get('groups'))

    def test_comparator_restricted_for_normal_requester(self):
        comparator = next(
            node for klass in TREE.body if isinstance(klass, ast.ClassDef)
            for node in klass.body
            if isinstance(node, ast.FunctionDef) and node.name == '_compute_cun_comparator_html'
        )
        text = ast.get_source_segment(SOURCE, comparator)
        self.assertIn('if not quotation_reader:', text)
        self.assertIn('request.cun_comparator_html = False', text)
        self.assertIn('request.sudo().cun_quotation_vendor_ids', text)

    def test_no_global_quotation_acl_added(self):
        acl = (ROOT / 'security/ir.model.access.csv').read_text(encoding='utf-8')
        rows = [row for row in acl.splitlines()
                if ',model_cun_requisition_quotation_vendor,' in row]
        self.assertTrue(rows)
        self.assertFalse(any(',base.group_user,' in row for row in rows))


if __name__ == '__main__':
    unittest.main()
