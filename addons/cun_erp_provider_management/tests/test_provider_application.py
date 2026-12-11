import base64
from datetime import timedelta
from unittest.mock import Mock, patch

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase


class TestCunErpProviderApplication(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Application = cls.env["cun.erp.provider.application"]
        cls.approver = cls.env.ref(
            "cun_erp_provider_management.group_cun_erp_provider_approver"
        )
        cls.identification_type = cls.env["l10n_latam.identification.type"].search(
            [("l10n_co_document_code", "=", "national_citizen_id")],
            limit=1,
        )
        cls.nit_identification_type = cls.env["l10n_latam.identification.type"].search(
            [("l10n_co_document_code", "=", "rut")],
            limit=1,
        )
        cls.sector = cls.env.ref("cun_erp_provider_management.economic_sector_s1")
        cls.category = cls.env.ref("cun_erp_provider_management.provider_category_tec")
        cls.subcategory = cls.env.ref(
            "cun_erp_provider_management.provider_subcategory_software_aplicaciones"
        )
        cls.city = cls.env["res.city"].search([], limit=1)
        cls.state = cls.city.state_id
        cls.country = cls.state.country_id
        cls.bank = cls.env["res.bank"].search(
            [("cun_financial_portal_bank_id", "=", "1")], limit=1,
        )
        # La instalación ya no precarga bancos: preparar un banco de prueba
        # solamente dentro de la transacción del test, no como dato del addon.
        if not cls.bank:
            cls.bank = cls.env["res.bank"].create({
                "name": "Banco QA CUN",
                "cun_financial_portal_bank_id": "1",
                "cun_is_financial_portal_bank": True,
            })

    def _vals(self, vat="900123456"):
        return {
            "identification_type_id": self.identification_type.id,
            "vat": vat,
            "is_company": True,
            "provider_name": "Proveedor CUN",
            "email": "proveedor@example.com",
            "phone": "3001234567",
            "street": "Calle 1 # 2-3",
            "country_id": self.country.id,
            "state_id": self.state.id,
            "city_id": self.city.id,
            "economic_sector_id": self.sector.id,
            "category_ids": [(6, 0, [self.subcategory.id])],
            "major_contributor": "no",
            "self_retainer": "no",
            "tax_company_type": "Común",
            "vat_regime": "Común",
            "bank_id": self.bank.id,
            "bank_account_number": "102030405060",
            "bank_account_type": "Ahorros",
            "bank_account_name": "JUAN PEREZ",
        }

    def _create_required_documents(self, application, bank_reference_date=None):
        bank_reference_date = bank_reference_date or fields.Date.context_today(self.env.user)
        Document = self.env["cun.erp.provider.document"]
        for document_type, filename, expedition_date in [
            ("rut", "rut.pdf", False),
            ("identity", "documento_identidad.pdf", False),
            ("bank_reference", "referencia_bancaria.pdf", bank_reference_date),
        ]:
            Document.create(
                {
                    "application_id": application.id,
                    "document_type": document_type,
                    "storage_key": f"{application.vat}/{document_type}.PDF",
                    "filename": filename,
                    "mime_type": "application/pdf",
                    "size": 100,
                    "expedition_date": expedition_date,
                    "upload_state": "uploaded",
                    "uploaded_at": fields.Datetime.now(),
                }
            )

    def _submit_without_external_notifications(self, application):
        if not application.document_ids:
            self._create_required_documents(application)
        with patch.object(
            type(application),
            "_schedule_approver_activities",
            return_value=True,
        ), patch.object(
            type(application),
            "_send_submission_email",
            return_value=True,
        ):
            application.action_submit()

    def test_nit_cannot_be_natural_person(self):
        vals = self._vals("213123432-1")
        vals.update(
            {
                "identification_type_id": self.nit_identification_type.id,
                "is_company": False,
            }
        )
        application = self.Application.create(vals)
        self._create_required_documents(application)

        with self.assertRaises(ValidationError):
            application._validate_submission_completeness()

        self.assertEqual(application.state, "draft")

    def test_short_nit_is_rejected_before_submission(self):
        vals = self._vals("46545654")
        vals.update(
            {
                "identification_type_id": self.nit_identification_type.id,
                "is_company": True,
            }
        )
        application = self.Application.create(vals)
        self._create_required_documents(application)

        with self.assertRaises(ValidationError):
            application._validate_submission_completeness()

        self.assertEqual(application.state, "draft")

    def test_nit_without_dv_is_normalized_before_submission(self):
        vals = self._vals("213123432")
        vals.update(
            {
                "identification_type_id": self.nit_identification_type.id,
                "is_company": True,
            }
        )
        application = self.Application.create(vals)
        self._create_required_documents(application)

        application._validate_submission_completeness()

        self.assertEqual(application.vat, "213123432-1")

    def test_valid_nit_with_dv_is_preserved(self):
        vals = self._vals("213123432-1")
        vals.update(
            {
                "identification_type_id": self.nit_identification_type.id,
                "is_company": True,
            }
        )
        application = self.Application.create(vals)
        self._create_required_documents(application)

        application._validate_submission_completeness()

        self.assertEqual(application.vat, "213123432-1")

    def test_citizen_id_format_is_validated(self):
        vals = self._vals("012345")
        vals["is_company"] = False
        application = self.Application.create(vals)
        self._create_required_documents(application)

        with self.assertRaises(ValidationError):
            application._validate_submission_completeness()

    def test_public_identification_validation_does_not_create_application(self):
        country = self.env.ref("base.co")
        before = self.Application.search_count([])

        result = self.Application.cun_public_validate_identification(
            identification_type_id=self.identification_type.id,
            vat="44556677",
            is_company=False,
            company_id=self.env.company.id,
            country_id=country.id,
        )

        self.assertEqual(result["status"], "available")
        self.assertEqual(result["normalized_vat"], "44556677")
        self.assertEqual(self.Application.search_count([]), before)

    def test_public_identification_detects_in_process_application(self):
        country = self.env.ref("base.co")
        application = self.Application.create(
            {
                "identification_type_id": self.identification_type.id,
                "vat": "44556678",
                "is_company": False,
                "company_id": self.env.company.id,
                "country_id": country.id,
                "provider_name": "Proceso existente",
                "email": "proceso@example.com",
                "economic_sector_id": self.economic_sector.id,
                "phone": "3000000000",
                "street": "Calle 1",
                "state": "sent",
            }
        )

        result = self.Application.cun_public_validate_identification(
            identification_type_id=self.identification_type.id,
            vat="44556678",
            is_company=False,
            company_id=self.env.company.id,
            country_id=country.id,
        )

        self.assertEqual(result["status"], "in_process")
        self.assertEqual(result["application_id"], application.id)

    def test_partner_company_type_uses_nit_as_source_of_truth(self):
        vals = self._vals("213123432-1")
        vals.update(
            {
                "identification_type_id": self.nit_identification_type.id,
                "is_company": True,
            }
        )
        application = self.Application.create(vals)
        self.assertTrue(application._partner_is_company_from_identification())

    def test_partner_company_type_uses_cc_as_source_of_truth(self):
        vals = self._vals("1054658891")
        vals.update(
            {
                "identification_type_id": self.identification_type.id,
                # Even if a malformed/imported record says company, CC wins.
                "is_company": True,
            }
        )
        application = self.Application.create(vals)
        self.assertFalse(application._partner_is_company_from_identification())

    def test_partner_not_cun_provider_without_approved_application(self):
        partner = self.env["res.partner"].create(
            {
                "name": "Portal normal",
                "email": "portal.normal@example.com",
                "vat": "1054658891",
                "supplier_rank": 1,
                "cun_economic_sector_id": self.economic_sector.id,
            }
        )
        self.assertFalse(partner.cun_is_approved_provider)

    def test_partner_is_cun_provider_with_matching_approved_application(self):
        partner = self.env["res.partner"].create(
            {
                "name": "Proveedor CUN",
                "email": "proveedor.cun@example.com",
                "vat": "1054658891",
                "supplier_rank": 1,
            }
        )
        application = self.Application.create(
            {
                **self._vals("1054658891"),
                "email": "proveedor.cun@example.com",
                "state": "approved",
            }
        )
        self.assertEqual(application.state, "approved")
        self.assertTrue(partner.cun_is_approved_provider)

    def test_partner_not_cun_provider_when_email_does_not_match(self):
        partner = self.env["res.partner"].create(
            {
                "name": "Otro portal",
                "email": "otro@example.com",
                "vat": "1054658891",
                "supplier_rank": 1,
            }
        )
        self.Application.create(
            {
                **self._vals("1054658891"),
                "email": "proveedor.real@example.com",
                "state": "approved",
            }
        )
        self.assertFalse(partner.cun_is_approved_provider)

    def test_change_request_only_one_active_per_partner(self):
        partner = self.env["res.partner"].create(
            {
                "name": "Proveedor cambios",
                "email": "cambios@example.com",
                "vat": "1054658891",
                "supplier_rank": 1,
            }
        )
        application = self.Application.create(
            {
                **self._vals("1054658891"),
                "email": "cambios@example.com",
                "state": "approved",
            }
        )
        Change = self.env["cun.erp.provider.change.request"]
        Change.create(
            {
                "partner_id": partner.id,
                "application_id": application.id,
            }
        )
        with self.assertRaises(Exception):
            Change.create(
                {
                    "partner_id": partner.id,
                    "application_id": application.id,
                }
            )

    def test_change_request_can_include_multiple_blocks(self):
        partner = self.env["res.partner"].create(
            {
                "name": "Proveedor cambios 2",
                "email": "cambios2@example.com",
                "vat": "1054658892",
                "supplier_rank": 1,
            }
        )
        application = self.Application.create(
            {
                **self._vals("1054658892"),
                "email": "cambios2@example.com",
                "state": "approved",
            }
        )
        change = self.env["cun.erp.provider.change.request"].create(
            {
                "partner_id": partner.id,
                "application_id": application.id,
                "change_categories": True,
                "change_tax": True,
            }
        )
        self.assertTrue(change.change_categories)
        self.assertTrue(change.change_tax)

    def test_migration_can_reuse_approved_application_when_email_changed(self):
        application = self.Application.create(
            {
                **self._vals("1054658891"),
                "email": "correo.anterior@example.com",
                "state": "approved",
            }
        )
        self.assertEqual(application.state, "approved")

        same_identity = self.Application.search(
            [
                ("identification_type_id", "=", application.identification_type_id.id),
                ("vat", "=", application.vat),
                ("country_id", "=", application.country_id.id),
                ("state", "=", "approved"),
            ],
            limit=1,
        )
        self.assertEqual(same_identity, application)

    def test_draft_sequence_and_relations(self):
        application = self.Application.create(self._vals())
        self.assertEqual(application.name, "CUN-PROV-00001")
        self.assertEqual(application.state, "draft")
        self.assertEqual(application.economic_sector_id, self.sector)
        self.assertEqual(application.category_ids, self.subcategory)
        self.assertFalse(self.env["res.partner"].search([("vat", "=", "900123456")]))

    def test_person_type_ui_is_consistent_with_is_company(self):
        legal = self.Application.create(self._vals("900123450"))
        self.assertEqual(legal.provider_person_type, "legal")
        self.assertTrue(legal.is_company)

        natural_vals = self._vals("123456789")
        natural_vals["is_company"] = False
        natural = self.Application.create(natural_vals)
        self.assertEqual(natural.provider_person_type, "natural")
        self.assertFalse(natural.is_company)

        natural.write({"provider_person_type": "legal"})
        self.assertTrue(natural.is_company)
        self.assertEqual(natural.provider_person_type, "legal")

    def test_workflow_and_timestamps(self):
        application = self.Application.create(self._vals())
        self._submit_without_external_notifications(application)
        self.assertEqual(application.state, "sent")
        self.assertTrue(application.submitted_at)
        application.action_start_review()
        self.assertEqual(application.state, "under_review")
        self.assertTrue(application.review_started_at)
        with self.assertRaises(UserError):
            self.Application.create(self._vals("900123456"))

    def test_invalid_transitions_and_rejection_reason(self):
        application = self.Application.create(self._vals())
        with self.assertRaises(UserError):
            application.action_start_review()
        self._submit_without_external_notifications(application)
        with self.assertRaises(UserError):
            application.action_reject("No")
        application.action_start_review()
        with self.assertRaises(ValidationError):
            application.action_reject("")

    def test_rejection_wizard_requires_reason_and_rejects(self):
        application = self.Application.create(self._vals("900123453"))
        self._submit_without_external_notifications(application)
        application.action_start_review()

        action = application.action_open_reject_wizard()
        self.assertEqual(
            action["res_model"],
            "cun.erp.provider.rejection.wizard",
        )
        self.assertEqual(action["target"], "new")

        wizard = self.env["cun.erp.provider.rejection.wizard"].create(
            {
                "application_id": application.id,
                "rejection_reason": "Documentación incompleta",
            }
        )

        with patch.object(
            type(self.env["mail.template"]),
            "send_mail",
            return_value=999,
        ):
            wizard.action_confirm_reject()

        self.assertEqual(application.state, "rejected")
        self.assertEqual(
            application.rejection_reason,
            "Documentación incompleta",
        )
        self.assertTrue(application.rejected_at)
        self.assertEqual(application.rejected_by_id, self.env.user)

    def test_rejection_allows_new_application_and_email_error_is_retryable(self):
        application = self.Application.create(self._vals())
        self._submit_without_external_notifications(application)
        application.action_start_review()
        with patch.object(type(self.env["mail.template"]), "send_mail", side_effect=RuntimeError("SMTP down")):
            application.action_reject("Información incompleta")
        self.assertEqual(application.state, "rejected")
        self.assertEqual(application.rejection_email_state, "error")
        self.assertIn("SMTP down", application.rejection_email_error)
        second = self.Application.create(self._vals())
        self.assertNotEqual(application, second)
        self.assertEqual(application.rejected_by_id, self.env.user)
        self.assertTrue(application.rejected_at)

    def test_submit_notifies_all_active_approvers_and_creates_activities(self):
        group = self.env.ref(
            "cun_erp_provider_management.group_cun_erp_provider_approver"
        )
        user_1 = self.env["res.users"].create(
            {
                "name": "Aprobador Uno",
                "login": "approver.one@example.com",
                "email": "approver.one@example.com",
                "group_ids": [(4, group.id)],
            }
        )
        user_2 = self.env["res.users"].create(
            {
                "name": "Aprobador Dos",
                "login": "approver.two@example.com",
                "email": "approver.two@example.com",
                "group_ids": [(4, group.id)],
            }
        )
        application = self.Application.create(self._vals("900123451"))
        self._create_required_documents(application)

        with patch.object(
            type(self.env["mail.template"]),
            "send_mail",
            return_value=999,
        ) as mocked_send:
            application.action_submit()

        self.assertEqual(application.state, "sent")
        self.assertEqual(application.submission_email_state, "sent")
        self.assertEqual(application.submission_activity_state, "created")
        self.assertTrue(application.submission_email_sent_at)

        activities = application.activity_ids.filtered(
            lambda activity: activity.user_id in (user_1 | user_2)
        )
        self.assertEqual(len(activities), 2)

        email_values = mocked_send.call_args.kwargs["email_values"]
        recipients = set(
            email.strip()
            for email in email_values["email_to"].split(",")
            if email.strip()
        )
        self.assertIn("approver.one@example.com", recipients)
        self.assertIn("approver.two@example.com", recipients)

    def test_submit_email_failure_does_not_revert_sent_state(self):
        group = self.env.ref(
            "cun_erp_provider_management.group_cun_erp_provider_approver"
        )
        self.env["res.users"].create(
            {
                "name": "Aprobador SMTP",
                "login": "approver.smtp@example.com",
                "email": "approver.smtp@example.com",
                "group_ids": [(4, group.id)],
            }
        )
        application = self.Application.create(self._vals("900123452"))
        self._create_required_documents(application)

        with patch.object(
            type(self.env["mail.template"]),
            "send_mail",
            side_effect=RuntimeError("SMTP down"),
        ):
            application.action_submit()

        self.assertEqual(application.state, "sent")
        self.assertEqual(application.submission_email_state, "error")
        self.assertIn("SMTP down", application.submission_email_error)
        self.assertEqual(application.submission_activity_state, "created")

    def test_submit_requires_complete_tax_bank_and_subcategory(self):
        vals = self._vals("900123454")
        vals["bank_account_number"] = False
        application = self.Application.create(vals)

        with self.assertRaises(ValidationError):
            self._submit_without_external_notifications(application)

        self.assertEqual(application.state, "draft")

    def test_parent_category_cannot_be_used_for_submission(self):
        vals = self._vals("900123455")
        vals["category_ids"] = [(6, 0, [self.category.id])]
        application = self.Application.create(vals)

        with self.assertRaises(ValidationError):
            self._submit_without_external_notifications(application)

        self.assertEqual(application.state, "draft")

    def test_bank_catalog_is_mapped_without_duplicates(self):
        # La carga del catálogo es manual: solo comprobar que el banco de
        # prueba es válido, sin exigir 9/33 bancos precargados al instalar.
        banks = self.env["res.bank"].with_context(active_test=False).search(
            [("cun_financial_portal_bank_id", "=", "1")]
        )
        self.assertEqual(len(banks), 1)
        self.assertEqual(banks.id, self.bank.id)
        self.assertTrue(self.bank.cun_is_financial_portal_bank)

    def test_only_rejected_application_can_be_archived(self):
        application = self.Application.create(self._vals("900123457"))

        with self.assertRaises(UserError):
            application.action_archive()

        self._submit_without_external_notifications(application)
        application.action_start_review()
        with patch.object(
            type(self.env["mail.template"]),
            "send_mail",
            return_value=999,
        ):
            application.action_reject("Prueba de archivo")

        application.action_archive()
        self.assertFalse(application.active)

        application.with_context(active_test=False).action_unarchive()
        self.assertTrue(application.active)

    def test_submit_requires_three_uploaded_documents(self):
        application = self.Application.create(self._vals("900123458"))
        with self.assertRaises(ValidationError):
            application._validate_submission_completeness()

    def test_bank_reference_must_be_recent(self):
        application = self.Application.create(self._vals("900123459"))
        old_date = fields.Date.context_today(self.env.user) - timedelta(days=31)
        Document = self.env["cun.erp.provider.document"]
        Document.create(
            {
                "application_id": application.id,
                "document_type": "rut",
                "storage_key": "rut",
                "filename": "rut.pdf",
                "mime_type": "application/pdf",
                "size": 100,
                "upload_state": "uploaded",
                "uploaded_at": fields.Datetime.now(),
            }
        )
        Document.create(
            {
                "application_id": application.id,
                "document_type": "identity",
                "storage_key": "identity",
                "filename": "identity.pdf",
                "mime_type": "application/pdf",
                "size": 100,
                "upload_state": "uploaded",
                "uploaded_at": fields.Datetime.now(),
            }
        )
        with self.assertRaises(ValidationError):
            Document.create(
                {
                    "application_id": application.id,
                    "document_type": "bank_reference",
                    "storage_key": "bank",
                    "filename": "bank.pdf",
                    "mime_type": "application/pdf",
                    "size": 100,
                    "expedition_date": old_date,
                    "upload_state": "uploaded",
                    "uploaded_at": fields.Datetime.now(),
                }
            )

    def test_document_upload_wizard_rejects_non_pdf(self):
        application = self.Application.create(self._vals("900123460"))
        wizard = self.env["cun.erp.provider.document.upload.wizard"].create(
            {
                "application_id": application.id,
                "document_type": "rut",
                "filename": "archivo.txt",
                "file_data": base64.b64encode(b"not a pdf"),
            }
        )
        with self.assertRaises(ValidationError):
            wizard.action_upload()

    def test_document_upload_wizard_stores_only_metadata_after_s3_upload(self):
        application = self.Application.create(self._vals("900123461"))
        pdf = b"%PDF-1.4\n% CUN test\n"
        wizard = self.env["cun.erp.provider.document.upload.wizard"].create(
            {
                "application_id": application.id,
                "document_type": "rut",
                "filename": "rut.pdf",
                "file_data": base64.b64encode(pdf),
            }
        )

        response = Mock()
        response.status_code = 201
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "message": "Archivo subido correctamente",
            "fileName": "RUT_20260820_212437.PDF",
            "bucket": "cun-experience",
        }

        with patch(
            "odoo.addons.cun_erp_provider_management.wizard."
            "cun_erp_provider_document_upload_wizard.requests.post",
            return_value=response,
        ):
            wizard.action_upload()

        document = self.env["cun.erp.provider.document"].search(
            [
                ("application_id", "=", application.id),
                ("document_type", "=", "rut"),
            ]
        )
        self.assertEqual(len(document), 1)
        self.assertEqual(document.filename, "rut.pdf")
        self.assertEqual(document.storage_key, "RUT_20260820_212437.PDF")
        self.assertEqual(document.s3_bucket, "cun-experience")
        self.assertTrue(document.s3_custom_name)
        self.assertEqual(document.size, len(pdf))
        self.assertEqual(document.upload_state, "uploaded")
        self.assertFalse(
            self.env["ir.attachment"].search_count(
                [
                    ("res_model", "=", "cun.erp.provider.application"),
                    ("res_id", "=", application.id),
                    ("name", "=", "rut.pdf"),
                ]
            )
        )

    def test_document_view_uses_exact_s3_key_and_presigned_url(self):
        application = self.Application.create(self._vals("900123462"))
        document = self.env["cun.erp.provider.document"].create(
            {
                "application_id": application.id,
                "document_type": "rut",
                "storage_key": "RUT_20260820_212437.PDF",
                "s3_bucket": "cun-experience",
                "filename": "rut.pdf",
                "mime_type": "application/pdf",
                "size": 100,
                "upload_state": "uploaded",
                "uploaded_at": fields.Datetime.now(),
            }
        )

        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "url": "https://example-s3.invalid/presigned-rut.pdf",
            "expiresIn": "360",
        }

        with patch(
            "odoo.addons.cun_erp_provider_management.models."
            "cun_erp_provider_document.requests.get",
            return_value=response,
        ) as mocked_get:
            action = document.action_view_pdf()

        self.assertEqual(action["type"], "ir.actions.act_url")
        self.assertEqual(
            action["url"],
            "https://example-s3.invalid/presigned-rut.pdf",
        )
        self.assertEqual(action["target"], "new")
        self.assertEqual(
            mocked_get.call_args.kwargs["params"]["key"],
            "RUT_20260820_212437.PDF",
        )
        self.assertEqual(
            mocked_get.call_args.kwargs["params"]["expiresIn"],
            360,
        )

    def test_backfill_uses_file_name_from_previous_s3_response(self):
        application = self.Application.create(self._vals("900123463"))
        document = self.env["cun.erp.provider.document"].create(
            {
                "application_id": application.id,
                "document_type": "rut",
                "storage_key": "900123463/RUT_20260820.PDF",
                "filename": "rut.pdf",
                "mime_type": "application/pdf",
                "size": 100,
                "upload_state": "uploaded",
                "uploaded_at": fields.Datetime.now(),
                "s3_response_data": {
                    "message": "Archivo subido correctamente",
                    "fileName": "RUT_20260820_212500.PDF",
                    "bucket": "cun-experience",
                },
            }
        )

        self.env["cun.erp.provider.document"].cun_backfill_s3_metadata()

        self.assertEqual(
            document.storage_key,
            "RUT_20260820_212500.PDF",
        )
        self.assertEqual(
            document.s3_custom_name,
            "900123463/RUT_20260820.PDF",
        )
        self.assertEqual(document.s3_bucket, "cun-experience")

    def test_partner_existing_does_not_block_application(self):
        self.env["res.partner"].create({"name": "Existing", "vat": "900123456"})
        application = self.Application.create(self._vals())
        self.assertEqual(application.state, "draft")

    def test_partner_fields_and_json_snapshot(self):
        partner = self.env["res.partner"].create(
            {
                "name": "Snapshot",
                "cun_financial_portal_source_data": {"fk_code_document_type": "NIT"},
            }
        )
        self.assertEqual(partner.cun_sync_state, "not_synced")
        self.assertEqual(partner.cun_financial_portal_source_data["fk_code_document_type"], "NIT")

    def test_initial_catalogs(self):
        self.assertEqual(self.env["cun.erp.economic.sector"].search_count([]), 4)
        self.assertEqual(
            self.env["res.partner.category"].search_count([("cun_is_provider_category", "=", True)]),
            42,
        )
        software = self.env.ref(
            "cun_erp_provider_management.provider_subcategory_software_aplicaciones"
        )
        self.assertEqual(software.parent_id, self.category)
        self.assertEqual(software.cun_external_id, 1)
        self.assertFalse(software.cun_external_code)
        self.assertNotIn("action_approve", dir(self.Application))
