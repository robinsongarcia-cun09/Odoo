from unittest.mock import patch
from odoo import Command, fields
from odoo.tools.mail import email_normalize
from ..models import budget_notification, budget_request
from ..models.budget_notification import budget_email_address as real_budget_email_address
from odoo.exceptions import AccessError, ValidationError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import Form


@tagged('post_install', '-at_install')
class TestBudgetCodeRequest(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        group = 'cun_erp_budget_management.group_budget_'
        def make_user(suffix, role):
            return cls.env['res.users'].with_context(no_reset_password=True).create({
                'name': 'Prueba presupuesto ' + suffix,
                'login': 'cun_budget_v5_' + suffix,
                'email': suffix + '@example.test',
                'company_id': company.id,
                'company_ids': [Command.set(company.ids)],
                'group_ids': [Command.set([cls.env.ref(group + role).id, cls.env.ref('base.group_user').id])],
            })
        cls.worker = make_user('worker', 'user')
        cls.leader = make_user('leader', 'reviewer')
        cls.finance = make_user('finance', 'manager')
        cls.other = make_user('other', 'user')
        # Only known fixture addresses are permitted in this transactional test.
        # Production still rejects every example.test address; no real SMTP is used.
        fixture_addresses = {u.email for u in (cls.worker, cls.leader, cls.finance, cls.other)} | {'other-employee@example.test'}
        def fixture_email(value):
            normalized = email_normalize(value or '')
            return normalized if normalized in fixture_addresses else False
        for module in (budget_notification, budget_request):
            patcher = patch.object(module, 'budget_email_address', side_effect=fixture_email)
            patcher.start()
            cls.addClassCleanup(patcher.stop)
        dep = cls.env['hr.department'].create({'name': 'Área pruebas V5', 'company_id': company.id})
        leader_emp = cls.env['hr.employee'].create({'name': cls.leader.name, 'user_id': cls.leader.id, 'company_id': company.id, 'department_id': dep.id, 'work_email': 'leader@example.test'})
        dep.manager_id = leader_emp
        cls.other_emp = cls.env['hr.employee'].create({'name': cls.other.name, 'user_id': cls.other.id, 'company_id': company.id, 'department_id': dep.id, 'parent_id': leader_emp.id, 'identification_id': '900000006', 'work_email': 'other-employee@example.test'})
        cls.emp = cls.env['hr.employee'].create({'name': cls.worker.name, 'user_id': cls.worker.id, 'company_id': company.id, 'department_id': dep.id, 'parent_id': leader_emp.id, 'identification_id': '900000005', 'work_email': 'worker@example.test'})
        org = cls.env['cun.erp.budget.org']
        cls.vice = org.create({'name': 'Vicerrectoría pruebas V5', 'level': 'vice', 'company_id': company.id})
        cls.area = org.create({'name': dep.name, 'level': 'area', 'parent_id': cls.vice.id, 'company_id': company.id, 'hr_department_id': dep.id})
        cls.cat = org.create({'name': 'Operación V5', 'level': 'category', 'parent_id': cls.area.id, 'company_id': company.id})
        cls.sub = org.create({'name': 'Software V5', 'level': 'subcategory', 'parent_id': cls.cat.id, 'company_id': company.id})
        cls.route = cls.env.ref('cun_erp_budget_management.route_purchase')
        cls.code = cls.env['cun.erp.budget.code'].create({'name': 'TEST-CUN-V5', 'company_id': company.id, 'period': fields.Date.context_today(cls.env['cun.erp.budget.code']).replace(day=1), 'account_code': '5105', 'activity': 'Pruebas V5', 'assigned': 0, 'available': 0})

    def _new(self):
        return self.env['cun.erp.budget.request'].with_user(self.worker).create({'category_id': self.cat.id, 'subcategory_id': self.sub.id, 'route_id': self.route.id, 'notes': 'Solicitud de referencia sin monto', 'source_id': self.code.id})

    def test_flow_without_amount_and_zero_balance(self):
        req = self._new()
        self.assertEqual(req.kind, 'code')
        self.assertEqual(req.document, '900000005')
        self.assertEqual(req.vice_id.id, self.vice.id)
        self.assertEqual(req.area_id.id, self.area.id)
        self.assertEqual(req.reviewer_id.id, self.leader.id)
        self.assertFalse(req.approved_code_id)
        req.action_submit()
        self.assertEqual(req.state, 'review')
        fin = req.with_user(self.leader)
        with self.assertRaises(AccessError):
            fin.write({'source_id': False})
        self.assertEqual(fin.source_id.id, self.code.id)
        self.assertFalse(fin.approved_code_id)
        fin.action_approve()
        self.assertEqual(req.state, 'approved')
        self.assertEqual(req.approved_code_id.id, self.code.id)
        self.assertTrue(req.authorization)
        self.assertEqual(self.code.available, 0)
        self.assertEqual(self.code.assigned, 0)

    def test_protected_fields(self):
        req = self._new()
        for vals in ({'amount': 100}, {'kind': 'recat'}, {'document': '123'}, {'state': 'approved'}):
            with self.assertRaises(AccessError):
                req.write(vals)
        with self.assertRaises(AccessError):
            req.action_approve()
        with self.assertRaises(AccessError):
            req.with_user(self.other).read(['document'])
        with self.assertRaises(ValidationError):
            self.env['cun.erp.budget.request'].with_user(self.worker).create({'kind': 'recat'})

    def test_select_code_in_draft_and_require_at_submission(self):
        req = self._new()
        self.assertEqual(req.source_id.id, self.code.id)
        self.assertEqual(req.source_account, '5105')
        self.assertTrue(req.can_assign_code)
        req.write({'source_id': False})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            req.action_submit()
        req.write({'source_id': self.code.id})
        req.action_submit()
        self.assertFalse(req.can_assign_code)
        with self.assertRaises(AccessError):
            req.write({'source_id': False})
        with self.assertRaises(AccessError):
            req.with_user(self.leader).write({'source_id': False})

    def test_category_can_be_selected_before_area_mapping(self):
        self.area.hr_department_id = False
        req = self._new()
        self.assertFalse(req.area_id)
        self.assertEqual(req.category_id.id, self.cat.id)
        self.assertEqual(req.subcategory_id.id, self.sub.id)
        self.assertEqual(req.category_id.id, self.cat.id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            req.action_submit()
        self.area.hr_department_id = self.emp.department_id
        # Reselecting the applicant on an authorized draft re-resolves the HR mapping.
        req.write({'requester_id': self.worker.id, 'category_id': self.cat.id, 'subcategory_id': self.sub.id})
        self.assertEqual(req.area_id.id, self.area.id)
        self.assertEqual(req.subcategory_id.id, self.sub.id)
        req.action_submit()
        self.assertEqual(req.state, 'review')

    def test_category_change_clears_subcategory(self):
        req = self._new()
        new_category = self.env['cun.erp.budget.org'].create({
            'name': 'Otra categoría V5', 'level': 'category', 'parent_id': self.area.id,
            'company_id': self.area.company_id.id})
        req.write({'category_id': new_category.id})
        self.assertFalse(req.subcategory_id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            req.write({'subcategory_id': self.sub.id})

    def test_notification_and_no_duplicates(self):
        req = self._new()
        req.action_submit()
        self.assertEqual(req.last_notice_stage, 'review')
        self.assertTrue(req.last_notice_message_ids)
        mails = req._stage_mails()
        self.assertTrue(mails, 'Must generate native email, not only chatter')
        self.assertIn(self.leader.email, ','.join(filter(None, mails.mapped('email_to'))) + ','.join(filter(None, mails.recipient_ids.mapped('email'))))
        ids = req.last_notice_message_ids.ids
        req.action_notify_responsible()
        self.assertEqual(req.last_notice_message_ids.ids, ids)
        req.with_user(self.leader).action_approve()
        self.assertTrue(all(m.state == 'cancel' for m in mails.filtered(lambda m: m.state != 'sent')))
        self.assertEqual(req.last_notice_stage, 'approved')
        self.assertTrue(req._stage_mails())

    def test_v8_delegation_by_ordinary_requester(self):
        vals = {'requester_id': self.worker.id, 'source_id': self.code.id, 'route_id': self.route.id,
                'category_id': self.cat.id, 'subcategory_id': self.sub.id}
        model = self.env['cun.erp.budget.request']
        req = model.with_user(self.other).create(vals)
        self.assertEqual(req.requester_id, self.worker)
        self.assertEqual(req.document, self.emp.identification_id)
        self.assertEqual(req.reviewer_id, self.leader)
        self.assertEqual(req.create_uid, self.other)
        self.assertTrue(req.can_edit_draft)
        self.assertTrue(req.can_select_requester)
        self.assertTrue(req.with_user(self.worker).can_edit_draft)
        req.write({'requester_id': self.other.id})
        self.assertEqual(req.document, self.other_emp.identification_id)
        self.assertFalse(req.category_id)
        self.assertFalse(req.subcategory_id)
        req.write({'requester_id': self.worker.id, 'category_id': self.cat.id, 'subcategory_id': self.sub.id})
        self.assertEqual(req.document, self.emp.identification_id)
        req.action_submit()
        self.assertEqual(req.state, 'review')
        self.assertEqual(req.with_user(self.worker).read(['requester_id'])[0]['requester_id'][0], self.worker.id)
        self.assertFalse(req.can_select_requester)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            req.write({'requester_id': self.other.id})

    def test_v8_open_form_and_onchange_without_create(self):
        model = self.env['cun.erp.budget.request'].with_user(self.worker)
        count = model.search_count([])
        # Native Form helper: no save(), no context-manager exit (which saves).
        form = Form(model)
        self.assertEqual(form.requester_id, self.worker)
        self.assertEqual(form.document, self.emp.identification_id)
        form.requester_id = self.other
        self.assertEqual(form.document, self.other_emp.identification_id)
        self.assertEqual(form.email, self.other_emp.work_email)
        self.assertEqual(form.vice_id, self.vice)
        self.assertEqual(form.area_id, self.area)
        self.assertEqual(form.reviewer_id, self.leader)
        self.assertEqual(model.search_count([]), count)
        form.source_id = self.code
        form.route_id = self.route
        req = form.save()
        self.assertEqual(model.search_count([]), count + 1)
        self.assertEqual(req.requester_id, self.other)
        self.assertEqual(req.create_uid, self.worker)
        self.assertNotEqual(req.name, 'Nuevo')

    def test_v8_reject_default_only_creation(self):
        model = self.env['cun.erp.budget.request'].with_user(self.worker)
        count = model.search_count([])
        for vals in ({}, {'requester_id': self.other.id}, {'notes': '   '}):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                model.create(vals)
        self.assertEqual(model.search_count([]), count)

    def test_v15_admin_can_approve_delegated_request(self):
        model = self.env['cun.erp.budget.request']
        req = model.with_user(self.finance).create({'requester_id': self.worker.id,
            'source_id': self.code.id, 'route_id': self.route.id,
            'category_id': self.cat.id, 'subcategory_id': self.sub.id})
        req.action_submit()
        self.assertTrue(req.can_decide)
        req.action_approve()
        self.assertEqual(req.state, 'approved')
        self.assertEqual(req.decision_user_id, self.finance)
        self.assertEqual(req.approved_code_id, self.code)

    def test_roles_one_privilege(self):
        groups = [self.env.ref('cun_erp_budget_management.group_budget_' + role) for role in ('user', 'reviewer', 'manager')]
        self.assertEqual(len(set(g.privilege_id.id for g in groups)), 1)
        self.assertTrue(self.finance.has_group('cun_erp_budget_management.group_budget_reviewer'))
        self.assertFalse(self.worker.has_group('cun_erp_budget_management.group_budget_manager'))

    def test_failed_email_recovery_and_old_request(self):
        req = self._new()
        # Simulate a V5 record sent before notifications existed.
        from ..models.budget_request import CunBudgetRequest
        super(CunBudgetRequest, req).write({'state': 'review'})
        self.assertFalse(req.last_notice_message_ids)
        req.action_notify_responsible()
        mail = req._stage_mails()
        self.assertTrue(mail)
        mail.write({'state': 'exception', 'failure_reason': 'SMTP test'})
        req.invalidate_recordset(['notification_summary'])
        self.assertIn('Falló', req.notification_summary)
        req.action_notify_responsible()
        self.assertEqual(req._stage_mails().ids, mail.ids)
        self.assertEqual(mail.state, 'outgoing')

    def test_v7_menu_visibility_by_role(self):
        prefix = 'cun_erp_budget_management.'
        expected = {
            'worker': {'root', 'new'},
            'leader': {'root', 'new', 'requests', 'my_review', 'codes'},
            'finance': {'root', 'new', 'requests', 'my_review', 'codes', 'config', 'org', 'routes'},
        }
        all_names = expected['finance']
        menu_ids = {name: self.env.ref(prefix + 'menu_budget_' + name).id for name in all_names}
        for role, names in expected.items():
            user = getattr(self, role)
            visible = self.env['ir.ui.menu'].with_user(user)._visible_menu_ids(debug=False)
            self.assertEqual({name for name, mid in menu_ids.items() if mid in visible}, names, role)
        # Hiding the catalog does not remove the read access required by source_id.
        self.assertEqual(self.code.with_user(self.worker).read(['name'])[0]['name'], self.code.name)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            self.code.with_user(self.worker).write({'activity': 'No autorizado'})
        for name in ('requests', 'my_review', 'codes'):
            action = self.env.ref(prefix + 'action_budget_' + name)
            self.assertEqual(action.group_ids, self.env.ref(prefix + 'group_budget_reviewer'))
        self.assertFalse(self.worker.has_group(prefix + 'group_budget_reviewer'))
        self.assertFalse(self.env.ref(prefix + 'menu_budget_notification_config').active)


    def test_v9_delete_drafts_including_legacy_and_lines(self):
        from ..models.budget_request import CunBudgetRequest, CunBudgetRequestLine
        current = self._new()
        legacy = self._new()
        # Reproduce drafts persisted by releases before V4, bypassing current
        # creation restrictions only in the test fixture.
        super(CunBudgetRequest, legacy.sudo()).write({
            'kind': 'recat', 'amount': 100, 'mode': 'account', 'invoice': 'yes',
            'destination_id': self.code.id,
        })
        line = super(CunBudgetRequestLine, self.env['cun.erp.budget.request.line'].sudo()).create({
            'request_id': legacy.id, 'code_id': self.code.id, 'amount': 100,
        })
        self.assertTrue(legacy.line_ids)
        (current | legacy).unlink()
        self.assertFalse((current | legacy).exists())
        self.assertFalse(line.exists())
        self.assertTrue(self.code.exists())

    def test_v9_delete_delegated_and_admin_drafts(self):
        model = self.env['cun.erp.budget.request']
        delegated = model.with_user(self.other).create({
            'requester_id': self.worker.id, 'notes': 'Borrador delegado',
        })
        delegated.with_user(self.worker).unlink()
        self.assertFalse(delegated.exists())
        delegated = model.with_user(self.other).create({
            'requester_id': self.worker.id, 'notes': 'Borrador delegado',
        })
        delegated.unlink()
        self.assertFalse(delegated.exists())
        req = self._new()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            req.with_user(self.other).unlink()
        self.assertTrue(req.exists())
        req.with_user(self.finance).unlink()
        self.assertFalse(req.exists())

    def test_v15_delete_protects_decided_states_and_mixed_batch(self):
        from ..models.budget_request import CunBudgetRequest
        draft = self._new()
        for state in ('finance', 'approved', 'rejected'):
            req = self._new()
            super(CunBudgetRequest, req.sudo()).write({'state': state})
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                (draft | req).with_user(self.finance).unlink()
            self.assertTrue(draft.exists())
            self.assertTrue(req.exists())
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                req.with_user(self.worker).unlink()
            self.assertTrue(req.exists())

    def test_v10_review_pool_independent_of_hr_manager(self):
        prefix = 'cun_erp_budget_management.group_budget_'
        # The HR manager has only requester access. An unrelated administrator
        # is eligible to review through the inherited reviewer group.
        self.leader.write({'group_ids': [Command.unlink(self.env.ref(prefix + 'reviewer').id), Command.link(self.env.ref(prefix + 'user').id)]})
        req = self._new()
        self.assertEqual(req.reviewer_id, self.leader)
        req.action_submit()
        self.assertNotIn(self.leader, req._stage_recipients())
        self.assertIn(self.finance, req._stage_recipients())
        mails = req._stage_mails()
        addresses = ','.join(filter(None, mails.mapped('email_to'))) + ','.join(filter(None, mails.recipient_ids.mapped('email')))
        self.assertIn(self.finance.email, addresses)
        self.assertNotIn(self.leader.email, addresses)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            req.with_user(self.leader).action_approve()
        req.with_user(self.finance).action_approve()
        self.assertEqual(req.review_user_id, self.finance)
        self.assertEqual(req.state, 'approved')
        self.assertEqual(req.reviewer_id, self.leader)

    def test_v10_reviewer_not_manager_can_review_and_see_pending(self):
        prefix = 'cun_erp_budget_management.group_budget_'
        self.other.write({'group_ids': [Command.link(self.env.ref(prefix + 'reviewer').id)]})
        req = self._new()
        req.action_submit()
        self.assertNotIn(self.other, req._stage_recipients())
        self.assertEqual(req._stage_recipients(), self.leader)
        self.assertTrue(req.with_user(self.other).can_decide)
        req.with_user(self.other).action_approve()
        self.assertEqual(req.review_user_id, self.other)
        self.assertEqual(req.decision_user_id, self.other)
        self.assertEqual(req.with_user(self.other).state, 'approved')
        self.assertEqual(req.approved_code_id, self.code)
        authorization = req.authorization
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            req.with_user(self.finance).action_approve()
        self.assertEqual(req.authorization, authorization)

    def test_v10_cancel_stale_review_mail_and_retry(self):
        prefix = 'cun_erp_budget_management.group_budget_'
        req = self._new()
        req.action_submit()
        leader_mail = req._stage_mails().filtered(lambda m: self.leader.email in (m.email_to or '') or self.leader.email in m.recipient_ids.mapped('email'))
        self.assertTrue(leader_mail)
        self.leader.write({'group_ids': [Command.unlink(self.env.ref(prefix + 'reviewer').id), Command.link(self.env.ref(prefix + 'user').id)]})
        req.action_notify_responsible()
        self.assertTrue(all(m.state == 'cancel' for m in leader_mail))
        ids = req.last_notice_message_ids.ids
        req.action_notify_responsible()
        self.assertEqual(req.last_notice_message_ids.ids, ids)
        self.assertEqual(req.state, 'review')

    def test_v15_gestor_creator_can_decide_on_behalf_of_other(self):
        req = self.env['cun.erp.budget.request'].with_user(self.leader).create({
            'requester_id': self.worker.id, 'source_id': self.code.id, 'route_id': self.route.id,
            'category_id': self.cat.id, 'subcategory_id': self.sub.id})
        req.action_submit()
        self.assertIn(self.leader, req._role_recipients('reviewer'))
        self.assertNotIn(self.leader, req._stage_recipients())  # prefer another recipient if available
        self.assertTrue(req.can_decide)
        req.action_approve()
        self.assertEqual(req.state, 'approved')

    def test_v12_reviewer_can_reject_with_reason(self):
        req = self._new()
        req.action_submit()
        reviewer = req.with_user(self.leader)
        action = reviewer.action_reject()
        self.assertEqual(action['target'], 'new')
        self.assertEqual(action['res_model'], 'cun.erp.budget.reject.wizard')
        self.assertEqual(action['context']['default_request_id'], req.id)
        self.assertEqual(req.state, 'review')
        self.assertFalse(req.decision_note)
        old_messages = req.last_notice_message_ids.ids
        wizard_model = self.env[action['res_model']].with_user(self.leader).with_context(action['context'])
        # Canceling a modal never applies a decision.
        canceled = wizard_model.create({'reason': 'Cancelado'})
        canceled.unlink()
        self.assertEqual(req.state, 'review')
        self.assertEqual(req.last_notice_message_ids.ids, old_messages)
        self.assertFalse(req.decision_note)
        blank = wizard_model.create({'reason': '   '})
        with self.assertRaises(UserError), self.env.cr.savepoint():
            blank.action_confirm_rejection()
        self.assertEqual(req.state, 'review')
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            reviewer.write({'decision_note': 'No se permite escritura directa'})
        wizard = wizard_model.create({'reason': '  No corresponde al trámite  '})
        self.assertEqual(wizard.action_confirm_rejection()['type'], 'ir.actions.act_window_close')
        self.assertEqual(req.state, 'rejected')
        self.assertEqual(req.decision_note, 'No corresponde al trámite')
        self.assertEqual(req.decision_user_id, self.leader)
        self.assertEqual(req.review_user_id, self.leader)
        self.assertTrue(req.decision_date)
        self.assertFalse(req.approved_code_id)
        self.assertFalse(req.authorization)
        self.assertEqual(req.last_notice_stage, 'rejected')
        self.assertTrue(any('No corresponde al trámite' in (m.body or '') for m in req.sudo().message_ids))
        self.assertTrue(any('No corresponde al trámite' in (m.body or '') for m in req.sudo().last_notice_message_ids))
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            wizard.action_confirm_rejection()

    def test_v12_rejection_security_and_stale_dialog(self):
        req = self._new()
        req.action_submit()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            req.action_reject()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            self.env['cun.erp.budget.reject.wizard'].with_user(self.worker).create({'request_id': req.id, 'reason': 'Sin permiso'})
        wizard = self.env['cun.erp.budget.reject.wizard'].with_user(self.leader).create({'request_id': req.id, 'reason': 'Ya no aplica'})
        req.with_user(self.finance).action_approve()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            wizard.action_confirm_rejection()
        self.assertEqual(req.state, 'approved')
        self.assertFalse(req.decision_note)

    def test_v11_migration_preserves_request_and_returns_to_queue(self):
        from ..models.budget_request import CunBudgetRequest
        req = self._new()
        req.action_submit()
        old_mails = req._stage_mails()
        # Simulate a legacy tracked finance notification without sending mail.
        super(CunBudgetRequest, req.sudo()).write({
            'state': 'finance', 'review_user_id': self.leader.id,
            'last_notice_stage': 'finance',
        })
        radicado = req.name
        req.sudo()._migrate_legacy_finance()
        self.assertEqual(req.state, 'review')
        self.assertEqual(req.name, radicado)
        self.assertEqual(req.source_id, self.code)
        self.assertFalse(req.approved_code_id)
        self.assertFalse(req.review_user_id)
        self.assertFalse(req.last_notice_message_ids)
        self.assertTrue(all(m.state == 'cancel' for m in old_mails.filtered(lambda m: m.state != 'sent')))
        req.with_user(self.leader).action_approve()
        self.assertEqual(req.state, 'approved')

    def test_v14_only_one_notice_despite_many_reviewers(self):
        self.other.write({'group_ids': [Command.link(self.env.ref('cun_erp_budget_management.group_budget_reviewer').id)]})
        req = self._new()
        req.action_submit()
        self.assertGreaterEqual(len(req._role_recipients('reviewer')), 3)
        self.assertEqual(req._stage_recipients(), self.leader)
        self.assertEqual(len(req._stage_mails()), 1)
        self.assertEqual(len(req.last_notice_message_ids), 1)
        req.action_notify_responsible()
        self.assertEqual(len(req._stage_mails()), 1)
        self.assertTrue(req.with_user(self.other).can_decide)

    def test_v14_no_valid_email_does_not_block_workflow(self):
        self.leader.email = 'demo@cun.local'
        self.finance.email = 'demo@example.invalid'
        req = self._new()
        req.action_submit()
        self.assertEqual(req.state, 'review')
        self.assertFalse(req._stage_recipients())
        self.assertFalse(req._stage_mails())
        self.assertTrue(req.with_user(self.leader).can_decide)
        req.with_user(self.leader).action_approve()
        self.assertEqual(req.state, 'approved')

    def test_v14_notification_exception_preserves_submission_and_rejection(self):
        req = self._new()
        with patch.object(type(req), '_notify_budget_stage', side_effect=RuntimeError('test mail failure')):
            req.action_submit()
            self.assertEqual(req.state, 'review')
            req.with_user(self.finance)._reject_with_reason('Motivo de prueba')
            self.assertEqual(req.state, 'rejected')
            self.assertEqual(req.decision_note, 'Motivo de prueba')
        self.assertFalse(req._stage_mails())

    def test_v13_reserved_addresses_and_conflict(self):
        for address in ('demo@cun.local', 'demo@example.com', 'demo@cun.example.invalid', 'employee.1@example.test', 'demo@localhost', 'a@example.org', 'a@sub.example.net', 'a@gmail.com,b@gmail.com', ''):
            self.assertFalse(real_budget_email_address(address), address)
        # Role changes after configuration cannot cause broadcast or unauthorized mail.
        req = self.env['cun.erp.budget.request'].with_user(self.leader).create({
            'requester_id': self.worker.id, 'source_id': self.code.id, 'route_id': self.route.id,
            'category_id': self.cat.id, 'subcategory_id': self.sub.id})
        req.action_submit()
        self.assertEqual(req._stage_recipients(), self.finance)
        self.assertEqual(len(req._stage_mails()), 1)
        self.assertTrue(req.with_user(self.finance).can_decide)

    def test_v14_invalid_gestor_email_falls_back_to_admin(self):
        self.leader.email = 'demo@cun.local'
        req = self._new()
        req.action_submit()
        self.assertEqual(req._stage_recipients(), self.finance)
        self.assertEqual(len(req._stage_mails()), 1)
        self.assertEqual(req.state, 'review')

    def test_v13_final_decision_fake_email_is_not_sent(self):
        self.emp.work_email = 'demo@cun.local'
        req = self._new()
        req.action_submit()
        req.with_user(self.leader).action_approve()
        self.assertEqual(req.state, 'approved')
        self.assertFalse(req._stage_mails())

    def test_v15_admin_can_reject_request_created_for_worker(self):
        req = self.env['cun.erp.budget.request'].with_user(self.finance).create({
            'requester_id': self.worker.id, 'source_id': self.code.id, 'route_id': self.route.id,
            'category_id': self.cat.id, 'subcategory_id': self.sub.id})
        req.action_submit()
        self.assertTrue(req.can_decide)
        action = req.action_reject()
        self.assertEqual(action['target'], 'new')
        wizard = self.env[action['res_model']].with_user(self.finance).with_context(action['context']).create({'reason': 'Código no corresponde'})
        wizard.action_confirm_rejection()
        self.assertEqual(req.state, 'rejected')
        self.assertEqual(req.decision_user_id, self.finance)
        self.assertEqual(req.decision_note, 'Código no corresponde')
        self.assertFalse(req.approved_code_id)
        self.assertLessEqual(len(req._stage_mails()), 1)

    def test_v15_actual_beneficiary_cannot_decide(self):
        self.worker.write({'group_ids': [Command.link(self.env.ref('cun_erp_budget_management.group_budget_manager').id)]})
        req = self._new()
        req.action_submit()
        self.assertFalse(req.can_decide)
        for method in (req.action_approve, req.action_reject):
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                method()
        self.assertEqual(req.state, 'review')

    def test_v15_only_admin_can_delete_pending_requests(self):
        req = self._new()
        req.action_submit()
        mails = req._stage_mails()
        for user in (self.worker, self.leader):
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                req.with_user(user).unlink()
        self.assertTrue(req.exists())
        draft = self._new()
        (draft | req).with_user(self.finance).unlink()
        self.assertFalse((draft | req).exists())
        self.assertTrue(self.code.exists())
        self.assertFalse(mails.exists().filtered(lambda m: m.state in ('outgoing', 'exception')))

    def test_v15_submission_lists_all_missing_fields(self):
        req = self._new()
        req.write({'category_id': False, 'route_id': False, 'source_id': False})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            req.action_submit()
        try:
            req._validate_submission()
        except ValidationError as exc:
            for label in ('Categoría', 'Subcategoría', 'Finalidad del código', 'Código presupuestal solicitado'):
                self.assertIn(label, str(exc))
        else:
            self.fail('Debe indicar todos los campos faltantes')
        self.assertEqual(req.state, 'draft')
