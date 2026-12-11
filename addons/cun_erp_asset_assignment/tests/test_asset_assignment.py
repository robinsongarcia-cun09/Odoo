"""Pruebas integrales del flujo de custodia sobre una base Odoo aislada."""

import base64
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user

from odoo.addons.cun_erp_asset_assignment.models.asset_assignment import (
    CunAssetAssignment,
)


@tagged('post_install', '-at_install')
class TestCunAssetAssignment(TransactionCase):
    def test_assigned_asset_list_uses_past_tense_colaborador(self):
        """La lista de custodias finalizadas no dice que aún va a recibir."""
        from lxml import etree
        view = self.env.ref('cun_erp_asset_assignment.view_cun_asset_assignment_list_custody')
        arch = etree.fromstring(view.arch_db.encode())
        columns = arch.xpath("//list/field[@name='employee_id']/@string")
        self.assertEqual(columns, ['Colaborador que recibió'])
        self.assertEqual(arch.xpath('//list/@create'), ['0'])
        action = self.env.ref('cun_erp_asset_assignment.action_cun_asset_in_custody')
        self.assertIn(view.id, action.view_ids.mapped('view_id').ids)

    def test_request_list_has_spanish_labels_and_future_colaborador(self):
        from lxml import etree
        view = self.env.ref('cun_erp_asset_assignment.view_cun_asset_assignment_list')
        arch = etree.fromstring(view.arch_db.encode())
        expected = {
            'name': 'Número de solicitud',
            'company_id': 'Compañía',
            'employee_id': 'Colaborador que recibirá el activo',
            'state': 'Estado',
            'create_date': 'Fecha de solicitud',
            'delivered_at': 'Fecha de entrega',
        }
        for field_name, label in expected.items():
            self.assertEqual(arch.xpath("//list/field[@name='%s']/@string" % field_name), [label])

    def test_portal_token_is_not_saved_in_plaintext_and_is_single_use(self):
        import hashlib
        import secrets
        from datetime import timedelta
        assignment = self._approved_request(self._product())
        assignment.sudo().write({'state': 'awaiting_signature'})
        secret = secrets.token_urlsafe(32)
        invitation = self.env['cun.asset.portal.invitation'].sudo().create({
            'assignment_id': assignment.id,
            'phase': 'delivery',
            'token_hash': hashlib.sha256(secret.encode()).hexdigest(),
            'expires_at': fields.Datetime.now() + timedelta(days=1),
        })
        model = self.env['cun.asset.portal.invitation']
        self.assertEqual(model._find_valid(secret), invitation)
        self.assertNotEqual(secret, invitation.token_hash)
        self.assertFalse(model._find_valid('incorrect-or-fabricated-token-0000000000000000000'))
        invitation.sudo().write({'used_at': fields.Datetime.now()})
        self.assertFalse(model._find_valid(secret))

    def test_portal_token_expires_without_employee_account(self):
        import hashlib
        import secrets
        from datetime import timedelta
        assignment = self._approved_request(self._product())
        assignment.sudo().write({'state': 'return_signature'})
        secret = secrets.token_urlsafe(32)
        invitation = self.env['cun.asset.portal.invitation'].sudo().create({
            'assignment_id': assignment.id,
            'phase': 'return',
            'token_hash': hashlib.sha256(secret.encode()).hexdigest(),
            'expires_at': fields.Datetime.now() - timedelta(minutes=1),
        })
        self.assertFalse(self.env['cun.asset.portal.invitation']._find_valid(secret))
        invitation.sudo().write({'expires_at': fields.Datetime.now() + timedelta(days=1)})
        self.assertEqual(self.env['cun.asset.portal.invitation']._find_valid(secret), invitation)

    def test_portal_email_list_deduplicates_and_does_not_require_res_users(self):
        assignment = self._approved_request(self._product())
        assignment.sudo().write({'portal_contact_email': 'empleado.personal@example.invalid'})
        addresses = assignment._employee_contact_addresses()
        self.assertIn('empleado.personal@example.invalid', addresses)
        self.assertEqual(len(addresses), len(set(a.lower() for a in addresses)))
        self.assertNotIn('cun_asset_mail_copy', self.env['ir.attachment']._fields)
        self.assertIn('description', self.env['ir.attachment']._fields)

    def test_portal_recipient_uses_user_email_and_private_email(self):
        """La invitación se dirige al colaborador, aun si su correo está en res.users."""
        assignment = self._approved_request(self._product())
        self.employee_user.sudo().write({'email': 'colaborador.usuario@example.invalid'})
        self.employee.sudo().write({'private_email': 'colaborador.personal@example.invalid'})
        emails = assignment._employee_contact_addresses()
        self.assertIn('colaborador.usuario@example.invalid', emails)
        self.assertIn('colaborador.personal@example.invalid', emails)
        self.assertEqual(len(emails), len(set(e.casefold() for e in emails)))

    def test_archived_worker_uses_personal_not_user_email(self):
        """Al archivar un empleado, su correo corporativo no debe reutilizarse."""
        assignment = self._approved_request(self._product())
        self.employee_user.sudo().write({'email': 'corporativo@example.invalid'})
        self.employee.sudo().write({
            'private_email': 'contacto.personal@example.invalid', 'active': False,
        })
        emails = assignment._employee_contact_addresses()
        self.assertIn('contacto.personal@example.invalid', emails)
        self.assertNotIn('corporativo@example.invalid', emails)

    def test_manual_invitation_reports_missing_worker_contact(self):
        """El botón no debe terminar silenciosamente cuando no hay correo."""
        assignment = self._approved_request(self._product())
        assignment.sudo().write({'state': 'awaiting_signature'})
        with patch.object(CunAssetAssignment, '_employee_contact_addresses', return_value=[]):
            with self.assertRaisesRegex(UserError, 'no tiene un correo válido'):
                assignment._send_portal_invitation('delivery', resend=True)

    def test_temporary_mail_copy_uses_standard_attachment_description(self):
        """No introduce columnas globales nuevas en ir.attachment."""
        from odoo.addons.cun_erp_asset_assignment.models.asset_mail_marker import (
            CUN_ASSET_MAIL_COPY_DESCRIPTION,
        )
        self.assertTrue(CUN_ASSET_MAIL_COPY_DESCRIPTION)
        attachment_model = self.env['ir.attachment']
        self.assertIn('description', attachment_model._fields)
        self.assertNotIn('cun_asset_mail_copy', attachment_model._fields)

    def test_public_signature_is_kept_separate_from_company_user(self):
        model = self.env['cun.asset.assignment']
        self.assertIn('delivery_employee_signed_via_portal', model._fields)
        self.assertIn('return_employee_signed_via_portal', model._fields)
        self.assertIn('portal_contact_email', model._fields)
        self.assertIn('portal_sign_invite', dict(self.env['mail.mail']._fields['cun_asset_event'].selection))

    def test_chatter_audit_escapes_user_content(self):
        """El motivo introducido por el usuario no se convierte en HTML ejecutable."""
        request = self._approved_request(self._product())
        msg = request._audit_note('Prueba de auditoría', [
            ('Motivo', '<script>alert(1)</script>'),
        ])
        self.assertIn('Prueba de auditoría', msg.body)
        self.assertNotIn('<script>', msg.body)
        self.assertIn('alert(1)', msg.body)

    def test_email_trace_uses_native_mail_queue(self):
        """Se extiende mail.mail, sin crear un historial paralelo ni SMTP de pruebas."""
        mail = self.env['mail.mail']
        self.assertIn('cun_asset_assignment_id', mail._fields)
        self.assertIn('cun_asset_event', mail._fields)
        events = dict(mail._fields['cun_asset_event'].selection)
        self.assertEqual(set(events), {
            'submitted', 'rejected', 'ready_to_sign', 'delivered',
            'return_requested', 'returned', 'portal_sign_invite', 'portal_signed_copy',
        })

    def test_immediate_mail_is_linked_before_native_dispatch(self):
        request = self._approved_request(self._product())
        self.employee_user.partner_id.email = 'requester-immediate@example.invalid'
        observed = []

        def dispatch(mails):
            observed.extend(mails.ids)
            for mail in mails:
                self.assertEqual(mail.cun_asset_assignment_id, request)
                self.assertEqual(mail.cun_asset_event, 'rejected')
                self.assertEqual(mail.state, 'outgoing')
                self.assertFalse(mail.auto_delete)

        with patch.object(type(self.env['mail.mail']), 'send_after_commit', dispatch):
            self.assertEqual(request._queue_notification('rejected', self.employee_user), 1)
        self.assertEqual(len(observed), 1)
        self.assertIn('envío inmediato', ' '.join(request.message_ids.mapped('body')))

    def test_immediate_dispatch_excludes_other_and_processed_mails(self):
        request = self._approved_request(self._product())
        other = self._approved_request(self._product())
        model = self.env['mail.mail'].sudo()
        def make(assignment, state='outgoing', event='submitted'):
            return model.create({
                'subject': 'Prueba aislada', 'body_html': '<p>Prueba</p>',
                'email_to': 'test@example.invalid', 'auto_delete': False,
                'cun_asset_assignment_id': assignment.id, 'cun_asset_event': event,
                'state': state,
            })
        valid = make(request)
        candidates = valid | make(other) | make(request, 'sent') | make(request, event=False)
        observed = []
        with patch.object(type(model), 'send_after_commit', lambda mails: observed.extend(mails.ids)):
            self.assertTrue(request._send_asset_mails_after_commit(candidates.ids))
            self.assertFalse(request._send_asset_mails_after_commit([]))
        self.assertEqual(observed, valid.ids)

    def test_reject_reason_is_traced_in_chatter(self):
        request = self._approved_request(self._product())
        with patch.object(type(self.env['mail.template']), 'send_mail', return_value=False):
            request.with_user(self.manager).action_reject(reason='Falta confirmar el equipo')
        bodies = ' '.join(request.message_ids.mapped('body'))
        self.assertIn('Falta confirmar el equipo', bodies)
        self.assertIn('Solicitud rechazada', bodies)

    def test_operational_buttons_have_no_step_numbers(self):
        """Los botones indican acciones, sin prefijos 1./2./3."""
        arch = self.env.ref('cun_erp_asset_assignment.view_cun_asset_assignment_form').arch_db
        from lxml import etree
        tree = etree.fromstring(arch.encode())
        for button in tree.xpath('//button'):
            label = button.get('string', '')
            self.assertNotRegex(label, r'^\d+\.\s', label)
        self.assertIn('string="Validar traslado en Inventario"', arch)
        self.assertIn('string="Continuar al acta"', arch)

    def test_notification_templates_use_assignment_without_static_recipients(self):
        """Seis eventos y destinatarios definidos al ejecutar, no en XML."""
        keys = ('submitted', 'rejected', 'ready_to_sign', 'delivered',
                'return_requested', 'returned')
        for key in keys:
            template = self.env.ref('cun_erp_asset_assignment.mail_template_cun_asset_%s' % key)
            self.assertEqual(template.model, 'cun.asset.assignment')
            self.assertFalse(template.email_to)
            self.assertEqual(template.email_layout_xmlid, 'mail.mail_notification_light')
            self.assertIn('email_secondary_color', template.body_html)
            self.assertIn('object.name', template.subject)

    def test_notify_warehouse_uses_only_configured_users(self):
        """Ni el administrador ni otro gestor reciben correo sin selección explícita."""
        second = new_test_user(
            self.env, login=self._value('second-manager'),
            groups='cun_erp_asset_assignment.group_cun_asset_manager',
            company_id=self.company.id, company_ids=[Command.set(self.company.ids)],
            email='second-warehouse@example.invalid',
        )
        self.employee_user.partner_id.email = 'requester-test@example.invalid'
        self.admin.partner_id.email = 'admin-test@example.invalid'
        config = self.location_config.with_user(self.admin)
        config.write({'notification_user_ids': [Command.set((self.manager | second).ids)]})
        request = self._approved_request(self._product())
        for event in ('submitted', 'return_requested'):
            with patch.object(type(self.env['mail.template']), 'send_mail', return_value=False) as sender:
                request._notify_warehouse(event)
                recipients = [kw['email_values']['email_to'] for args, kw in sender.call_args_list]
                self.assertCountEqual(recipients, [self.manager.email, second.email])
                self.assertTrue(all(kw['force_send'] is False for args, kw in sender.call_args_list))
                self.assertTrue(all(not kw['email_values']['email_cc'] for args, kw in sender.call_args_list))
        config.write({'notification_user_ids': [Command.link(self.admin.id)]})
        self.assertEqual(set(request._warehouse_notification_users().ids), set((self.manager | second | self.admin).ids))
        self.assertIn(self.admin.email, config.notification_email_summary)

    def test_notification_configuration_is_admin_only(self):
        config = self.location_config
        for user in (self.manager, self.employee_user):
            with self.assertRaises(AccessError):
                config.with_user(user).read(['notification_user_ids'])
            with self.assertRaises(AccessError):
                config.with_user(user).read(['notification_email_summary'])
            with self.assertRaises(AccessError):
                config.with_user(user).write({'notification_user_ids': [Command.clear()]})
            with self.assertRaises(AccessError):
                config.with_user(user).write({'active': False})
            with self.assertRaises(AccessError):
                config.with_user(user).action_set_default()
            with self.assertRaises(AccessError):
                config.with_user(user).action_ensure_custody_location()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            config.with_user(self.admin).write({'notification_user_ids': [Command.set(self.employee_user.ids)]})
        self.manager.partner_id.email = 'not-an-email'
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            config.with_user(self.admin).write({'notification_user_ids': [Command.set(self.manager.ids)]})

    def test_unconfigured_warehouse_blocks_submit_and_return(self):
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1.0, lot=lot)
        request = self.env['cun.asset.assignment'].with_user(self.manager).create({
            'requester_id': self.employee_user.id, 'company_id': self.company.id,
            'employee_id': self.employee.id, 'warehouse_id': self.warehouse.id,
            'reason': self._value('missing-recipient'),
            'line_ids': [Command.create({'product_id': product.id, 'quantity': 1.0, 'lot_id': lot.id})],
        })
        config = self.location_config.with_user(self.admin)
        config.write({'notification_user_ids': [Command.clear()]})
        with patch.object(type(self.env['mail.template']), 'send_mail', return_value=False) as sender:
            with self.assertRaisesRegex(UserError, 'responsables de correo válidos'):
                request.with_user(self.employee_user).action_submit()
            self.assertEqual(request.state, 'draft')
            sender.assert_not_called()
            config.write({'notification_user_ids': [Command.set(self.manager.ids)]})
            self.manager.partner_id.email = False
            with self.assertRaisesRegex(UserError, 'responsables de correo válidos'):
                request.with_user(self.employee_user).action_submit()
            self.assertEqual(request.state, 'draft')
            self.manager.partner_id.email = 'warehouse-restored@example.invalid'
            request.with_user(self.employee_user).action_submit()
            self.assertEqual(request.state, 'approved')
            self.assertEqual(sender.call_count, 1)
        request.sudo().write({'state': 'assigned', 'return_reason': 'employee_exit'})
        config.write({'notification_user_ids': [Command.clear()]})
        with self.assertRaisesRegex(UserError, 'responsables de correo válidos'):
            request.with_user(self.employee_user).action_request_return()
        self.assertEqual(request.state, 'assigned')

    def test_warehouse_recipients_deduplicate_and_revalidate_active_status(self):
        self.admin.partner_id.email = self.manager.email.upper()
        config = self.location_config.with_user(self.admin)
        config.write({'notification_user_ids': [Command.set((self.manager | self.admin).ids)]})
        request = self._approved_request(self._product())
        with patch.object(type(self.env['mail.template']), 'send_mail', return_value=False) as sender:
            request._notify_warehouse('submitted')
            self.assertEqual(sender.call_count, 1)
        self.manager.sudo().write({'active': False})
        self.assertEqual(request._warehouse_notification_users().ids, self.admin.ids)
        self.admin.partner_id.email = False
        self.assertFalse(request._warehouse_notification_users())

    def test_warehouse_recipients_are_isolated_and_archived_config_stays_disabled(self):
        request = self._approved_request(self._product())
        warehouse = self.env['stock.warehouse'].create({
            'name': self._value('other-mail-site'),
            'code': ('N%04d' % (abs(hash(self._value('other-code'))) % 10000))[:5],
            'company_id': self.company.id,
        })
        other = self.env['cun.asset.location.config'].sudo()._ensure_for_warehouse(warehouse)
        other.write({'notification_user_ids': [Command.set(self.admin.ids)]})
        self.assertEqual(request._warehouse_notification_users().ids, self.manager.ids)
        request.sudo().write({'warehouse_id': warehouse.id})
        self.assertEqual(request._warehouse_notification_users().ids, self.admin.ids)
        other.write({'active': False})
        self.assertFalse(request._warehouse_notification_users())
        self.assertEqual(self.env['cun.asset.location.config'].sudo()._ensure_for_warehouse(warehouse), other)
        self.assertFalse(other.active)

    def test_rejection_notifies_requester_with_reason(self):
        from unittest.mock import patch
        self.employee_user.partner_id.email = 'requester-test@example.invalid'
        product = self._product()
        request = self._approved_request(product)
        with patch.object(type(self.env['mail.template']), 'send_mail', return_value=False) as sender:
            request.with_user(self.manager).action_reject(reason='No se requiere el equipo')
            self.assertEqual(request.state, 'rejected')
            self.assertEqual(request.rejection_reason, 'No se requiere el equipo')
            addresses = [kw['email_values']['email_to'] for args, kw in sender.call_args_list]
            self.assertEqual(addresses, ['requester-test@example.invalid'])

    def test_no_cun_role_has_no_application_access(self):
        """An accountant without a CUN role must not acquire model access.

        Odoo's selector displays 'Sin acceso' for this case. The role is
        optional and its absence is enforced by both ACLs and the root menu.
        """
        privilege = self.env.ref('cun_erp_asset_assignment.privilege_cun_asset')
        self.assertEqual(privilege.placeholder, 'Sin acceso')
        root = self.env.ref('cun_erp_asset_assignment.menu_cun_asset_root')
        self.assertIn('group_ids', root._fields)  # ir.ui.menu de Odoo 19
        self.assertEqual(root.group_ids, self.env.ref('cun_erp_asset_assignment.group_cun_asset_user'))
        self.assertNotIn(self.env.ref('account.group_account_user'), root.group_ids)

        # All legacy ACLs are archived, not deleted (safe for module upgrades).
        inactive = self.env['ir.model.access'].sudo().search([
            ('model_id.model', 'like', 'cun.asset.'),
            ('active', '=', False),
        ])
        self.assertTrue(inactive)
        accountant = self.env.ref('account.group_account_user')
        legacy = [
            self.env.ref('cun_erp_asset_assignment.group_cun_asset_approver'),
            self.env.ref('cun_erp_asset_assignment.group_cun_asset_warehouse'),
        ]
        active = self.env['ir.model.access'].sudo().search([
            ('model_id.model', 'like', 'cun.asset.'), ('active', '=', True),
        ])
        self.assertTrue(all(a.group_id != accountant and a.group_id not in legacy for a in active))

    def test_odoo19_root_menu_group_field_is_correct(self):
        """La seguridad del menu usa group_ids, no el campo obsoleto groups_id."""
        from pathlib import Path
        from lxml import etree
        addon_root = Path(__file__).resolve().parents[1]
        doc = etree.parse(str(addon_root / 'views' / 'cun_asset_menus.xml'))
        group_fields = doc.xpath("//record[@id='menu_cun_asset_root']/field/@name")
        self.assertIn('group_ids', group_fields)
        self.assertNotIn('groups_id', group_fields)
        menu = self.env.ref('cun_erp_asset_assignment.menu_cun_asset_root')
        allowed = self.env.ref('cun_erp_asset_assignment.group_cun_asset_user')
        self.assertEqual(menu.group_ids, allowed)

    def test_legacy_groups_do_not_imply_app_access(self):
        """Old warehouse/approver memberships do not create a hidden role."""
        group_user = self.env.ref('cun_erp_asset_assignment.group_cun_asset_user')
        group_manager = self.env.ref('cun_erp_asset_assignment.group_cun_asset_manager')
        group_admin = self.env.ref('cun_erp_asset_assignment.group_cun_asset_admin')
        for xmlid in (
            'cun_erp_asset_assignment.group_cun_asset_warehouse',
            'cun_erp_asset_assignment.group_cun_asset_approver',
            'cun_erp_asset_assignment.group_cun_asset_accountant',
        ):
            old_group = self.env.ref(xmlid)
            self.assertFalse(old_group.privilege_id)
            self.assertNotIn(group_user, old_group.implied_ids)
        self.assertIn(group_user, group_manager.implied_ids)
        self.assertIn(group_manager, group_admin.implied_ids)

    def test_wizard_layout_has_no_colored_help_boxes(self):
        """Los formularios críticos no deben incorporar alertas en las rejillas."""
        for ref in (
            'cun_erp_asset_assignment.view_cun_asset_rejection_wizard_form',
            'cun_erp_asset_assignment.view_cun_asset_signature_wizard_form',
        ):
            arch = self.env.ref(ref).arch_db
            self.assertNotIn('alert alert-', arch)
        rejection = self.env.ref(
            'cun_erp_asset_assignment.view_cun_asset_rejection_wizard_form'
        ).arch_db
        self.assertIn('o_cun_rejection_body', rejection)
        self.assertIn('nolabel="1"', rejection)

    def test_rejection_wizard_requires_reason_and_records_it(self):
        """El gestor rechaza con motivo escrito en la ventana, no oculto."""
        product = self._product()
        request = self._approved_request(product)
        self.assertEqual(request.state, 'approved')
        action = request.with_user(self.manager).action_open_rejection_wizard()
        self.assertEqual(action['res_model'], 'cun.asset.rejection.wizard')
        wizard = self.env['cun.asset.rejection.wizard'].with_user(self.manager).create({
            'assignment_id': request.id,
            'reason': '  El colaborador ya cuenta con un equipo  ',
        })
        wizard.action_confirm()
        request.invalidate_recordset(['state', 'rejection_reason'])
        self.assertEqual(request.state, 'rejected')
        self.assertEqual(request.rejection_reason, 'El colaborador ya cuenta con un equipo')
        self.assertFalse(request.delivery_picking_id)

    def test_rejection_wizard_prevents_empty_reason(self):
        product = self._product()
        request = self._approved_request(product)
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_reject(reason='   ')
        self.assertEqual(request.state, 'approved')

    def test_rejection_requires_manager_role(self):
        product = self._product()
        request = self._approved_request(product)
        with self.assertRaises(AccessError):
            request.with_user(self.employee_user).action_open_rejection_wizard()
        self.assertEqual(request.state, 'approved')

    def test_rejection_not_permitted_after_preparation(self):
        product = self._product()
        request = self._approved_request(product)
        request.sudo().write({'state': 'preparing'})
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_reject(reason='No procede')
        self.assertEqual(request.state, 'preparing')

    def test_initial_import_line_fields_declared(self):
        """Evita repetir el ParseError de la vista de carga inicial."""
        Line = self.env['cun.asset.initial.import.line']
        expected = {'validation_status', 'validation_message', 'registry_id', 'assignment_id'}
        self.assertFalse(expected - set(Line._fields))
        selection = dict(Line._fields['validation_status'].selection)
        for value in ('pending', 'ok', 'warning', 'error', 'processed'):
            self.assertIn(value, selection)

    def test_transfer_validation_is_first_visible_step(self):
        """El CTA de Inventario debe preceder a confirmar la entrega."""
        arch = self.env.ref(
            'cun_erp_asset_assignment.view_cun_asset_assignment_form'
        ).arch_db
        first = arch.index('name="action_open_delivery_picking"')
        second = arch.index('name="action_confirm_delivery"')
        third = arch.index('name="action_preview_delivery_acta"')
        self.assertLess(first, second)
        self.assertLess(second, third)
        self.assertIn('delivery_transfer_done', arch)
        self.assertIn('not delivery_transfer_done', arch)
        self.assertIn('return_transfer_done', arch)

    def test_preview_pdf_access_only_after_confirmed_delivery(self):
        """La vista previa es un modal de Odoo y exige traslado validado."""
        product = self._product()
        self._add_stock(product, 1)
        request = self._approved_request(product)
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_preview_delivery_acta()
        request.with_user(self.manager).action_prepare_delivery()
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_preview_delivery_acta()
        self._validate_picking(request, request.delivery_picking_id)
        request.with_user(self.manager).action_confirm_delivery()
        action = request.with_user(self.manager).action_preview_delivery_acta()
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual(action['target'], 'new')
        self.assertEqual(action['res_model'], 'cun.asset.document.preview.wizard')
        self.assertIn('res_id', action)
        self.assertNotIn('url', action)

    def test_requester_can_view_and_sign_shared_delivery_and_return_without_stock_access(self):
        """Real warehouse transfers; both last signatures are made by a requester."""
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1, lot)
        destination = self.env['stock.location'].create({
            'name': self._value('shared-room'), 'usage': 'internal',
            'location_id': self.source.id, 'company_id': self.company.id,
        })
        request = self._shared_request(self._shared_environment(destination), product, lot)
        request.with_user(self.employee_user).action_submit()
        request.with_user(self.manager).action_prepare_delivery()
        self._validate_picking(request, request.delivery_picking_id)
        request.with_user(self.manager).action_confirm_delivery()
        self._accept_all_for_test(request)
        png = ('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8'
               '/x8AAwMCAO+a1XcAAAAASUVORK5CYII=')

        def assert_view_and_sign(record, phase):
            requester = record.with_user(self.employee_user)
            picking = record['%s_picking_id' % phase]
            self.assertTrue(picking)
            with self.assertRaises(AccessError):
                picking.with_user(self.employee_user).check_access('read')
            preview = getattr(requester, 'action_preview_%s_acta' % phase)()
            self.assertEqual(preview['res_model'], 'cun.asset.document.preview.wizard')
            # QWeb itself is mocked; evidence verification is NOT mocked.
            with patch.object(type(self.env['ir.actions.report']), '_render_qweb_pdf',
                              autospec=True, return_value=(b'%PDF-test', 'pdf')):
                self.assertEqual(requester._acta_pdf_bytes_for_inline_view(phase), b'%PDF-test')
            # Almacén firma primero; el solicitante debe poder cerrar el acta.
            for actor, role in ((self.manager, 'company'), (self.employee_user, 'employee')):
                action = getattr(record.with_user(actor), 'action_sign_%s_%s' % (phase, role))()
                wizard = self.env['cun.asset.signature.wizard'].with_user(actor).browse(action['res_id'])
                wizard.write({'signature': png, 'acceptance': True})
                with patch.object(CunAssetAssignment, '_store_acta_in_s3', autospec=True,
                                  return_value={
                                      '%s_s3_key' % phase: self._value('s3'),
                                      '%s_s3_bucket' % phase: 'test-bucket',
                                      '%s_pdf_sha256' % phase: 'test-hash',
                                  }), patch.object(CunAssetAssignment, '_send_signed_copy_to_employee', return_value=0):
                    wizard.action_confirm()
            self.assertEqual(record['%s_employee_signer_id' % phase], self.employee_user)
            self.assertEqual(record['%s_company_signer_id' % phase], self.manager)
            self.assertTrue(record['%s_s3_key' % phase])
            with self.assertRaises(AccessError):
                picking.with_user(self.employee_user).check_access('read')
            action = getattr(requester, 'action_open_%s_acta' % phase)()
            self.assertEqual(action['res_model'], 'cun.asset.document.preview.wizard')

        assert_view_and_sign(request, 'delivery')
        self.assertEqual(request.state, 'assigned')
        selection = self.env['cun.asset.return.select.wizard'].with_user(self.employee_user).create({
            'assignment_id': request.id, 'reason': 'equipment_change',
            'item_ids': [Command.create({'assignment_line_id': request.line_ids.id, 'selected': True})],
        })
        self.assertEqual(selection.action_confirm()['res_id'], request.id)
        child = request.line_ids.return_case_id
        child.with_user(self.manager).write({'return_condition': 'good'})
        child.with_user(self.manager).action_prepare_return()
        self._validate_picking(child, child.return_picking_id)
        child.with_user(self.manager).action_confirm_return()
        assert_view_and_sign(child, 'return')
        self.assertEqual(child.state, 'returned')
        self.assertEqual(request.state, 'returned')

    def test_acta_preview_does_not_elevate_unrelated_requester(self):
        request = self._approved_request(self._product())
        outsider = new_test_user(self.env, login=self._value('outsider'),
            groups='cun_erp_asset_assignment.group_cun_asset_user',
            company_id=self.company.id, company_ids=[Command.set(self.company.ids)])
        with patch.object(CunAssetAssignment, '_verify_delivery_evidence', autospec=True) as evidence:
            with self.assertRaises(AccessError):
                request.with_user(outsider).action_preview_delivery_acta()
            with self.assertRaises(AccessError):
                request.with_user(outsider)._acta_pdf_bytes_for_inline_view('delivery')
            with self.assertRaises(AccessError):
                request.with_user(outsider).action_sign_delivery_employee()
            evidence.assert_not_called()

    def test_signature_wizard_pdf_embedded_above_signature(self):
        """Visor diferido dentro del modal de firma, sin Base64 en el formulario."""
        arch = self.env.ref(
            'cun_erp_asset_assignment.view_cun_asset_signature_wizard_form'
        ).arch_db
        self.assertIn('name="preview_url" widget="cun_asset_pdf"', arch)
        self.assertLess(arch.index('name="preview_url"'), arch.index('name="signature"'))
        self.assertLess(arch.index('name="signature"'), arch.index('name="acceptance"'))
        self.assertNotIn('target="_blank"', arch)
        self.assertNotIn('preview_link', arch)
        self.assertNotIn('alert alert-', arch)
        product = self._product()
        self._add_stock(product, 1)
        request = self._approved_request(product)
        request.with_user(self.manager).action_prepare_delivery()
        self._validate_picking(request, request.delivery_picking_id)
        request.with_user(self.manager).action_confirm_delivery()
        self._accept_all_for_test(request)
        action = request.with_user(self.manager).action_sign_delivery_company()
        self.assertEqual(action['target'], 'new')
        self.assertIn('res_id', action)
        wizard = self.env['cun.asset.signature.wizard'].browse(action['res_id'])
        self.assertEqual(wizard.assignment_id, request)
        self.assertEqual(wizard.phase, 'delivery')
        with patch.object(type(request), '_acta_pdf_bytes_for_inline_view',
                          autospec=True, return_value=b'%PDF-mock') as render_pdf:
            wizard.invalidate_recordset(['preview_pdf'])
            self.assertIn('/cun/activos/acta/', wizard.preview_url)
            render_pdf.assert_not_called()
            self.assertTrue(base64.b64decode(wizard.preview_pdf).startswith(b'%PDF'))

    def test_signature_wizard_checkboxes_have_visible_labels(self):
        """El usuario ve claramente qué acepta y cuándo hace falta testigo."""
        arch = self.env.ref(
            'cun_erp_asset_assignment.view_cun_asset_signature_wizard_form'
        ).arch_db
        for label in ('Lea el acta', 'Firme aquí', 'Confirme la revisión'):
            self.assertIn(label, arch)
        self.assertIn('for="acceptance"', arch)
        self.assertIn('for="witnessed_presence"', arch)
        self.assertIn('invisible="not requires_witness"', arch)
        self.assertNotIn('alert alert-', arch)
        self.assertIn('Confirmar y guardar firma', arch)
        field = self.env['cun.asset.signature.wizard']._fields['requires_witness']
        self.assertFalse(field.store)

    def test_signed_acta_uses_s3_inside_odoo(self):
        """Actas finales se consultan desde S3 sin nueva pestaña ni copias persistidas."""
        product = self._product()
        self._add_stock(product, 1)
        request = self._approved_request(product)
        self._deliver(request)
        action = request.with_user(self.manager).action_open_delivery_acta()
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual(action['target'], 'new')
        self.assertNotIn('url', action)
        wizard = self.env['cun.asset.document.preview.wizard'].browse(action['res_id'])
        self.assertTrue(wizard.final_document)
        self.assertEqual(wizard.assignment_id, request)
        with patch.object(type(request), '_acta_pdf_bytes_for_inline_view',
                          autospec=True, return_value=b'%PDF-mock') as render_pdf:
            wizard.invalidate_recordset(['preview_pdf'])
            self.assertIn('/cun/activos/acta/', wizard.preview_url)
            render_pdf.assert_not_called()
            self.assertTrue(base64.b64decode(wizard.preview_pdf).startswith(b'%PDF'))

    def test_accounting_navigation_and_roles(self):
        """Tres roles CUN visibles; Contabilidad conserva su gestión nativa."""
        menus = self.env.ref('cun_erp_asset_assignment.menu_cun_asset_new')
        self.assertEqual(menus.name, 'Crear solicitud')
        self.assertEqual(menus.action.res_model, 'cun.asset.assignment')
        requester = self.env.ref('cun_erp_asset_assignment.group_cun_asset_user')
        manager = self.env.ref('cun_erp_asset_assignment.group_cun_asset_manager')
        admin = self.env.ref('cun_erp_asset_assignment.group_cun_asset_admin')
        self.assertEqual(requester.privilege_id, manager.privilege_id)
        self.assertEqual(requester.privilege_id, admin.privilege_id)
        for legacy in ('group_cun_asset_accountant', 'group_cun_asset_warehouse',
                       'group_cun_asset_approver'):
            self.assertFalse(self.env.ref('cun_erp_asset_assignment.' + legacy).privilege_id)
        accounting_menu = self.env.ref('cun_erp_asset_assignment.menu_cun_asset_account_assets')
        self.assertFalse(accounting_menu.active)
        self.assertIn('account_asset_id', self.env['cun.asset.registry']._fields)
        self.assertIn('registry_id', self.env['cun.asset.account.link.wizard']._fields)

    def setUp(self):
        super().setUp()
        self.company = self.env.company
        self._counter = 0
        self.manager = new_test_user(
            self.env,
            login=self._value('manager'),
            groups='cun_erp_asset_assignment.group_cun_asset_manager',
            company_id=self.company.id,
            company_ids=[(6, 0, self.company.ids)],
        )
        self.manager.partner_id.email = 'warehouse-test@example.invalid'
        self.admin = new_test_user(
            self.env, login=self._value('asset-admin'),
            groups='cun_erp_asset_assignment.group_cun_asset_admin',
            company_id=self.company.id, company_ids=[Command.set(self.company.ids)],
            email='asset-admin@example.invalid',
        )
        self.employee_user = new_test_user(
            self.env,
            login=self._value('employee'),
            groups='cun_erp_asset_assignment.group_cun_asset_user',
            company_id=self.company.id,
            company_ids=[(6, 0, self.company.ids)],
        )
        self.employee = self.env['hr.employee'].create({
            'name': self._value('employee-record'),
            'user_id': self.employee_user.id,
            'company_id': self.company.id,
        })
        self.warehouse = self.env['stock.warehouse'].search([
            ('company_id', '=', self.company.id),
        ], limit=1)
        if not self.warehouse:
            self.warehouse = self.env['stock.warehouse'].create({
                'name': self._value('warehouse'),
                'code': ('T%04d' % (abs(hash(self.id())) % 10000))[:5],
                'company_id': self.company.id,
            })
        self.source = self.warehouse.lot_stock_id
        self.custody = self.env['stock.location'].create({
            'name': self._value('custody-location'),
            'location_id': self.warehouse.view_location_id.id,
            'usage': 'internal',
            'company_id': self.company.id,
        })
        self.location_config = self.env['cun.asset.location.config'].search([
            ('company_id', '=', self.company.id),
            ('warehouse_id', '=', self.warehouse.id),
        ], limit=1)
        if self.location_config:
            self.location_config.sudo().write({
                'source_location_id': self.source.id,
                'custody_location_id': self.custody.id,
                'active': True,
            })
        else:
            self.location_config = self.env['cun.asset.location.config'].create({
                'company_id': self.company.id,
                'warehouse_id': self.warehouse.id,
                'source_location_id': self.source.id,
                'custody_location_id': self.custody.id,
            })
        self.location_config.with_user(self.admin).write({'notification_user_ids': [Command.set(self.manager.ids)]})
        self.location_config.with_user(self.admin).action_set_default()

    def _value(self, suffix):
        self._counter += 1
        return '%s-%s-%s' % (self.id(), suffix, self._counter)

    def _product(self, tracking='none'):
        template = self.env['product.template'].create({
            'name': self._value(tracking),
            'is_storable': True,
            'tracking': tracking,
            'cun_custody_eligible': True,
        })
        return template.product_variant_id

    def _lot(self, product):
        return self.env['stock.lot'].create({
            'name': self._value('lot'),
            'product_id': product.id,
            'company_id': self.company.id,
        })

    def _add_stock(self, product, quantity, lot=None, location=None):
        self.env['stock.quant'].sudo()._update_available_quantity(
            product,
            location or self.source,
            quantity,
            lot_id=lot,
        )

    def _approved_request(self, product, quantity=1.0, lot=None):
        request = self.env['cun.asset.assignment'].with_user(self.manager).create({
            'requester_id': self.employee_user.id,
            'company_id': self.company.id,
            'employee_id': self.employee.id,
            'warehouse_id': self.warehouse.id,
            'reason': self._value('reason'),
            'line_ids': [(0, 0, {
                'product_id': product.id,
                'quantity': quantity,
                'lot_id': lot.id if lot else False,
            })],
        })
        # El flujo actual exige serie única para solicitudes nuevas. La suite
        # conserva pruebas de operaciones históricas de bienes sin seguimiento:
        # en esos casos simulamos un expediente ya aprobado antes del cambio.
        if product.tracking == 'serial' and lot:
            request.with_user(self.employee_user).action_submit()
        else:
            # Compatibilidad de casos históricos donde no se seleccionaba serie
            # antes de preparar: el nuevo flujo exige serie al enviar.
            request.sudo().write({'state': 'approved'})
        self.assertEqual(request.state, 'approved')
        return request

    def _validate_picking(self, request, picking):
        picking = picking.sudo()
        for move in picking.move_ids:
            request_line = request.line_ids.filtered(
                lambda item: item.product_id == move.product_id
            )[:1]
            values = {'quantity': move.product_uom_qty}
            if request_line.lot_id:
                values['lot_id'] = request_line.lot_id.id
            move_lines = move.move_line_ids
            if move_lines:
                move_lines[:1].write(values)
            else:
                self.env['stock.move.line'].sudo().create({
                    **values,
                    'move_id': move.id,
                    'picking_id': picking.id,
                    'product_id': move.product_id.id,
                    'product_uom_id': move.product_uom.id,
                    'location_id': picking.location_id.id,
                    'location_dest_id': picking.location_dest_id.id,
                })
        picking.button_validate()
        self.assertEqual(picking.state, 'done')

    def _accept_all_for_test(self, request):
        if not request.receipt_decided and not request.delivery_employee_signature:
            request.sudo()._record_receipt({line.id:'accepted' for line in request.line_ids}, '', 'Prueba ORM', self.employee_user.id)

    def _finish_signatures(self, request, phase):
        if phase == 'delivery':
            self._accept_all_for_test(request)
        signature = base64.b64encode(self._value('signature').encode())
        values = ({
            'delivery_company_signature': signature,
            'delivery_employee_signature': signature,
        } if phase == 'delivery' else {
            'return_company_signature': signature,
            'return_employee_signature': signature,
        })
        request.sudo().write(values)
        s3_values = {
            '%s_s3_key' % phase: self._value('s3-key'),
            '%s_s3_bucket' % phase: self._value('s3-bucket'),
            '%s_pdf_sha256' % phase: self._value('sha'),
        }
        with patch.object(
            CunAssetAssignment, '_store_acta_in_s3', autospec=True,
            return_value=s3_values,
        ):
            request.sudo()._finish_signature(phase)

    def _deliver(self, request):
        request.with_user(self.manager).action_prepare_delivery()
        self._validate_picking(request, request.delivery_picking_id)
        request.with_user(self.manager).action_confirm_delivery()
        self._finish_signatures(request, 'delivery')
        self.assertEqual(request.state, 'assigned')

    def _return(self, request):
        request.sudo().write({'return_reason': 'equipment_change', 'return_condition': 'good'})
        request.with_user(self.employee_user).action_request_return()
        request.with_user(self.manager).action_prepare_return()
        self._validate_picking(request, request.return_picking_id)
        request.with_user(self.manager).action_confirm_return()
        self._finish_signatures(request, 'return')
        self.assertEqual(request.state, 'returned')

    def _purchase_receipt(self, product, lot, cun=False):
        partner = self.env['res.partner'].create({'name': self._value('partner')})
        order = self.env['purchase.order'].sudo().create({
            'partner_id': partner.id,
            'company_id': self.company.id,
        })
        order_line = self.env['purchase.order.line'].sudo().create({
            'order_id': order.id,
            'name': self._value('purchase-line'),
            'product_id': product.id,
            'product_qty': 1.0,
            'product_uom_id': product.uom_id.id,
            'price_unit': 1.0,
            'date_planned': fields.Datetime.now(),
        })
        if cun:
            category = self.env['approval.category'].sudo().create({
                'name': self._value('approval-category'),
                'company_id': self.company.id,
            })
            requisition = self.env['approval.request'].sudo().create({
                'name': self._value('requisition'),
                'category_id': category.id,
            })
            order.sudo().write({
                'cun_requisition_id': requisition.id,
                'currency_id': self.env.ref('base.COP').id,
                'state': 'purchase',
                'cun_po_sent_at': fields.Datetime.now(),
            })
        picking = self.env['stock.picking'].sudo().create({
            'picking_type_id': self.warehouse.in_type_id.id,
            'location_id': self.env.ref('stock.stock_location_suppliers').id,
            'location_dest_id': self.source.id,
            'company_id': self.company.id,
            'origin': order.name,
        })
        move = self.env['stock.move'].sudo().create({
            'product_id': product.id,
            'product_uom_qty': 1.0,
            'product_uom': product.uom_id.id,
            'location_id': picking.location_id.id,
            'location_dest_id': picking.location_dest_id.id,
            'picking_id': picking.id,
            'company_id': self.company.id,
            'purchase_line_id': order_line.id,
        })
        picking.action_confirm()
        move.move_line_ids.unlink()
        self.env['stock.move.line'].sudo().create({
            'move_id': move.id,
            'picking_id': picking.id,
            'product_id': product.id,
            'product_uom_id': product.uom_id.id,
            'quantity': 1.0,
            'picked': True,
            'lot_id': lot.id,
            'location_id': picking.location_id.id,
            'location_dest_id': picking.location_dest_id.id,
        })
        if cun:
            picking.sudo().write({
                'cun_central_receiver_signature': base64.b64encode(
                    self._value('receipt-signature').encode()
                ),
                'cun_central_receiver_user_id': self.env.user.id,
                'cun_central_received_at': fields.Datetime.now(),
            })
        picking.button_validate()
        self.assertEqual(picking.state, 'done')
        return order

    def _initial_batch(self, product, load_case, quantity=1.0, lot_name=False):
        batch = self.env['cun.asset.initial.import'].with_user(self.manager).create({
            'company_id': self.company.id,
            'location_config_id': self.location_config.id,
            'counting_date': fields.Date.context_today(self.env.user),
        })
        values = {
            'import_id': batch.id,
            'source_reference': self._value('source-reference'),
            'load_case': load_case,
            'product_id': product.id,
            'quantity': quantity,
            'serial_number': lot_name or False,
            'location_id': self.source.id if load_case == 'available' else self.custody.id,
            'physical_state': 'good',
        }
        if load_case == 'assigned':
            values.update({
                'employee_id': self.employee.id,
                'custody_start': fields.Date.context_today(self.env.user),
            })
        self.env['cun.asset.initial.import.line'].with_user(self.manager).create(values)
        batch.action_validate()
        self.assertEqual(batch.state, 'validated')
        return batch

    def test_product_selector_only_offers_serialized_available_products(self):
        """El formulario no propone lotes compartidos ni bienes sin serie única."""
        from lxml import etree
        view = self.env.ref('cun_erp_asset_assignment.view_cun_asset_assignment_form')
        arch = etree.fromstring(view.arch_db.encode())
        product_fields = arch.xpath('//field[@name="line_ids"]//field[@name="product_id"]')
        self.assertEqual(len(product_fields), 1)
        domain = product_fields[0].get('domain', '')
        self.assertIn("('tracking', '=', 'serial')", domain)
        self.assertIn('parent.available_product_ids', domain)
        self.assertNotIn("'no_open': True", product_fields[0].get('options', ''))
        self.assertTrue(arch.xpath('//field[@name="line_ids"]//button[@name="action_open_product"]'))

    def test_onchange_product_autofills_its_available_serial(self):
        """Cambiar de portátil Dell a HP no deja la serie vieja ni campo vacío."""
        dell = self._product('serial')
        hp = self._product('serial')
        dell_serial = self._lot(dell)
        hp_serial = self._lot(hp)
        self._add_stock(dell, 1, lot=dell_serial)
        self._add_stock(hp, 1, lot=hp_serial)
        assignment = self.env['cun.asset.assignment'].create({
            'employee_id': self.employee.id, 'company_id': self.company.id,
            'warehouse_id': self.warehouse.id,
            'source_location_id': self.source.id,
            'reason': 'Prueba de series al cambiar de variante',
        })
        line = self.env['cun.asset.assignment.line'].new({
            'assignment_id': assignment.id,
            'product_id': dell.id,
            'quantity': 1,
        })
        line._onchange_product_id_select_serial()
        self.assertEqual(line.lot_id, dell_serial)
        line.product_id = hp
        line._onchange_product_id_select_serial()
        self.assertEqual(line.lot_id, hp_serial)
        self.assertEqual(line.quantity, 1.0)

    def test_line_creation_autofills_unique_serials_without_duplicates(self):
        """Al añadir dos líneas del mismo portátil asigna dos series diferentes."""
        product = self._product('serial')
        first = self._lot(product)
        second = self._lot(product)
        self._add_stock(product, 1, lot=first)
        self._add_stock(product, 1, lot=second)
        assignment = self.env['cun.asset.assignment'].create({
            'employee_id': self.employee.id,
            'company_id': self.company.id, 'warehouse_id': self.warehouse.id,
            'source_location_id': self.source.id,
            'reason': 'Prueba dos portátiles',
        })
        lines = self.env['cun.asset.assignment.line'].create([
            {'assignment_id': assignment.id, 'product_id': product.id, 'quantity': 1},
            {'assignment_id': assignment.id, 'product_id': product.id, 'quantity': 1},
        ])
        self.assertEqual(len(lines), 2)
        self.assertEqual(set(lines.mapped('lot_id').ids), {first.id, second.id})
        self.assertEqual(set(lines.mapped('quantity')), {1.0})
        # El botón nativo abre el registro real de product.product.
        with self.assertRaises(AccessError):
            lines[0].with_user(self.manager).action_open_product()
        action = lines[0].with_user(self.admin).action_open_product()
        self.assertEqual(action['res_model'], 'product.product')
        self.assertEqual(action['res_id'], product.id)
        self.assertEqual(action['view_mode'], 'form')

    def test_changing_saved_line_product_renews_serial(self):
        """El ORM tampoco conserva el serial de otro producto al editar una línea."""
        dell = self._product('serial')
        hp = self._product('serial')
        dell_serial = self._lot(dell)
        hp_serial = self._lot(hp)
        self._add_stock(dell, 1, lot=dell_serial)
        self._add_stock(hp, 1, lot=hp_serial)
        assignment = self.env['cun.asset.assignment'].create({
            'employee_id': self.employee.id, 'company_id': self.company.id,
            'warehouse_id': self.warehouse.id, 'source_location_id': self.source.id,
            'reason': 'Cambio de producto guardado',
        })
        line = self.env['cun.asset.assignment.line'].create({
            'assignment_id': assignment.id, 'product_id': dell.id, 'quantity': 1,
        })
        self.assertEqual(line.lot_id, dell_serial)
        line.write({'product_id': hp.id})
        self.assertEqual(line.lot_id, hp_serial)

    def test_hr_requests_for_another_employee_without_purchase(self):
        product = self._product('serial')
        # La marca heredada del producto NO debe bloquear la solicitud.
        product.product_tmpl_id.cun_custody_eligible = False
        hr_user = new_test_user(
            self.env,
            login=self._value('hr-user'),
            groups='cun_erp_asset_assignment.group_cun_asset_user,hr.group_hr_user',
            company_id=self.company.id,
            company_ids=[(6, 0, self.company.ids)],
        )
        request = self.env['cun.asset.assignment'].with_user(hr_user).create({
            'requester_id': hr_user.id,
            'employee_id': self.employee.id,
            'company_id': self.company.id,
            'warehouse_id': self.warehouse.id,
            'reason': self._value('new-worker-equipment'),
            'line_ids': [(0, 0, {'product_id': product.id, 'quantity': 1.0})],
        })
        request.with_user(hr_user).action_submit()
        self.assertEqual(request.state, 'approved')
        self.assertEqual(request.employee_id, self.employee)
        self.assertNotEqual(request.requester_id, request.employee_id.user_id)
        self.assertFalse(request.line_ids.purchase_order_id)

    def test_warehouse_technical_location_automatic_and_idempotent(self):
        config = self.env['cun.asset.location.config'].sudo()._ensure_for_warehouse(self.warehouse)
        repeated = self.env['cun.asset.location.config'].sudo()._ensure_for_warehouse(self.warehouse)
        self.assertEqual(config, repeated)
        self.assertNotEqual(config.source_location_id, config.custody_location_id)
        self.assertNotIn(str(config.source_location_id.id),
                         (config.custody_location_id.parent_path or '').split('/'))

    def test_return_reason_is_required(self):
        product = self._product()
        self._add_stock(product, 1.0)
        request = self._approved_request(product)
        self._deliver(request)
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_request_return()
        request.sudo().write({'return_reason': 'employee_exit'})
        request.with_user(self.manager).action_request_return()
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_prepare_return()

    def test_product_without_cun_purchase_can_be_approved(self):
        product = self._product('serial')
        request = self._approved_request(product)
        self.assertEqual(request.state, 'approved')
        self.assertFalse(request.line_ids.purchase_order_id)

    def test_cun_purchase_is_traced_without_invoice_requirement(self):
        product = self._product('serial')
        lot = self._lot(product)
        order = self._purchase_receipt(product, lot, cun=True)
        request = self._approved_request(product, lot=lot)
        self.assertEqual(request.line_ids._find_purchase_origin(), order)
        self.assertTrue(order.cun_requisition_id)
        self.assertFalse(order.invoice_ids)

    def test_standard_purchase_is_traced(self):
        product = self._product('serial')
        lot = self._lot(product)
        order = self._purchase_receipt(product, lot, cun=False)
        request = self._approved_request(product, lot=lot)
        self.assertEqual(request.line_ids._find_purchase_origin(), order)
        self.assertFalse(order.cun_requisition_id)

    def test_initial_asset_without_invoice(self):
        product = self._product()
        self._add_stock(product, 2.0)
        batch = self._initial_batch(product, 'available', quantity=2.0)
        batch.action_confirm()
        registry = batch.line_ids.registry_id
        self.assertEqual(batch.state, 'done')
        self.assertEqual(registry.custody_state, 'available')
        self.assertEqual(self.env['stock.quant']._get_available_quantity(
            product, self.source, strict=False), 2.0)
        self.assertFalse(registry.purchase_order_id)
        self.assertFalse(registry.sudo().account_asset_id)

    def test_partial_delivery_splits_initial_registry_without_duplicate_assets(self):
        product = self._product()
        self._add_stock(product, 10.0)
        batch = self._initial_batch(product, 'available', quantity=10.0)
        batch.action_confirm()
        original_registry = batch.line_ids.registry_id
        self.assertEqual(original_registry.quantity, 10.0)
        request = self._approved_request(product, quantity=1.0)
        self._deliver(request)
        original_registry.invalidate_recordset(['quantity'])
        self.assertEqual(original_registry.quantity, 9.0)
        self.assertEqual(request.line_ids.registry_id.quantity, 1.0)
        self.assertEqual(request.line_ids.registry_id.origin_registry_id, original_registry)
        self.assertEqual(self.env['stock.quant']._get_available_quantity(
            product, self.source, strict=False), 9.0)

    def test_available_import_does_not_create_inventory(self):
        product = self._product()
        batch = self.env['cun.asset.initial.import'].with_user(self.manager).create({
            'company_id': self.company.id,
            'location_config_id': self.location_config.id,
        })
        self.env['cun.asset.initial.import.line'].with_user(self.manager).create({
            'import_id': batch.id,
            'source_reference': self._value('no-stock'),
            'load_case': 'available', 'product_id': product.id,
            'quantity': 1.0, 'location_id': self.source.id,
        })
        batch.with_user(self.manager).action_validate()
        self.assertEqual(batch.state, 'error')
        with self.assertRaises(UserError):
            batch.with_user(self.manager).action_confirm()
        self.assertEqual(self.env['stock.quant']._get_available_quantity(
            product, self.source, strict=False), 0.0)

    def test_lot_allows_multiple_patrimonial_records(self):
        product = self._product('lot')
        lot = self._lot(product)
        vals = {
            'company_id': self.company.id, 'product_id': product.id,
            'lot_id': lot.id, 'quantity': 1.0, 'location_id': self.source.id,
        }
        registry = self.env['cun.asset.registry'].create(vals)
        other = self.env['cun.asset.registry'].create(vals)
        self.assertNotEqual(registry.id, other.id)

    def test_initial_assigned_asset_has_no_fake_delivery(self):
        product = self._product('serial')
        batch = self._initial_batch(
            product, 'assigned', lot_name=self._value('historic-serial')
        )
        batch.action_confirm()
        assignment = batch.line_ids.assignment_id
        self.assertEqual(assignment.state, 'assigned')
        self.assertTrue(assignment.initial_load)
        self.assertFalse(assignment.delivery_picking_id)
        self.assertFalse(assignment.delivery_s3_key)

    def test_preparing_delivery_creates_native_odoo19_stock_move(self):
        """Evita el RPC_ERROR por enviar `name` al modelo stock.move de Odoo 19."""
        product = self._product()
        self._add_stock(product, 1.0)
        request = self._approved_request(product)
        request.with_user(self.manager).action_prepare_delivery()
        picking = request.delivery_picking_id
        self.assertTrue(picking)
        self.assertEqual(request.state, 'preparing')
        self.assertEqual(len(picking.move_ids), 1)
        move = picking.move_ids
        self.assertEqual(move.product_id, product)
        self.assertEqual(move.product_uom_qty, 1.0)
        self.assertEqual(move.product_uom, product.uom_id)
        self.assertEqual(move.location_id, request.source_location_id)
        self.assertEqual(move.location_dest_id, request.custody_location_id)
        self.assertEqual(picking.origin, '%s / entrega' % request.name)

    def test_untracked_product_quantity_is_controlled(self):
        product = self._product()
        self._add_stock(product, 3.0)
        request = self._approved_request(product, quantity=3.0)
        request.with_user(self.manager).action_prepare_delivery()
        self.assertEqual(request.delivery_picking_id.move_ids.product_uom_qty, 3.0)

    def test_serial_product_requires_one_unit(self):
        product = self._product('serial')
        with self.assertRaises(ValidationError):
            self.env['cun.asset.assignment'].with_user(self.manager).create({
                'requester_id': self.employee_user.id,
                'company_id': self.company.id,
                'reason': self._value('serial-validation'),
                'line_ids': [(0, 0, {'product_id': product.id, 'quantity': 2.0})],
            })

    def test_serial_is_selected_from_odoo_reservation(self):
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1.0, lot=lot)
        request = self._approved_request(product)
        self.assertFalse(request.line_ids.lot_id)
        request.with_user(self.manager).action_prepare_delivery()
        self.assertEqual(request.state, 'preparing')
        self.assertEqual(request.line_ids.lot_id, lot)
        self.assertEqual(request.delivery_picking_id.move_line_ids.lot_id, lot)

    def test_lot_is_selected_from_odoo_reservation(self):
        product = self._product('lot')
        lot = self._lot(product)
        self._add_stock(product, 3.0, lot=lot)
        request = self._approved_request(product, quantity=2.0)
        request.with_user(self.manager).action_prepare_delivery()
        self.assertEqual(request.line_ids.lot_id, lot)
        self.assertEqual(request.line_ids.quantity, 2.0)

    def test_reservation_from_multiple_lots_is_split_automatically(self):
        product = self._product('lot')
        first_lot = self._lot(product)
        second_lot = self._lot(product)
        self._add_stock(product, 1.0, lot=first_lot)
        self._add_stock(product, 1.0, lot=second_lot)
        request = self._approved_request(product, quantity=2.0)
        request.with_user(self.manager).action_prepare_delivery()
        self.assertEqual(len(request.line_ids), 2)
        self.assertEqual(set(request.line_ids.mapped('lot_id').ids),
                         {first_lot.id, second_lot.id})
        self.assertEqual(sum(request.line_ids.mapped('quantity')), 2.0)

    def test_product_without_stock_cannot_be_prepared(self):
        product = self._product()
        request = self._approved_request(product)
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_prepare_delivery()

    def test_delivery_and_return(self):
        product = self._product()
        self._add_stock(product, 1.0)
        request = self._approved_request(product)
        self._deliver(request)
        self._return(request)
        self.assertTrue(request.return_picking_id)
        self.assertTrue(request.returned_at)

    def test_signatures_close_acta_with_s3_metadata(self):
        product = self._product()
        self._add_stock(product, 1.0)
        request = self._approved_request(product)
        self._deliver(request)
        self.assertTrue(request.delivery_s3_key)
        self.assertTrue(request.delivery_pdf_sha256)

    def test_delivery_links_employee_and_maintenance(self):
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1.0, lot=lot)
        request = self._approved_request(product, lot=lot)
        self._deliver(request)
        equipment = request.line_ids.equipment_id
        self.assertEqual(equipment.employee_id, self.employee)
        self.assertEqual(equipment.cun_custody_lot_id, lot)
        self.assertEqual(self.employee.equipment_ids & equipment, equipment)

    def test_returned_serial_can_be_reassigned(self):
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1.0, lot=lot)
        first = self._approved_request(product, lot=lot)
        self._deliver(first)
        self._return(first)
        second = self._approved_request(product, lot=lot)
        self._deliver(second)
        self.assertEqual(second.state, 'assigned')
        self.assertEqual(second.line_ids.registry_id.custody_state, 'assigned')

    def test_returned_untracked_asset_reuses_maintenance_equipment(self):
        product = self._product()
        self._add_stock(product, 1.0)
        first = self._approved_request(product)
        self._deliver(first)
        equipment = first.line_ids.equipment_id
        registry = first.line_ids.registry_id
        self._return(first)
        second = self._approved_request(product)
        self._deliver(second)
        self.assertEqual(second.line_ids.registry_id, registry)
        self.assertEqual(second.line_ids.equipment_id, equipment)

    def test_historical_assignment_does_not_fabricate_return_picking(self):
        product = self._product('serial')
        batch = self._initial_batch(product, 'assigned',
                                    lot_name=self._value('history-return'))
        batch.action_confirm()
        assignment = batch.line_ids.assignment_id
        assignment.sudo().write({'return_reason': 'employee_exit', 'return_condition': 'good'})
        assignment.with_user(self.manager).action_request_return()
        assignment.with_user(self.manager).action_prepare_return()
        self.assertEqual(assignment.state, 'return_signature')
        self.assertFalse(assignment.return_picking_id)

    def test_safe_draft_deletion(self):
        request = self.env['cun.asset.assignment'].with_user(self.manager).create({
            'requester_id': self.employee_user.id,
            'company_id': self.company.id,
            'reason': self._value('discarded-draft'),
        })
        request_id = request.id
        request.unlink()
        self.assertFalse(self.env['cun.asset.assignment'].browse(request_id).exists())
        protected = self.env['cun.asset.assignment'].sudo().create({
            'requester_id': self.employee_user.id,
            'company_id': self.company.id,
            'reason': self._value('protected-record'),
        })
        protected.sudo().write({'state': 'approved'})
        with self.assertRaises(UserError):
            protected.sudo().unlink()

    def test_location_creation_is_idempotent(self):
        warehouse = self.env['stock.warehouse'].create({
            'name': self._value('secondary-warehouse'),
            'code': ('I%04d' % (abs(hash(self._value('code'))) % 10000))[:5],
            'company_id': self.company.id,
        })
        config = self.env['cun.asset.location.config'].with_user(self.admin).create({
            'company_id': self.company.id,
            'warehouse_id': warehouse.id,
            'source_location_id': warehouse.lot_stock_id.id,
            'custody_location_name': self._value('managed-location'),
        })
        config.action_ensure_custody_location()
        location = config.custody_location_id
        config.action_ensure_custody_location()
        self.assertEqual(config.custody_location_id, location)
        self.assertEqual(location.location_id, warehouse.view_location_id)
        self.assertNotIn(str(location.id), (warehouse.lot_stock_id.parent_path or '').split('/'))
        self.assertEqual(self.env['stock.location'].search_count([('id', '=', location.id)]), 1)

    def test_new_requests_require_unique_serial(self):
        """La política nueva no admite un activo sin identidad individual."""
        for tracking in ('none', 'lot'):
            product = self._product(tracking)
            request = self.env['cun.asset.assignment'].with_user(self.manager).create({
                'requester_id': self.employee_user.id,
                'company_id': self.company.id,
                'employee_id': self.employee.id,
                'warehouse_id': self.warehouse.id,
                'reason': self._value('serial-required'),
                'line_ids': [(0, 0, {'product_id': product.id, 'quantity': 1.0})],
            })
            with self.assertRaises(UserError):
                request.with_user(self.employee_user).action_submit()
            self.assertEqual(request.state, 'draft')

    def test_available_choices_follow_site_and_stock_location(self):
        """La pantalla solo ofrece unidades realmente disponibles en su sede."""
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1.0, lot=lot)
        request = self.env['cun.asset.assignment'].with_user(self.manager).create({
            'requester_id': self.employee_user.id, 'company_id': self.company.id,
            'warehouse_id': self.warehouse.id, 'source_location_id': self.source.id,
            'reason': self._value('selected-warehouse'),
        })
        self.assertIn(product, request.available_product_ids)
        self.assertIn(lot, request.available_lot_ids)
        self.assertIn(self.source, request.available_location_ids)
        self.assertEqual(request._validate_origin(), self.source)
        self.assertTrue(request._available_quants().filtered(lambda q: q.lot_id == lot))

    def test_new_request_requires_available_serial_and_preserves_selection(self):
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1.0, lot=lot)
        request = self.env['cun.asset.assignment'].with_user(self.manager).create({
            'requester_id': self.employee_user.id, 'company_id': self.company.id,
            'warehouse_id': self.warehouse.id, 'source_location_id': self.source.id,
            'employee_id': self.employee.id,
            'reason': self._value('selected-serial'),
            'line_ids': [(0, 0, {'product_id': product.id, 'quantity': 1.0, 'lot_id': lot.id})],
        })
        request.with_user(self.employee_user).action_submit()
        request.with_user(self.manager).action_prepare_delivery()
        self.assertEqual(request.line_ids.lot_id, lot)
        self.assertEqual(request.delivery_picking_id.move_line_ids.lot_id, lot)
        self.assertEqual(request.source_location_id, self.source)

    def test_new_request_rejects_missing_serial_on_send(self):
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1, lot=lot)
        request = self.env['cun.asset.assignment'].with_user(self.manager).create({
            'requester_id': self.employee_user.id, 'company_id': self.company.id,
            'warehouse_id': self.warehouse.id, 'employee_id': self.employee.id,
            'reason': self._value('missing-serial'),
            'line_ids': [(0, 0, {'product_id': product.id, 'quantity': 1.0})],
        })
        with self.assertRaises(UserError):
            request.with_user(self.employee_user).action_submit()

    def test_requester_can_save_prefilled_lot_without_inventory_write_rights(self):
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1, lot=lot)
        request = self.env['cun.asset.assignment'].with_user(self.employee_user).create({
            'requester_id': self.employee_user.id,
            'company_id': self.company.id,
            'warehouse_id': self.warehouse.id,
            'source_location_id': self.source.id,
            'reason': 'Asignación de activo al colaborador',
            'line_ids': [(0, 0, {
                'product_id': product.id, 'lot_id': lot.id, 'quantity': 1,
            })],
        })
        self.assertEqual(request.requester_id, self.employee_user)
        self.assertEqual(request.line_ids.lot_id, lot)
        self.assertEqual(request.source_location_id, self.source)
        self.assertEqual(request.state, 'draft')

    def test_requester_shared_draft_form_defaults_and_submit(self):
        """Regresión 1.6.5: un solicitante real puede guardar y enviar su borrador."""
        model = self.env['cun.asset.assignment'].with_user(self.employee_user)
        other = self.env['stock.warehouse'].create({
            'name': self._value('requester-destination'),
            'code': ('R%04d' % (abs(hash(self._value('dest'))) % 10000))[:5],
            'company_id': self.company.id,
        })
        environment = self.env['cun.asset.environment'].sudo().create({
            'name': self._value('room'), 'company_id': self.company.id,
            'warehouse_id': other.id, 'location_id': other.lot_stock_id.id,
        })
        config = self.env['cun.asset.location.config'].sudo()._ensure_for_warehouse(other)
        config.write({'notification_user_ids': [Command.set(self.manager.ids)]})
        lines = []
        for _i in range(4):
            product = self._product('serial')
            lot = self._lot(product)
            self._add_stock(product, 1, lot=lot)
            lines.append(Command.create({'product_id': product.id, 'lot_id': lot.id, 'quantity': 1}))
        values = {
            'company_id': self.company.id, 'warehouse_id': self.warehouse.id,
            'source_location_id': self.source.id, 'assignment_type': 'shared',
            'environment_id': environment.id, 'reason': self._value('requester-shared'),
            'state': 'draft', 'delivery_no_move': False, 'return_no_move': False,
            'location_config_id': False, 'custody_location_id': False,
            'line_ids': lines,
        }
        request = model.create(values)
        self.assertEqual(request.state, 'draft')
        self.assertEqual(request.requester_id, self.employee_user)
        self.assertEqual(len(request.line_ids), 4)
        self.assertFalse(request.location_config_id)
        self.assertFalse(request.custody_location_id)
        self.assertFalse(request.employee_id)
        self.assertEqual(request.environment_location_id, other.lot_stock_id)
        with patch.object(type(self.env['mail.template']), 'send_mail', return_value=False):
            request.action_submit()
        self.assertEqual(request.state, 'approved')
        self.assertEqual(request.destination_warehouse_id, other)
        self.assertEqual(request.custody_location_id, other.lot_stock_id)
        self.assertEqual(request.source_location_id, self.source)
        self.assertFalse(request.delivery_picking_id)

    def test_requester_draft_defaults_do_not_grant_technical_write_access(self):
        model = self.env['cun.asset.assignment'].with_user(self.employee_user)
        base = {'company_id': self.company.id, 'warehouse_id': self.warehouse.id,
                'source_location_id': self.source.id, 'employee_id': self.employee.id,
                'reason': self._value('guard')}
        for field, value in [('state', 'approved'), ('location_config_id', self.location_config.id),
                             ('custody_location_id', self.custody.id), ('initial_load', True),
                             ('delivery_no_move', True), ('approver_id', self.manager.id)]:
            with self.subTest(field=field), self.assertRaises(AccessError), self.env.cr.savepoint():
                model.create(dict(base, **{field: value}))
            with self.subTest(default=field), self.assertRaises(AccessError), self.env.cr.savepoint():
                model.with_context(**{'default_' + field: value}).create(base)
        request = model.create(dict(base, state='draft', delivery_no_move=False, return_no_move=False))
        self.assertEqual(request.state, 'draft')
        for values in ({'state': 'approved'}, {'custody_location_id': self.custody.id}):
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                request.write(values)
        self.assertEqual(request.state, 'draft')

    def test_requester_warehouse_onchange_does_not_populate_internal_fields(self):
        model = self.env['cun.asset.assignment'].with_user(self.employee_user)
        draft = model.new({'company_id': self.company.id, 'warehouse_id': self.warehouse.id})
        draft._onchange_warehouse_id()
        self.assertEqual(draft.source_location_id, self.source)
        self.assertFalse(draft.location_config_id)
        self.assertFalse(draft.custody_location_id)
        from lxml import etree
        view = self.env.ref('cun_erp_asset_assignment.view_cun_asset_assignment_form')
        arch = etree.fromstring(view.arch_db.encode())
        self.assertEqual(arch.xpath("//header/field[@name='state']/@readonly"), ['1'])

    def test_dashboard_provides_origin_to_prefill_request(self):
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1, lot=lot)
        data = self.env['cun.asset.dashboard'].with_user(self.manager).get_data()
        row = next(r for r in data['rows'] if r['product_id'] == product.id and r['lot_id'] == lot.id)
        self.assertEqual(row['warehouse_id'], self.warehouse.id)
        self.assertEqual(row['location_id'], self.source.id)

    def test_acta_history_contains_delivery_and_return_of_same_serial(self):
        """Una unidad conserva sus actas al devolverse y reasignarse."""
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1.0, lot=lot)
        first = self._approved_request(product, lot=lot)
        first.sudo().write({
            'delivery_s3_key': 'test/delivery.pdf',
            'return_s3_key': 'test/return.pdf',
            'delivery_employee_signed_at': fields.Datetime.now(),
            'return_employee_signed_at': fields.Datetime.now(),
        })
        second = self._approved_request(product, lot=lot)
        phases = set(second.with_user(self.manager).acta_history_ids.mapped('phase'))
        self.assertEqual(phases, {'delivery', 'return'})
        self.assertEqual(
            set(second.with_user(self.manager).acta_history_ids.mapped('assignment_id').ids),
            {first.id},
        )
        self.assertIn('action_open_inventory_transfers', dir(second))

    def test_dashboard_preselects_active_company(self):
        data = self.env['cun.asset.dashboard'].with_user(self.manager).get_data()
        self.assertEqual(data['current_company_id'], self.env.company.id)

    def test_unified_acta_form_and_native_stock_button(self):
        """Una pestaña de actas; ningún smartbutton enlaza directamente PDFs."""
        arch = self.env.ref('cun_erp_asset_assignment.view_cun_asset_assignment_form').arch_db
        from lxml import etree
        view = etree.fromstring(arch.encode())
        pages = view.xpath('//page/@string')
        self.assertIn('Actas e historial', pages)
        self.assertNotIn('Entrega y acta', pages)
        self.assertNotIn('Devolución y acta', pages)
        self.assertTrue(view.xpath('//div[@name="button_box"]/button[@name="action_open_inventory_transfers"]'))
        self.assertFalse(view.xpath('//div[@name="button_box"]/button[@name="action_open_delivery_acta"]'))
        self.assertTrue(view.xpath('//button[@name="action_view_acta"]'))

    def test_dashboard_uses_real_serialized_inventory(self):
        """El panel lee quants y no crea series, quants ni activos sintéticos."""
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1.0, lot=lot)
        before = self.env['stock.quant'].sudo().search_count([
            ('product_id', '=', product.id), ('lot_id', '=', lot.id),
        ])
        data = self.env['cun.asset.dashboard'].with_user(self.manager).get_data()
        related = [r for r in data['rows'] if r['product_id'] == product.id and r['lot_id'] == lot.id]
        self.assertTrue(related)
        self.assertEqual(related[0]['serial'], lot.name)
        self.assertGreaterEqual(related[0]['quantity'], 1.0)
        after = self.env['stock.quant'].sudo().search_count([
            ('product_id', '=', product.id), ('lot_id', '=', lot.id),
        ])
        self.assertEqual(before, after)

    def test_dashboard_denies_user_without_cun_role(self):
        outsider = new_test_user(
            self.env, login=self._value('no-cun-dashboard'),
            groups='base.group_user', company_id=self.company.id,
            company_ids=[(6, 0, self.company.ids)],
        )
        with self.assertRaises(AccessError):
            self.env['cun.asset.dashboard'].with_user(outsider).get_data()

    def test_dashboard_owl_template_avoids_js_globals(self):
        """Evita OwlError ctx.String is not a function al abrir el panel."""
        from pathlib import Path
        from lxml import etree
        addon_root = Path(__file__).resolve().parents[1]
        path = addon_root / 'static' / 'src' / 'dashboard' / 'asset_dashboard.xml'
        tree = etree.parse(str(path))
        expressions = ' '.join(
            value for node in tree.iter() for name, value in node.attrib.items()
            if name.startswith('t-')
        )
        for unsupported in ('String(', 'Number(', 'Boolean(', 'parseInt(', 'parseFloat(', 'Math.', 'JSON.'):
            self.assertNotIn(unsupported, expressions, unsupported)
        self.assertIn('companyOptions', expressions)

    def test_dashboard_is_default_application_action(self):
        """Al entrar a Asignación de Activos CUN debe abrir el panel."""
        root = self.env.ref('cun_erp_asset_assignment.menu_cun_asset_root')
        action = self.env.ref('cun_erp_asset_assignment.action_cun_asset_dashboard')
        self.assertEqual(root.action, action)
        self.assertEqual(action.tag, 'cun_erp_asset_assignment.asset_dashboard')


    def test_pending_dashboard_counts_requests_without_quants(self):
        product = self._product()
        assignment = self._approved_request(product)
        dashboard = self.env['cun.asset.dashboard']
        pending = dashboard.with_user(self.manager).get_data()['pending_requests']
        self.assertEqual(sum(item['id'] == assignment.id for item in pending), 1)
        own = dashboard.with_user(self.employee_user).get_data()['pending_requests']
        self.assertIn(assignment.id, [item['id'] for item in own])
        assignment.sudo().write({'state': 'draft'})
        pending = dashboard.with_user(self.manager).get_data()['pending_requests']
        self.assertNotIn(assignment.id, [item['id'] for item in pending])

    def test_employee_link_and_pending_menu(self):
        from lxml import etree
        arch = self.env.ref('cun_erp_asset_assignment.view_cun_asset_assignment_form').arch_db
        employee = etree.fromstring(arch.encode()).xpath('//field[@name="employee_id"]')[0]
        self.assertNotIn('no_open', employee.get('options', ''))
        menu = self.env.ref('cun_erp_asset_assignment.menu_cun_asset_approvals')
        self.assertTrue(menu.active)
        self.assertEqual(menu.name, 'Solicitudes pendientes')
        self.assertIn('return_signature', menu.action.domain)

    def _shared_environment(self, location=None):
        return self.env['cun.asset.environment'].sudo().create({
            'name': self._value('salon'), 'code': self._value('amb'),
            'company_id': self.company.id, 'warehouse_id': self.warehouse.id,
            'location_id': (location or self.source).id,
            'responsible_ids': [Command.create({'employee_id': self.employee.id, 'role': 'Custodio'})],
        })

    def _shared_request(self, environment, product, lot):
        return self.env['cun.asset.assignment'].with_user(self.manager).create({
            'company_id': self.company.id, 'warehouse_id': self.warehouse.id,
            'source_location_id': self.source.id, 'requester_id': self.employee_user.id,
            'assignment_type': 'shared', 'environment_id': environment.id,
            'reason': self._value('shared'),
            'line_ids': [Command.create({'product_id': product.id, 'lot_id': lot.id, 'quantity': 1})],
        })

    def test_shared_destination_from_another_warehouse(self):
        """Sede de origen y de custodia independientes; una sola serie real."""
        from lxml import etree
        other = self.env['stock.warehouse'].create({
            'name': self._value('shared-destination'),
            'code': ('D%04d' % (abs(hash(self._value('destination-code'))) % 10000))[:5],
            'company_id': self.company.id,
        })
        destination = self.env['cun.asset.environment'].sudo().create({
            'name': self._value('destination-room'), 'company_id': self.company.id,
            'warehouse_id': other.id, 'location_id': other.lot_stock_id.id,
        })
        config = self.env['cun.asset.location.config'].sudo()._ensure_for_warehouse(other)
        config.write({'notification_user_ids': [Command.clear()]})
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1, lot)
        request = self._shared_request(destination, product, lot)
        view = self.env.ref('cun_erp_asset_assignment.view_cun_asset_assignment_form')
        arch = etree.fromstring(view.arch_db.encode())
        domain = arch.xpath("//field[@name='environment_id']/@domain")[0]
        self.assertNotIn('warehouse_id', domain)
        self.assertEqual(request.warehouse_id, self.warehouse)
        self.assertEqual(request.environment_warehouse_id, other)
        self.assertEqual(request.environment_location_id, other.lot_stock_id)
        with self.assertRaises(UserError), self.env.cr.savepoint():
            request.action_submit()
        self.assertEqual(request.state, 'draft')
        config.write({'notification_user_ids': [Command.set(self.admin.ids)]})
        self.assertEqual(set(request._transfer_notification_users().ids), set((self.manager | self.admin).ids))
        self.assertEqual(request._warehouse_notification_users(), self.admin)
        request.action_submit()
        self.assertEqual(request.destination_warehouse_id, other)
        self.assertEqual(request.source_location_id, self.source)
        request.action_prepare_delivery()
        self.assertEqual(request.delivery_picking_id.location_id, self.source)
        self.assertEqual(request.delivery_picking_id.location_dest_id, other.lot_stock_id)
        self.assertFalse(request.delivery_no_move)
        self._validate_picking(request, request.delivery_picking_id)
        request.action_confirm_delivery()
        self._accept_all_for_test(request)
        with self.assertRaises(AccessError):
            request.with_user(self.manager)._check_signature_permission('delivery', 'company')
        request.with_user(self.admin)._check_signature_permission('delivery', 'company')
        request.with_user(self.employee_user)._check_signature_permission('delivery', 'employee')
        request.sudo().write({'delivery_company_signer_id':self.admin.id,'delivery_employee_signer_id':self.employee_user.id})
        self._finish_signatures(request, 'delivery')
        self.assertEqual(request.line_ids.warehouse_custodian_id, self.admin)
        self.assertEqual(request.line_ids.registry_id.location_id, other.lot_stock_id)
        wizard = self.env['cun.asset.return.select.wizard'].with_user(self.employee_user).create({
            'assignment_id': request.id, 'reason': 'equipment_change',
            'item_ids': [Command.create({'assignment_line_id': request.line_ids.id, 'selected': True})],
        })
        self.assertEqual(wizard.action_confirm()['res_id'], request.id)
        child = request.line_ids.return_case_id
        self.assertEqual(child.destination_warehouse_id, other)
        self.assertEqual(child.warehouse_id, self.warehouse)
        child.with_user(self.manager).write({'return_condition': 'good'})
        child.with_user(self.manager).action_prepare_return()
        self.assertEqual(child.return_picking_id.location_id, other.lot_stock_id)
        self.assertEqual(child.return_picking_id.location_dest_id, self.source)
        self.assertEqual(child.return_picking_id.picking_type_id, other.int_type_id)
        self._validate_picking(child, child.return_picking_id)
        child.with_user(self.manager).action_confirm_return()
        child.with_user(self.admin)._check_signature_permission('return', 'company')
        child.sudo().write({'return_company_signer_id':self.admin.id,'return_employee_signer_id':self.employee_user.id})
        self._finish_signatures(child, 'return')
        self.assertEqual(child.state, 'returned')
        self.assertEqual(child.line_ids.registry_id.location_id, self.source)

    def test_shared_delivery_to_internal_sibling_of_stock(self):
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1, lot)
        environment = self._shared_environment(self.custody)
        request = self._shared_request(environment, product, lot)
        request.action_submit()
        self.assertEqual(request.custody_location_id, self.custody)
        request.action_prepare_delivery()
        self.assertEqual(request.delivery_picking_id.location_id, self.source)
        self.assertEqual(request.delivery_picking_id.location_dest_id, self.custody)
        self._validate_picking(request, request.delivery_picking_id)
        request.action_confirm_delivery()
        self.assertEqual(request.state, 'awaiting_signature')

    def test_shared_same_location_requires_physical_verification(self):
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1, lot)
        request = self._shared_request(self._shared_environment(), product, lot)
        request.action_submit()
        request.action_prepare_delivery()
        self.assertTrue(request.delivery_no_move)
        self.assertFalse(request.delivery_picking_id)
        with self.assertRaises(UserError):
            request.action_confirm_delivery()
        request.write({'delivery_physical_note': 'Serie verificada en el salón.'})
        request.action_confirm_delivery()
        self.assertEqual(request.state, 'awaiting_signature')
        self.assertFalse(request.employee_id)
        self.assertTrue(request.delivery_verified_at)

    def test_shared_requires_location_not_worker(self):
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1, lot)
        request = self._shared_request(self._shared_environment(), product, lot)
        request.write({'environment_id': False})
        with self.assertRaises((UserError, ValidationError)), self.env.cr.savepoint():
            request.action_submit()

    def test_shared_registry_keeps_employee(self):
        product = self._product('serial')
        lot = self._lot(product)
        environment = self._shared_environment()
        registry = self.env['cun.asset.registry'].sudo().create({
            'company_id': self.company.id, 'product_id': product.id,
            'lot_id': lot.id, 'quantity': 1, 'location_id': self.source.id,
            'custody_state': 'assigned', 'assignment_type': 'shared',
            'environment_id': environment.id, 'employee_id': self.employee.id,
        })
        self.assertEqual(registry.employee_id, self.employee)
        self.assertEqual(registry.environment_id, environment)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            registry.write({'employee_id': False})

    def test_shared_simplified_navigation(self):
        ref = lambda name: self.env.ref('cun_erp_asset_assignment.' + name)
        for name in ('menu_shared_root', 'menu_shared_environment_type',
                     'menu_shared_detection_rule', 'menu_shared_detection_candidate',
                     'menu_shared_assignments'):
            self.assertFalse(ref(name).active)
        menu = ref('menu_shared_environment')
        self.assertTrue(menu.active)
        self.assertEqual(menu.parent_id, ref('menu_cun_asset_configuration'))
        self.assertEqual(menu.group_ids, ref('group_cun_asset_admin'))
        self.assertEqual(ref('action_cun_asset_in_custody').domain, "[('state', '=', 'assigned')]")

    def test_shared_location_does_not_autoselect_worker(self):
        location = self.env['cun.asset.environment'].sudo().create({
            'name': self._value('shared_location'),
            'company_id': self.company.id, 'warehouse_id': self.warehouse.id,
            'location_id': self.source.id,
            'responsible_ids': [Command.create({'employee_id': self.employee.id})],
        })
        self.assertTrue(location.code.startswith('UC-'))
        self.assertEqual(location.responsible_ids.role, 'Custodio')
        request = self.env['cun.asset.assignment'].with_user(self.manager).new({
            'company_id': self.company.id, 'warehouse_id': self.warehouse.id,
            'assignment_type': 'shared', 'environment_id': location.id,
        })
        request._onchange_environment()
        self.assertFalse(request.employee_id)

    def test_shared_signers_and_partial_return_case(self):
        first, second = self._product('serial'), self._product('serial')
        lot1, lot2 = self._lot(first), self._lot(second)
        self._add_stock(first, 1, lot1)
        self._add_stock(second, 1, lot2)
        request = self._shared_request(self._shared_environment(), first, lot1)
        request.write({'line_ids': [Command.create({'product_id':second.id,'lot_id':lot2.id,'quantity':1})]})
        request.with_user(self.employee_user).action_submit()
        request.action_prepare_delivery()
        request.write({'delivery_physical_note':'Verificación física de ambas series.'})
        request.action_confirm_delivery()
        self._accept_all_for_test(request)
        request.with_user(self.employee_user)._check_signature_permission('delivery','employee')
        request.with_user(self.manager)._check_signature_permission('delivery','company')
        with self.assertRaises(AccessError):
            request.with_user(self.manager)._check_signature_permission('delivery','employee')
        request.sudo().write({'delivery_company_signer_id':self.manager.id,'delivery_employee_signer_id':self.employee_user.id})
        self._finish_signatures(request,'delivery')
        self.assertEqual(request.state,'assigned')
        self.assertFalse(request.employee_id)
        self.assertEqual(request.line_ids.warehouse_custodian_id,self.manager)
        self.assertFalse(request.line_ids.equipment_id.employee_id)
        original_key = request.delivery_s3_key
        one = request.line_ids.filtered(lambda line: line.lot_id == lot1)
        two = request.line_ids.filtered(lambda line: line.lot_id == lot2)
        # El cambio antiguo sin acta no debe modificar ninguna custodia.
        self.location_config.with_user(self.admin).write({'notification_user_ids':[Command.set((self.manager | self.admin).ids)]})
        change = self.env['cun.asset.custodian.change.wizard'].with_user(self.employee_user).create({'line_id':one.id,'new_user_id':self.admin.id,'reason':'Cambio de encargado'})
        with self.assertRaises(UserError):
            change.action_confirm()
        with self.assertRaises(UserError):
            one.with_user(self.manager).action_approve_custodian_change()
        self.assertEqual(one.warehouse_custodian_id,self.manager)
        self.assertEqual(two.warehouse_custodian_id,self.manager)
        self.assertEqual(request.delivery_s3_key,original_key)
        wizard = self.env['cun.asset.return.select.wizard'].with_user(self.employee_user).create({'assignment_id':request.id,'reason':'damage','item_ids':[Command.create({'assignment_line_id':one.id,'selected':True})]})
        action = wizard.action_confirm()
        self.assertEqual(action['res_id'], request.id)
        child = one.return_case_id
        self.assertIn(child, request.return_child_ids)
        self.assertEqual(child.with_user(self.employee_user).action_open_return_origin()['res_id'], request.id)
        self.assertEqual(child.with_user(self.employee_user).action_open_linked_return()['res_id'], request.id)
        with self.assertRaises(AccessError):
            child.with_user(self.employee_user).write({'return_condition':'good'})
        with self.assertRaises(UserError):
            child.with_user(self.manager).action_prepare_return()
        self.assertEqual(child.return_parent_id,request)
        self.assertEqual(child.line_ids.lot_id,lot1)
        self.assertEqual(request.state,'assigned')
        self.assertEqual(one.return_case_id,child)
        self.assertFalse(two.return_case_id)
        child.with_user(self.manager).write({'return_condition':'damaged'})
        child.with_user(self.manager).action_prepare_return()
        child.with_user(self.manager).write({'return_physical_note':'Recepción por daño en ubicación original.'})
        child.with_user(self.manager).action_confirm_return()
        self._finish_signatures(child,'return')
        self.assertEqual(child.state,'returned')
        self.assertEqual(request.state,'assigned')
        self.assertEqual(one.registry_id.custody_state,'returned')
        self.assertEqual(one.registry_id.physical_state,'damaged')
        self.assertEqual(two.registry_id.custody_state,'assigned')
        self.assertFalse(request.return_flow_stage)  # Cabecera Bajo custodia.
        self.assertFalse(request.with_user(self.employee_user).return_flow_stage)
        self.assertEqual(child.return_flow_stage,'done')
        self.assertTrue(child.return_s3_key)
        self.assertEqual(request.delivery_s3_key,original_key)

        # La segunda serie permite una solicitud por cambio de custodia,
        # sin reasignarla antes de las actas correspondientes.
        wizard = self.env['cun.asset.return.select.wizard'].with_user(self.employee_user).create({
            'assignment_id':request.id,'reason':'custody_change',
            'item_ids':[Command.create({'assignment_line_id':two.id,'selected':True})]})
        with self.assertRaises(UserError):
            wizard.action_confirm()
        wizard.notes = 'Cambio de custodio en el mismo salón.'
        with self.assertRaises(UserError):
            wizard.action_confirm()  # las observaciones no sustituyen al destino
        wizard.write({'target_type':'shared','target_environment_id':request.environment_id.id,'target_user_id':self.admin.id})
        self.assertEqual(wizard.action_confirm()['res_id'], request.id)
        case = wizard.item_ids.filtered('selected').assignment_line_id.return_case_id
        self.assertEqual(case.return_reason,'custody_change')
        self.assertEqual(case.return_parent_id,request)
        self.assertEqual(request.return_flow_stage,'requested')
        self.assertEqual(case.change_target_user_id,self.admin)
        self.assertEqual(case.line_ids.lot_id,lot2)
        self.assertFalse(case.custody_change_next_id)
        self.assertEqual(two.registry_id.custody_state,'assigned')
        self.assertEqual(two.warehouse_custodian_id,self.manager)
        self.assertEqual(request.delivery_s3_key,original_key)
        with self.assertRaises(AccessError):
            case.with_user(self.manager).write({'change_target_user_id':self.manager.id})
        case.with_user(self.manager).write({'return_condition':'good'})
        case.with_user(self.manager).action_prepare_return()
        case.with_user(self.manager).write({'return_physical_note':'Verificación de devolución en el mismo piso.'})
        case.with_user(self.manager).action_confirm_return()
        self._finish_signatures(case,'return')
        self.assertEqual(request.state,'returned')
        self.assertEqual(request.return_flow_stage,'done')
        successor = case.custody_change_next_id
        self.assertTrue(successor)
        self.assertEqual(successor.state,'draft')
        self.assertEqual(successor.custody_change_from_id,case)
        self.assertEqual(successor.line_ids.lot_id,lot2)
        self.assertEqual(successor.line_ids.registry_id,two.registry_id)
        self.assertEqual(successor.environment_id,request.environment_id)
        self.assertEqual(case._create_custody_successor(),successor)
        with self.assertRaises(AccessError):
            successor.with_user(self.employee_user).write({'environment_id':False})
        with self.assertRaises(AccessError):
            successor.line_ids.with_user(self.employee_user).unlink()
        successor.with_user(self.employee_user).action_submit()
        successor.with_user(self.manager).action_prepare_delivery()
        successor.with_user(self.manager).write({'delivery_physical_note':'Entrega en el mismo piso.'})
        successor.with_user(self.manager).action_confirm_delivery()
        self._accept_all_for_test(successor)
        with self.assertRaises(AccessError):
            successor.with_user(self.manager)._check_signature_permission('delivery','company')
        successor.with_user(self.admin)._check_signature_permission('delivery','company')
        successor.sudo().write({'delivery_company_signer_id':self.admin.id,'delivery_employee_signer_id':self.employee_user.id})
        self._finish_signatures(successor,'delivery')
        self.assertEqual(successor.state,'assigned')
        self.assertEqual(successor.line_ids.registry_id.warehouse_custodian_id,self.admin)
        self.assertEqual(request.delivery_s3_key,original_key)
        self.assertEqual(one.registry_id.physical_state,'damaged')

    def test_custody_change_shared_to_individual_keeps_serial_and_registry(self):
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1, lot)
        request = self._shared_request(self._shared_environment(), product, lot)
        request.with_user(self.employee_user).action_submit()
        request.with_user(self.manager).action_prepare_delivery()
        request.with_user(self.manager).write({'delivery_physical_note':'Recepción física.'})
        request.with_user(self.manager).action_confirm_delivery()
        request.sudo().write({'delivery_company_signer_id':self.manager.id,'delivery_employee_signer_id':self.employee_user.id})
        self._finish_signatures(request,'delivery')
        registry = request.line_ids.registry_id
        wizard = self.env['cun.asset.return.select.wizard'].with_user(self.employee_user).create({
            'assignment_id':request.id,'reason':'custody_change','notes':'Entrega individual',
            'target_type':'individual','target_employee_id':self.employee.id,
            'item_ids':[Command.create({'assignment_line_id':request.line_ids.id,'selected':True})]})
        self.assertEqual(wizard.action_confirm()['res_id'], request.id)
        case = wizard.item_ids.filtered('selected').assignment_line_id.return_case_id
        self.assertEqual(case.change_target_employee_id,self.employee)
        self.assertFalse(case.change_target_environment_id)
        self.assertEqual(registry.custody_state,'assigned')
        case.with_user(self.manager).write({'return_condition':'good'})
        case.with_user(self.manager).action_prepare_return()
        case.with_user(self.manager).write({'return_physical_note':'Devolución física.'})
        case.with_user(self.manager).action_confirm_return()
        self._finish_signatures(case,'return')
        successor = case.custody_change_next_id
        self.assertTrue(successor)
        self.assertEqual(successor.assignment_type,'individual')
        self.assertEqual(successor.employee_id,self.employee)
        self.assertFalse(successor.environment_id)
        self.assertEqual(successor.line_ids.lot_id,lot)
        self.assertEqual(successor.line_ids.registry_id,registry)
        self.assertEqual(registry.custody_state,'returned')
        successor.with_user(self.employee_user).action_submit()
        self._deliver(successor)
        self.assertEqual(registry.custody_state,'assigned')
        self.assertEqual(registry.employee_id,self.employee)
        self.assertFalse(registry.environment_id)
        self.assertEqual(registry.assignment_line_id,successor.line_ids)

    def test_custody_change_individual_to_shared_destination(self):
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1, lot)
        request = self._approved_request(product, lot=lot)
        self._deliver(request)
        destination = self._shared_environment()
        wizard = self.env['cun.asset.return.select.wizard'].with_user(self.employee_user).create({
            'assignment_id':request.id,'reason':'custody_change','notes':'Traslado al salón',
            'target_type':'shared','target_environment_id':destination.id,
            'item_ids':[Command.create({'assignment_line_id':request.line_ids.id,'selected':True})]})
        self.assertEqual(wizard.action_confirm()['res_id'], request.id)
        case = wizard.item_ids.filtered('selected').assignment_line_id.return_case_id
        self.assertEqual(case.change_target_environment_id,destination)
        self.assertEqual(case.change_target_type,'shared')
        self.assertFalse(case.change_target_employee_id)
        case.with_user(self.manager).write({'return_condition':'good'})
        case.with_user(self.manager).action_prepare_return()
        self._validate_picking(case,case.return_picking_id)
        case.with_user(self.manager).action_confirm_return()
        self._finish_signatures(case,'return')
        successor = case.custody_change_next_id
        self.assertTrue(successor)
        self.assertEqual(successor.environment_id,destination)
        self.assertFalse(successor.employee_id)
        self.assertEqual(successor.line_ids.lot_id,lot)
        successor.with_user(self.employee_user).action_submit()
        successor.with_user(self.manager).action_prepare_delivery()
        successor.with_user(self.manager).write({'delivery_physical_note':'Entrega en salón compartido.'})
        successor.with_user(self.manager).action_confirm_delivery()
        successor.sudo().write({'delivery_company_signer_id':self.manager.id,'delivery_employee_signer_id':self.employee_user.id})
        self._finish_signatures(successor,'delivery')
        self.assertEqual(successor.state,'assigned')
        self.assertEqual(successor.line_ids.registry_id.environment_id,destination)
        self.assertFalse(successor.line_ids.registry_id.employee_id)

    def test_product_button_requires_asset_admin_and_dashboard_flag(self):
        self.assertFalse(self.env['cun.asset.dashboard'].with_user(self.employee_user).get_data()['can_open_product'])
        self.assertFalse(self.env['cun.asset.dashboard'].with_user(self.manager).get_data()['can_open_product'])
        self.assertTrue(self.env['cun.asset.dashboard'].with_user(self.admin).get_data()['can_open_product'])

    def test_dashboard_draft_link_respects_request_read_rules(self):
        """El borrador bloquea la serie para todos; solo el autorizado ve su expediente."""
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1.0, lot=lot)
        request = self.env['cun.asset.assignment'].with_user(self.manager).create({
            'requester_id': self.employee_user.id,
            'company_id': self.company.id,
            'employee_id': self.employee.id,
            'warehouse_id': self.warehouse.id,
            'reason': self._value('draft'),
            'line_ids': [Command.create({'product_id': product.id, 'quantity': 1, 'lot_id': lot.id})],
        })
        other = new_test_user(
            self.env, login=self._value('other-requester'),
            groups='cun_erp_asset_assignment.group_cun_asset_user',
            company_id=self.company.id, company_ids=[Command.set(self.company.ids)],
        )
        dashboard = self.env['cun.asset.dashboard']
        for viewer in (self.employee_user, self.manager, self.admin, other):
            with self.subTest(viewer=viewer.login):
                data = dashboard.with_user(viewer).get_data()
                row = next(r for r in data['rows'] if r['lot_id'] == lot.id)
                self.assertEqual(row['state'], 'reserved')
                self.assertEqual(row['state_label'], 'Comprometido en borrador')
                self.assertEqual(row['available_qty'], 0)
                self.assertFalse(row['pending_request_id'])
                self.assertNotIn(request.id, [item['id'] for item in data['pending_requests']])
                if viewer == other:
                    self.assertFalse(row['assignment_id'])
                    self.assertFalse(row['assignment_name'])
                    self.assertNotIn(request.name, ' '.join(row['reasons']))
                else:
                    self.assertEqual(row['assignment_id'], request.id)
                    self.assertEqual(row['assignment_name'], request.name)

    def test_dashboard_modal_link_not_limited_to_pending_or_assigned(self):
        from pathlib import Path
        from lxml import etree
        tree = etree.parse(str(Path(__file__).resolve().parents[1] / 'static/src/dashboard/asset_dashboard.xml'))
        buttons = tree.xpath("//button[normalize-space(.)='Ver solicitud']")
        self.assertEqual(len(buttons), 1)
        self.assertEqual(buttons[0].getparent().get('t-if'), 'state.selected.assignment_id')


@tagged('post_install', '-at_install')
class TestCunAssetFlow150(TransactionCase):
    """Pruebas de contrato de la versión 19.0.1.5.0 en Odoo 19."""

    def test_no_new_role_and_warehouse_mail_setting(self):
        conf = self.env['cun.asset.location.config']
        field = conf._fields['notification_user_ids']
        self.assertEqual(field.comodel_name, 'res.users')
        self.assertTrue(self.env.ref('cun_erp_asset_assignment.group_cun_asset_manager'))
        self.assertTrue(self.env.ref('cun_erp_asset_assignment.group_cun_asset_admin'))

    def test_cancelled_transfer_buttons_are_available_in_form(self):
        from lxml import etree
        view = self.env.ref('cun_erp_asset_assignment.view_cun_asset_assignment_form')
        arch = etree.fromstring(view.arch_db.encode())
        self.assertEqual(len(arch.xpath("//button[@name='action_retry_cancelled_delivery']")), 1)
        self.assertEqual(len(arch.xpath("//button[@name='action_retry_cancelled_return']")), 1)

    def test_stock_picking_source_lock_applies_only_to_linked_transfers(self):
        picking = self.env['stock.picking']
        self.assertIn('cun_asset_assignment_id', picking._fields)
        self.assertIn('cun_asset_origin_location_id', picking._fields)

    def test_draft_counts_as_active_serial_request(self):
        from odoo.addons.cun_erp_asset_assignment.models.asset_assignment import ACTIVE_CUSTODY_STATES
        self.assertIn('draft', ACTIVE_CUSTODY_STATES)
        self.assertNotIn('returned', ACTIVE_CUSTODY_STATES)
        self.assertNotIn('cancelled', ACTIVE_CUSTODY_STATES)




    def test_initial_shared_custody_uses_warehouse_responsible(self):
        """Nueva carga histórica compartida sin empleado, sin firmas ni stock ficticio."""
        product = self._product('serial')
        lot = self._lot(product)
        environment = self._shared_environment()
        self._add_stock(product, 1, lot, environment.location_id)
        Batch = self.env['cun.asset.initial.import'].with_user(self.manager)
        batch = Batch.create({'company_id':self.company.id, 'warehouse_id':self.warehouse.id})
        line = self.env['cun.asset.initial.import.line'].with_user(self.manager).create({
            'import_id':batch.id,'source_reference':self._value('historical-shared'),
            'load_case':'assigned','product_id':product.id,'quantity':1,
            'serial_number':lot.name,'location_id':environment.location_id.id,
            'assignment_type':'shared','environment_id':environment.id,
            'warehouse_custodian_id':self.manager.id,'physical_state':'good',
        })
        line.write({'warehouse_custodian_id':False})
        batch.action_validate()
        self.assertEqual(batch.state,'error')
        line.write({'warehouse_custodian_id':self.manager.id})
        batch.action_validate()
        self.assertEqual(batch.state,'validated',batch.validation_summary)
        before = self.env['stock.quant'].sudo()._get_available_quantity(product,environment.location_id,lot_id=lot,strict=True)
        batch.action_confirm()
        assignment = line.sudo().assignment_id
        self.assertEqual(assignment.state,'assigned')
        self.assertTrue(assignment.warehouse_shared)
        self.assertFalse(assignment.employee_id)
        self.assertFalse(assignment.delivery_picking_id)
        self.assertFalse(assignment.delivery_company_signature)
        self.assertFalse(assignment.delivery_employee_signature)
        self.assertEqual(assignment.line_ids.warehouse_custodian_id,self.manager)
        self.assertEqual(line.sudo().registry_id.warehouse_custodian_id,self.manager)
        self.assertFalse(line.sudo().registry_id.inventory_reconciled)
        self.assertEqual(before,self.env['stock.quant'].sudo()._get_available_quantity(product,environment.location_id,lot_id=lot,strict=True))


    def _receipt_test_request(self, shared=False, no_move=False):
        first, second, third = [self._product('serial') for _ in range(3)]
        lots = [self._lot(product) for product in (first, second, third)]
        for product, lot in zip((first, second, third), lots):
            self._add_stock(product, 1, lot)
        if shared:
            dest = self.source if no_move else self.env['stock.location'].create({'name':self._value('receipt-room'),'usage':'internal','location_id':self.source.id,'company_id':self.company.id})
            request = self._shared_request(self._shared_environment(dest), first, lots[0])
        else:
            request = self.env['cun.asset.assignment'].with_user(self.manager).create({
                'company_id':self.company.id,'warehouse_id':self.warehouse.id,'source_location_id':self.source.id,
                'requester_id':self.employee_user.id,'employee_id':self.employee.id,'reason':'Recepción parcial',
                'line_ids':[Command.create({'product_id':first.id,'lot_id':lots[0].id,'quantity':1})],
            })
        request.write({'line_ids':[Command.create({'product_id':product.id,'lot_id':lot.id,'quantity':1}) for product,lot in zip((second,third),lots[1:])]})
        request.with_user(self.employee_user).action_submit()
        request.with_user(self.manager).action_prepare_delivery()
        if request.delivery_no_move:
            request.with_user(self.manager).write({'delivery_physical_note':'Verificación física de las tres series.'})
        else:
            self._validate_picking(request,request.delivery_picking_id)
        request.with_user(self.manager).action_confirm_delivery()
        return request, lots

    def test_receipt_partial_individual_releases_only_rejected(self):
        request, lots = self._receipt_test_request()
        rejected = request.line_ids.filtered(lambda l:l.lot_id == lots[0])
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_sign_delivery_company()
        action = request.with_user(self.employee_user).action_open_receipt_wizard()
        wizard = self.env['cun.asset.receipt.wizard'].with_user(self.employee_user).browse(action['res_id'])
        for item in wizard.item_ids:
            item.decision = 'rejected' if item.assignment_line_id == rejected else 'accepted'
        wizard.reason = 'No recibió ese equipo'
        wizard.action_confirm()
        self.assertTrue(request.receipt_pending)
        self.assertEqual(rejected.receipt_status,'reject_pending')
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_confirm_receipt_rejection()
        with self.assertRaises(AccessError):
            request.with_user(self.employee_user).action_prepare_receipt_rejection()
        request.with_user(self.manager).action_prepare_receipt_rejection()
        picking = request.sudo().receipt_reject_picking_id
        self.assertEqual(picking.move_ids.product_id,rejected.product_id)
        self._validate_picking(request,picking)
        request.with_user(self.manager).action_confirm_receipt_rejection()
        self.assertEqual(rejected.receipt_status,'rejected')
        self.assertFalse(request.receipt_pending)
        self.assertTrue(request.receipt_ready)
        self.assertEqual(set(request._received_lines().lot_id.ids),set(l.id for l in lots[1:]))
        self._finish_signatures(request,'delivery')
        self.assertEqual(request.state,'assigned')
        self.assertFalse(rejected.registry_id)
        self.assertEqual(len(request._received_lines().registry_id),2)
        self.assertEqual(len(request.line_ids),3)
        # El serial rechazado puede volver a ser solicitado mientras el original queda asignado.
        new = self._approved_request(rejected.product_id,lot=rejected.lot_id)
        self.assertEqual(new.state,'approved')

    def test_receipt_total_rejection_shared_same_location_cancels_and_frees(self):
        request,lots = self._receipt_test_request(shared=True,no_move=True)
        self.assertTrue(request.delivery_no_move)
        request.sudo()._record_receipt({l.id:'rejected' for l in request.line_ids},'No compareció el receptor','Prueba ORM',self.manager.id)
        self.assertTrue(request.receipt_pending)
        request.with_user(self.manager).action_confirm_receipt_rejection()
        self.assertEqual(request.state,'cancelled')
        self.assertFalse(request.delivery_s3_key)
        self.assertFalse(request.receipt_reject_picking_id)
        self.assertEqual(set(request.line_ids.mapped('receipt_status')),{'rejected'})
        for lot in lots:
            self.assertEqual(self._approved_request(lot.product_id,lot=lot).state,'approved')

    def test_receipt_damage_shared_return_and_prior_signature(self):
        request,lots = self._receipt_test_request(shared=True)
        sig = base64.b64encode(b'firma preliminar')
        request.sudo().write({'delivery_company_signature':sig,'delivery_company_signer_id':self.manager.id,'delivery_company_signed_at':fields.Datetime.now()})
        rejected = request.line_ids.filtered(lambda l:l.lot_id == lots[0])
        request.sudo()._record_receipt({l.id:('damaged' if l == rejected else 'accepted') for l in request.line_ids},'Daño','Prueba ORM',self.employee_user.id)
        self.assertFalse(request.delivery_company_signature)
        self.assertTrue(request.sudo().receipt_previous_company_signature)
        request.with_user(self.manager).action_prepare_receipt_rejection()
        self._validate_picking(request,request.receipt_reject_picking_id)
        request.with_user(self.manager).action_confirm_receipt_rejection()
        self.assertIn(lots[0].id,request._unavailable_condition_lots(lots[0].ids))
        self.assertTrue(request.receipt_ready)
        request.sudo().write({'delivery_company_signer_id':self.manager.id,'delivery_employee_signer_id':self.employee_user.id})
        self._finish_signatures(request,'delivery')
        self.assertEqual(request.state,'assigned')
        self.assertFalse(rejected.warehouse_custodian_id)
        self.assertEqual(request._received_lines().warehouse_custodian_id,self.manager)

    def test_navigation_173_keeps_pending_and_original_history(self):
        from lxml import etree
        ref = lambda name: self.env.ref('cun_erp_asset_assignment.' + name)
        for name in ('menu_cun_asset_logistics', 'menu_cun_asset_custody'):
            self.assertFalse(ref(name).active)
        for name in ('menu_cun_asset_registry', 'menu_cun_asset_initial'):
            self.assertEqual(ref(name).parent_id, ref('menu_cun_asset_requests'))
            self.assertTrue(ref(name).active)
        self.assertTrue(ref('menu_cun_asset_approvals').active)
        self.assertIn('return_signature', ref('action_cun_asset_pending').domain)
        view = etree.fromstring(ref('view_cun_asset_assignment_form').arch_db.encode())
        self.assertTrue(view.xpath("//page[@string='Actas e historial']/group[@string='Detalle de devolución']//field[@name='return_condition']"))
        self.assertTrue(view.xpath("//field[@name='return_child_ids']//button[@name='action_receive_return']"))
        self.assertEqual(view.xpath("//sheet/notebook/page/@string"), ["Bienes de la operación", "Actas e historial"])
        self.assertTrue(view.xpath("//page[@string='Actas e historial']//field[@name='return_child_ids']//button[@name='action_sign_return_company']"))
        self.assertTrue(view.xpath("//page[@string='Actas e historial']//button[@name='action_view_technology_clearance']"))
        self.assertTrue(view.xpath("//header/button[@name='action_open_return_origin']"))

    def test_shared_configuration_location_is_warehouse_scoped(self):
        from lxml import etree
        location = self._shared_environment()
        from odoo.tools.safe_eval import safe_eval
        self.assertEqual(location.warehouse_stock_location_id, self.warehouse.lot_stock_id)
        self.assertEqual(location.warehouse_view_location_id, self.warehouse.view_location_id)
        view = etree.fromstring(self.env.ref('cun_erp_asset_assignment.view_shared_environment_form').arch_db.encode())
        expression = view.xpath("//field[@name='location_id']/@domain")[0]
        self.assertIn("'child_of',warehouse_view_location_id", expression)
        StockLocation = self.env['stock.location'].sudo()
        nested = StockLocation.create({
            'name': self._value('nested'), 'usage': 'internal',
            'location_id': self.custody.id, 'company_id': self.company.id,
        })
        virtual = StockLocation.create({
            'name': self._value('virtual'), 'usage': 'view',
            'location_id': self.warehouse.view_location_id.id, 'company_id': self.company.id,
        })
        other = self.env['stock.warehouse'].create({
            'name': self._value('other-warehouse'),
            'code': ('V%04d' % (abs(hash(self._value('code'))) % 10000))[:5],
            'company_id': self.company.id,
        })
        values = {'warehouse_view_location_id': self.warehouse.view_location_id.id,
                  'company_id': self.company.id}
        domain = safe_eval(expression, values)
        results = StockLocation.search(domain)
        self.assertTrue((self.source | self.custody | nested) <= results)
        self.assertFalse((self.warehouse.view_location_id | virtual | other.lot_stock_id) & results)
        self.assertFalse(StockLocation.search(safe_eval(expression, dict(values, warehouse_view_location_id=False))))
        location.write({'location_id': self.custody.id})
        location.write({'location_id': nested.id})
        for invalid_location in (virtual, self.warehouse.view_location_id, other.lot_stock_id):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                location.write({'location_id': invalid_location.id})
        draft_same = self.env['cun.asset.environment'].new({
            'name': 'Prueba válida', 'company_id': self.company.id,
            'warehouse_id': self.warehouse.id, 'location_id': self.custody.id,
        })
        draft_same._onchange_location_warehouse()
        self.assertEqual(draft_same.location_id, self.custody)
        draft_same.warehouse_id = other
        draft_same._onchange_location_warehouse()
        self.assertFalse(draft_same.location_id)
        invalid = self.env['stock.location'].sudo().create({
            'name': self._value('ubicacion_ajena'), 'usage':'internal', 'company_id':self.company.id,
        })
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            location.write({'location_id':invalid.id})
        draft = self.env['cun.asset.environment'].new({
            'name':'Prueba', 'company_id':self.company.id, 'warehouse_id':self.warehouse.id,
            'location_id':invalid.id,
        })
        draft._onchange_location_warehouse()
        self.assertFalse(draft.location_id)

    def test_origin_change_clears_draft_lines_and_refreshes_choices(self):
        """Panel -> nuevo borrador -> otra sede, sin sustituir series silenciosamente."""
        other = self.env['stock.warehouse'].create({
            'name': self._value('origen-alternativo'),
            'code': ('O%04d' % (abs(hash(self._value('code'))) % 10000))[:5],
            'company_id': self.company.id,
        })
        first, second = self._product('serial'), self._product('serial')
        first_lot, second_lot = self._lot(first), self._lot(second)
        self._add_stock(first, 1, lot=first_lot)
        self._add_stock(second, 1, lot=second_lot, location=other.lot_stock_id)
        model = self.env['cun.asset.assignment'].with_user(self.employee_user)
        values = {'company_id': self.company.id, 'warehouse_id': self.warehouse.id,
                  'source_location_id': self.source.id, 'employee_id': self.employee.id,
                  'reason': self._value('cambiar-origen'),
                  'line_ids': [Command.create({'product_id': first.id, 'lot_id': first_lot.id, 'quantity': 1})]}
        draft = model.new(values)
        draft._onchange_warehouse_id()
        self.assertEqual(draft.line_ids.lot_id, first_lot)  # Inicialización desde el Panel
        draft.warehouse_id = other
        warning = draft._onchange_warehouse_id()
        self.assertTrue(warning.get('warning'))
        self.assertFalse(draft.line_ids)
        self.assertEqual(draft.source_location_id, other.lot_stock_id)
        self.assertIn(second, draft.available_product_ids)
        self.assertIn(second_lot, draft.available_lot_ids)
        self.assertNotIn(first, draft.available_product_ids)
        self.assertNotIn(first_lot, draft.available_lot_ids)
        # El mismo cambio por ORM sobre un borrador guardado libera su serie.
        saved = model.create(values)
        previous_line = saved.line_ids
        saved.write({'warehouse_id': other.id})
        self.assertFalse(saved.line_ids)
        self.assertFalse(previous_line.exists())
        self.assertEqual(saved.source_location_id, other.lot_stock_id)
        self.assertFalse(saved.delivery_picking_id)
        saved.write({'line_ids': [Command.create({'product_id': second.id, 'lot_id': second_lot.id})]})
        self.assertEqual(saved.line_ids.lot_id, second_lot)
        with self.assertRaises(UserError), self.env.cr.savepoint():
            saved.write({'line_ids': [Command.create({'product_id': first.id, 'lot_id': first_lot.id})]})
        with self.assertRaises(UserError), self.env.cr.savepoint():
            model.create(dict(values, warehouse_id=other.id, source_location_id=other.lot_stock_id.id))
        self.assertEqual(saved.line_ids.lot_id, second_lot)
        # La serie que se retiró de la selección vuelve a poder solicitarse.
        again = model.create(values)
        self.assertEqual(again.line_ids.lot_id, first_lot)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            again.line_ids.with_user(new_test_user(self.env, login=self._value('otro'),
                groups='cun_erp_asset_assignment.group_cun_asset_user',
                company_id=self.company.id, company_ids=[Command.set(self.company.ids)])).unlink()
        again.sudo().write({'state': 'approved'})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            again.with_user(self.employee_user).write({'warehouse_id': other.id})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            again.line_ids.with_user(self.employee_user).unlink()

    def test_origin_change_keeps_shared_destination(self):
        other = self.env['stock.warehouse'].create({
            'name': self._value('origen-compartido'),
            'code': ('S%04d' % (abs(hash(self._value('code'))) % 10000))[:5],
            'company_id': self.company.id,
        })
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1, lot=lot)
        environment = self._shared_environment()
        request = self._shared_request(environment, product, lot).with_user(self.employee_user)
        request.write({'warehouse_id': other.id, 'source_location_id': other.lot_stock_id.id,
                       'line_ids': [Command.clear()]})
        self.assertFalse(request.line_ids)
        self.assertEqual(request.warehouse_id, other)
        self.assertEqual(request.environment_id, environment)
        self.assertEqual(request.environment_warehouse_id, self.warehouse)
        self.assertFalse(request.custody_location_id)
        self.assertFalse(request.delivery_picking_id)

    def test_return_receive_wizard_native_transfer_and_damage(self):
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1, lot=lot)
        request = self._approved_request(product, lot=lot)
        self._deliver(request)
        key = request.delivery_s3_key
        self.env['cun.asset.return.select.wizard'].with_user(self.employee_user).create({
            'assignment_id':request.id, 'reason':'damage', 'item_ids':[Command.create({'assignment_line_id':request.line_ids.id,'selected':True})],
        }).action_confirm()
        case = request.return_child_ids
        action = request.with_user(self.manager).action_receive_return()
        self.assertEqual(action['target'], 'new')
        wizard = self.env['cun.asset.return.receive.wizard'].with_user(self.manager).browse(action['res_id'])
        self.assertTrue(wizard.exists())
        self.assertEqual(wizard.assignment_id, case)
        self.assertEqual(wizard.item_ids.assignment_line_id, case.line_ids)
        self.assertFalse(wizard.confirmed)
        admin_action = request.with_user(self.admin).action_receive_return()
        admin_wizard = self.env['cun.asset.return.receive.wizard'].with_user(self.admin).browse(admin_action['res_id'])
        self.assertEqual(admin_wizard.item_ids.assignment_line_id, case.line_ids)
        self.assertEqual(admin_wizard.create_uid, self.admin)
        with self.assertRaises(AccessError):
            request.with_user(self.employee_user).action_receive_return()
        wizard.write({'confirmed': True, 'item_ids': [Command.update(wizard.item_ids.id, {'condition':'damaged'})]})
        with self.assertRaises(UserError):
            wizard.action_confirm()
        wizard.item_ids.note = 'Carcasa rota durante uso.'
        wizard.action_confirm()
        self.assertEqual(case.state,'return_signature')
        self.assertEqual(case.return_picking_id.state,'done')
        self.assertEqual(case.line_ids.return_received_condition,'damaged')
        self.assertEqual(request.state,'assigned')
        self._finish_signatures(case,'return')
        self.assertEqual(request.state,'returned')
        self.assertEqual(request.delivery_s3_key,key)
        self.assertEqual(case.line_ids.registry_id.physical_state,'damaged')
        self.assertIn('Carcasa rota',request.line_ids.return_inspection_display)

    def test_individual_partial_return_restores_custody_header(self):
        first, second = self._product('serial'), self._product('serial')
        lot1, lot2 = self._lot(first), self._lot(second)
        self._add_stock(first, 1, lot1)
        self._add_stock(second, 1, lot2)
        request = self.env['cun.asset.assignment'].with_user(self.manager).create({
            'requester_id': self.employee_user.id, 'company_id': self.company.id,
            'employee_id': self.employee.id, 'warehouse_id': self.warehouse.id,
            'reason': 'Prueba devolución parcial',
            'line_ids': [Command.create({'product_id': p.id, 'lot_id': lot.id, 'quantity': 1})
                         for p, lot in ((first, lot1), (second, lot2))],
        })
        request.with_user(self.employee_user).action_submit()
        self._deliver(request)
        delivery_key = request.delivery_s3_key
        for index, lot in enumerate((lot1, lot2)):
            line = request.line_ids.filtered(lambda l: l.lot_id == lot)
            self.env['cun.asset.return.select.wizard'].with_user(self.employee_user).create({
                'assignment_id': request.id, 'reason': 'equipment_change',
                'item_ids': [Command.create({'assignment_line_id': line.id, 'selected': True})],
            }).action_confirm()
            case = line.return_case_id
            self.assertEqual(request.return_flow_stage, 'requested')
            action = request.with_user(self.manager).action_receive_return()
            wizard = self.env['cun.asset.return.receive.wizard'].with_user(self.manager).browse(action['res_id'])
            wizard.confirmed = True
            wizard.action_confirm()
            self.assertEqual(request.return_flow_stage, 'received')
            self._finish_signatures(case, 'return')
            self.assertEqual(case.return_flow_stage, 'done')
            self.assertTrue(case.return_s3_key)
            self.assertEqual(request.delivery_s3_key, delivery_key)
            self.assertEqual(request.state, 'assigned' if index == 0 else 'returned')
            self.assertEqual(request.return_flow_stage, False if index == 0 else 'done')
            self.assertEqual(request.with_user(self.employee_user).return_flow_stage,
                             False if index == 0 else 'done')
            if index == 0:
                remaining = request.line_ids.filtered(lambda l: l.lot_id == lot2)
                self.assertEqual(remaining.registry_id.custody_state, 'assigned')
                self.assertFalse(remaining.return_case_id)

    def test_return_receive_wizard_shared_mixed_conditions(self):
        first, second = self._product('serial'), self._product('serial')
        lot1, lot2 = self._lot(first), self._lot(second)
        self._add_stock(first, 1, lot1)
        self._add_stock(second, 1, lot2)
        request = self._shared_request(self._shared_environment(), first, lot1)
        request.write({'line_ids':[Command.create({'product_id':second.id,'lot_id':lot2.id,'quantity':1})]})
        request.with_user(self.employee_user).action_submit()
        request.action_prepare_delivery()
        request.write({'delivery_physical_note':'Verificación física de las series.'})
        request.action_confirm_delivery()
        self._accept_all_for_test(request)
        request.sudo().write({'delivery_company_signer_id':self.manager.id,'delivery_employee_signer_id':self.employee_user.id})
        self._finish_signatures(request,'delivery')
        self.env['cun.asset.return.select.wizard'].with_user(self.employee_user).create({
            'assignment_id':request.id, 'reason':'equipment_change', 'item_ids':[Command.create({'assignment_line_id':line.id,'selected':True}) for line in request.line_ids],
        }).action_confirm()
        case = request.return_child_ids
        action = request.with_user(self.admin).action_receive_return()
        wizard = self.env['cun.asset.return.receive.wizard'].with_user(self.admin).browse(action['res_id'])
        wizard.write({'confirmed': True, 'item_ids': [Command.update(item.id, {'condition':'damaged','note':'Pantalla rota'}) for item in wizard.item_ids if item.lot_id == lot1]})
        wizard.action_confirm()
        self.assertEqual(case.state,'return_signature')
        self.assertTrue(case.return_no_move)
        self._finish_signatures(case,'return')
        self.assertEqual(request.state,'returned')
        self.assertEqual(case.line_ids.filtered(lambda l:l.lot_id == lot1).registry_id.physical_state,'damaged')
        self.assertEqual(case.line_ids.filtered(lambda l:l.lot_id == lot2).registry_id.physical_state,'good')

    def test_hr_return_request_for_different_employee_and_role_boundaries(self):
        from lxml import etree
        hr_user = new_test_user(self.env, login=self._value('hr-requester-return'),
            groups='cun_erp_asset_assignment.group_cun_asset_user',
            company_id=self.company.id, company_ids=[Command.set(self.company.ids)])
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1, lot=lot)
        request = self.env['cun.asset.assignment'].with_user(self.manager).create({
            'requester_id': hr_user.id, 'employee_id': self.employee.id,
            'company_id':self.company.id, 'warehouse_id':self.warehouse.id,
            'reason':'Entrega para un tercero',
            'line_ids':[Command.create({'product_id':product.id,'lot_id':lot.id,'quantity':1})],
        })
        request.with_user(hr_user).action_submit()
        self._deliver(request)
        self.assertNotEqual(request.requester_id, request.employee_id.user_id)
        self.assertTrue(request.with_user(hr_user).has_returnable_lines)
        action = request.with_user(hr_user).action_open_return_wizard()
        self.assertEqual(action['context']['default_assignment_id'], request.id)
        model = self.env['cun.asset.return.select.wizard'].with_user(hr_user).with_context(**action['context'])
        defaults = model.default_get(['assignment_id','item_ids'])
        self.assertEqual(defaults['assignment_id'],request.id)
        wizard = model.create(dict(defaults, reason='employee_exit'))
        wizard.item_ids.selected = True
        result = wizard.action_confirm()
        self.assertEqual(result['res_id'],request.id)
        case = request.return_child_ids
        self.assertEqual(case.requester_id,hr_user)
        self.assertEqual(case.employee_id,self.employee)
        with self.assertRaises(AccessError):
            request.with_user(hr_user).action_receive_return()
        with self.assertRaises(AccessError):
            request.with_user(self.employee_user).action_open_return_wizard()
        receive = request.with_user(self.admin).action_receive_return()
        wiz = self.env['cun.asset.return.receive.wizard'].with_user(self.admin).browse(receive['res_id'])
        self.assertEqual(wiz.item_ids.assignment_line_id,case.line_ids)
        self.assertEqual(case.state,'return_requested')
        self.assertFalse(case.return_picking_id)
        arch = etree.fromstring(self.env.ref('cun_erp_asset_assignment.view_cun_asset_return_receive_wizard_form').arch_db.encode())
        self.assertEqual(arch.xpath("//field[@name='assignment_line_id']/@force_save"),['1'])

    def test_return_wizard_contextual_help(self):
        from lxml import etree
        receive = self.env['cun.asset.return.receive.wizard']
        items = self.env['cun.asset.return.receive.item']
        request = self.env['cun.asset.return.select.wizard']
        self.assertTrue(receive._fields['confirmed'].help)
        self.assertTrue(items._fields['condition'].help)
        self.assertTrue(items._fields['note'].help)
        self.assertTrue(request._fields['reason'].help)
        self.assertTrue(request._fields['select_all'].help)
        for xmlid in ('view_cun_asset_return_receive_wizard_form','view_cun_asset_return_select_wizard_form'):
            arch = etree.fromstring(self.env.ref('cun_erp_asset_assignment.' + xmlid).arch_db.encode())
            self.assertTrue(arch.xpath("//span[contains(@class, 'fa-question-circle')][@title]"))

    def _return_wizard_for_serial_177(self):
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1, lot)
        request = self._approved_request(product, lot=lot)
        self._deliver(request)
        self.env['cun.asset.return.select.wizard'].with_user(self.employee_user).create({
            'assignment_id': request.id, 'reason': 'equipment_change',
            'item_ids': [Command.create({'assignment_line_id': request.line_ids.id, 'selected': True})],
        }).action_confirm()
        case = request.return_child_ids
        action = request.with_user(self.manager).action_receive_return()
        wizard = self.env['cun.asset.return.receive.wizard'].with_user(self.manager).browse(action['res_id'])
        wizard.confirmed = True
        return product, lot, request, case, wizard

    def test_return_already_at_receiving_location_177(self):
        product, lot, request, case, wizard = self._return_wizard_for_serial_177()
        original_key = request.delivery_s3_key
        # Simulate an inventory position already regularized outside this addon.
        # These quant adjustments are only fixtures in the isolated test DB.
        self._add_stock(product, -1, lot, location=request.custody_location_id)
        self._add_stock(product, 1, lot, location=request.source_location_id)
        wizard.action_confirm()
        self.assertEqual(case.state, 'return_signature')
        self.assertTrue(case.return_no_move)
        self.assertFalse(case.return_picking_id)
        self.assertEqual(case.return_source_location_id, self.source)
        self.assertEqual(case.return_destination_location_id, self.source)
        self._finish_signatures(case, 'return')
        self.assertEqual(request.state, 'returned')
        self.assertEqual(request.delivery_s3_key, original_key)
        self.assertEqual(case.line_ids.registry_id.location_id, self.source)

    def test_return_actual_source_and_different_receiving_warehouse_177(self):
        product, lot, request, case, wizard = self._return_wizard_for_serial_177()
        other = self.env['stock.warehouse'].create({
            'name': self._value('receiving-warehouse'),
            'code': ('R%04d' % (abs(hash(self._value('receiving-code'))) % 10000))[:5],
            'company_id': self.company.id,
        })
        actual = self.env['stock.location'].create({
            'name': self._value('actual-custody'), 'usage': 'internal',
            'location_id': self.warehouse.view_location_id.id, 'company_id': self.company.id,
        })
        self._add_stock(product, -1, lot, location=request.custody_location_id)
        self._add_stock(product, 1, lot, location=actual)
        wizard.receiving_warehouse_id = other
        wizard.action_confirm()
        self.assertEqual(case.state, 'return_signature')
        self.assertEqual(case.return_picking_id.state, 'done')
        self.assertEqual(case.return_picking_id.location_id, actual)
        self.assertEqual(case.return_picking_id.location_dest_id, other.lot_stock_id)
        self.assertEqual(request.source_location_id, self.source)
        self._finish_signatures(case, 'return')
        self.assertEqual(case.line_ids.registry_id.location_id, other.lot_stock_id)
        self.assertEqual(request.state, 'returned')

    def test_return_missing_serial_does_not_create_stock_177(self):
        product, lot, request, case, wizard = self._return_wizard_for_serial_177()
        self._add_stock(product, -1, lot, location=request.custody_location_id)
        with self.assertRaisesRegex(UserError, 'unidad interna inequívoca'), self.env.cr.savepoint():
            wizard.action_confirm()
        self.assertEqual(case.state, 'return_requested')
        self.assertFalse(case.return_picking_id)
        self.assertEqual(request.state, 'assigned')

    def test_return_route_cannot_be_written_by_rpc_177(self):
        product, lot, request, case, wizard = self._return_wizard_for_serial_177()
        for actor in (self.employee_user, self.manager, self.admin):
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                case.with_user(actor).write({'return_destination_location_id': self.source.id})
        self.assertFalse(case.return_destination_location_id)

    def test_no_blue_banners_177(self):
        from lxml import etree
        for xmlid in ('view_cun_asset_assignment_form', 'view_cun_asset_location_config_form'):
            view = self.env.ref('cun_erp_asset_assignment.' + xmlid)
            arch = etree.fromstring(view.arch_db.encode())
            self.assertFalse(arch.xpath("//*[contains(@class, 'alert-info')]"))

    def test_return_nonresponse_and_late_receipt_178(self):
        product, lot, request, case, wizard = self._return_wizard_for_serial_177()
        self.assertEqual(request.return_flow_stage, 'requested')
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            case.with_user(self.employee_user)._record_nonreturn('No presentó el equipo')
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            case.with_user(self.manager).write({'nonreturn_reason': 'Alteración RPC'})
        case.with_user(self.manager)._record_nonreturn('No presentó el equipo')
        self.assertEqual(request.return_flow_stage, 'nonreturn')
        self.assertEqual(request.line_ids.return_line_status, 'nonreturn')
        self.assertEqual(case.state, 'return_requested')
        self.assertFalse(case.return_picking_id)
        self.assertEqual(request.line_ids.registry_id.custody_state, 'assigned')
        with self.assertRaises(UserError), self.env.cr.savepoint():
            request.with_user(self.manager).action_issue_technology_clearance()
        wizard.action_confirm()
        self.assertEqual(request.return_flow_stage, 'received')
        self.assertEqual(request.with_user(self.manager).return_company_to_sign, 1)
        self.assertTrue(case.nonreturn_at)
        self._finish_signatures(case, 'return')
        self.assertEqual(request.return_flow_stage, 'done')
        self.assertFalse(request.with_user(self.manager).return_company_to_sign)
        request.with_user(self.manager)._clearance_blockers()

    def test_clearance_requires_all_employee_assets_178(self):
        product, lot, request, case, wizard = self._return_wizard_for_serial_177()
        wizard.action_confirm()
        self._finish_signatures(case, 'return')
        request.with_user(self.manager)._clearance_blockers()
        product2 = self._product('serial')
        lot2 = self._lot(product2)
        self._add_stock(product2, 1, lot2)
        other = self._approved_request(product2, lot=lot2)
        self.assertEqual(other.employee_id, request.employee_id)
        with self.assertRaises(UserError), self.env.cr.savepoint():
            request.with_user(self.manager)._clearance_blockers()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            request.with_user(self.employee_user).action_issue_technology_clearance()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            request.with_user(self.manager).write({'clearance_at': fields.Datetime.now()})

    def test_clearance_issue_archives_and_is_idempotent_178(self):
        from odoo.addons.cun_erp_asset_assignment.models.asset_return_closure import CunS3Service
        product, lot, request, case, wizard = self._return_wizard_for_serial_177()
        wizard.action_confirm()
        self._finish_signatures(case, 'return')
        with patch.object(type(self.env['ir.actions.report']), '_render_qweb_pdf', return_value=(b'%PDF-test', 'pdf')), \
                patch.object(CunS3Service, 'opaque_entity_id', return_value='entity'), \
                patch.object(CunS3Service, 'build_cun_object_key', return_value='key'), \
                patch.object(CunS3Service, 'upload_bytes', return_value={'fileName':'key','bucket':'bucket'}) as upload:
            action = request.with_user(self.manager).action_issue_technology_clearance()
            self.assertEqual(action['type'], 'ir.actions.act_window')
            self.assertEqual(action['target'], 'new')
            self.assertEqual(action['res_model'], 'cun.asset.document.preview.wizard')
            viewer = self.env[action['res_model']].with_user(self.manager).browse(action['res_id'])
            self.assertEqual(viewer.phase, 'clearance')
            self.assertEqual(viewer.preview_url, '/cun/activos/paz-y-salvo/%s' % request.id)
            self.assertTrue(request.clearance_at)
            self.assertEqual(request.clearance_by, self.manager)
            self.assertEqual(request.sudo().clearance_key, 'key')
            request.with_user(self.manager).action_issue_technology_clearance()
            self.assertEqual(upload.call_count, 1)

    def test_individual_destination_from_another_warehouse_182(self):
        """La sede destino no sustituye al empleado ni cambia el tipo de custodia."""
        other = self.env['stock.warehouse'].create({
            'name': self._value('individual-destination'),
            'code': ('I%04d' % (abs(hash(self._value('individual-code'))) % 10000))[:5],
            'company_id': self.company.id,
        })
        destination = self.env['cun.asset.environment'].sudo().create({
            'name': self._value('individual-room'), 'company_id': self.company.id,
            'warehouse_id': other.id, 'location_id': other.lot_stock_id.id,
        })
        config = self.env['cun.asset.location.config'].sudo()._ensure_for_warehouse(other)
        config.write({'notification_user_ids': [Command.set(self.admin.ids)]})
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1, lot)
        request = self.env['cun.asset.assignment'].with_user(self.employee_user).create({
            'company_id': self.company.id, 'warehouse_id': self.warehouse.id,
            'source_location_id': self.source.id, 'employee_id': self.employee.id,
            'assignment_type': 'individual', 'environment_id': destination.id,
            'reason': 'Entrega individual a una sala',
            'line_ids': [Command.create({'product_id': product.id, 'lot_id': lot.id, 'quantity': 1})],
        })
        self.assertFalse(request.warehouse_shared)
        self.assertEqual(request.employee_id, self.employee)
        self.assertEqual(request.environment_warehouse_id, other)
        self.assertEqual(request.environment_location_id, other.lot_stock_id)
        request.action_submit()
        self.assertEqual(request.destination_warehouse_id, other)
        self.assertEqual(set(request._transfer_notification_users().ids), set((self.manager | self.admin).ids))
        request = request.with_user(self.manager)
        request.action_prepare_delivery()
        self.assertEqual(request.delivery_picking_id.location_id, self.source)
        self.assertEqual(request.delivery_picking_id.location_dest_id, other.lot_stock_id)
        self._validate_picking(request, request.delivery_picking_id)
        request.action_confirm_delivery()
        self._finish_signatures(request, 'delivery')
        self.assertEqual(request.state, 'assigned')
        registry = request.line_ids.registry_id
        self.assertEqual(registry.employee_id, self.employee)
        self.assertEqual(registry.assignment_type, 'individual')
        self.assertFalse(registry.warehouse_custodian_id)
        self.assertEqual(registry.environment_id, destination)
        self.assertEqual(registry.location_id, other.lot_stock_id)
        for viewer in (self.manager, self.employee_user):
            rows = self.env['cun.asset.dashboard'].with_user(viewer).get_data()['rows']
            row = next(r for r in rows if r['lot_id'] == lot.id)
            self.assertEqual(row['environment'], destination.name)
            self.assertEqual(row['warehouse_id'], other.id)
            self.assertEqual(row['location_id'], other.lot_stock_id.id)
            self.assertEqual(row['state'], 'assigned')
        wizard = self.env['cun.asset.return.select.wizard'].with_user(self.employee_user).create({
            'assignment_id': request.id, 'reason': 'equipment_change',
            'item_ids': [Command.create({'assignment_line_id': request.line_ids.id, 'selected': True})],
        })
        wizard.action_confirm()
        child = request.line_ids.return_case_id.with_user(self.manager)
        self.assertEqual(child.environment_id, destination)
        child.write({'return_condition': 'good'})
        child.action_prepare_return()
        self.assertEqual(child.return_picking_id.location_id, other.lot_stock_id)
        self.assertEqual(child.return_picking_id.location_dest_id, self.source)
        self._validate_picking(child, child.return_picking_id)
        child.action_confirm_return()
        self._finish_signatures(child, 'return')
        self.assertEqual(request.state, 'returned')
        self.assertFalse(registry.environment_id)
        self.assertFalse(registry.employee_id)
        self.assertEqual(registry.location_id, self.source)

    def test_individual_destination_same_location_182(self):
        product = self._product('serial')
        lot = self._lot(product)
        self._add_stock(product, 1, lot)
        destination = self._shared_environment(self.source)
        request = self.env['cun.asset.assignment'].with_user(self.manager).create({
            'company_id': self.company.id, 'warehouse_id': self.warehouse.id,
            'source_location_id': self.source.id, 'requester_id': self.employee_user.id,
            'employee_id': self.employee.id, 'environment_id': destination.id,
            'reason': 'Entrega en la misma ubicación física',
            'line_ids': [Command.create({'product_id': product.id, 'lot_id': lot.id, 'quantity': 1})],
        })
        request.action_submit()
        request.action_prepare_delivery()
        self.assertTrue(request.delivery_no_move)
        self.assertFalse(request.delivery_picking_id)
        request.write({'delivery_physical_note': 'Verificación física de la serie en la sala.'})
        request.action_confirm_delivery()
        self._finish_signatures(request, 'delivery')
        self.assertEqual(request.state, 'assigned')
        self.assertEqual(request.line_ids.registry_id.employee_id, self.employee)
        self.assertEqual(request.line_ids.registry_id.location_id, self.source)
        rows = self.env['cun.asset.dashboard'].with_user(self.manager).get_data()['rows']
        row = next(r for r in rows if r['lot_id'] == lot.id)
        self.assertEqual(row['available_qty'], 0)
        self.assertEqual(row['environment'], destination.name)

    def test_assignment_destination_view_order_182(self):
        from lxml import etree
        view = self.env.ref('cun_erp_asset_assignment.view_cun_asset_assignment_form')
        arch = etree.fromstring(view.arch_db.encode())
        group = arch.xpath("//group[@string='Datos de la solicitud']")[0]
        names = [field.get('name') for field in group.xpath('./field')]
        self.assertEqual(names[names.index('warehouse_id') + 1], 'source_location_id')
        field = group.xpath("./field[@name='environment_id']")[0]
        self.assertFalse(field.get('invisible'))
        self.assertEqual(field.get('required'), "assignment_type == 'shared'")
