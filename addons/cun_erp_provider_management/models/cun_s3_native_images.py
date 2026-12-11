import logging

from odoo import api, models

from ..services.managed_image_service import CunManagedImageService

_logger = logging.getLogger(__name__)


class ProductTemplateCunS3Image(models.Model):
    _inherit = "product.template"

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if not self.env.context.get("cun_skip_s3_native_image_sync"):
            for record, vals in zip(records, vals_list):
                if "image_1920" in vals and vals.get("image_1920"):
                    CunManagedImageService.sync(record)
        return records

    def write(self, vals):
        result = super().write(vals)
        if (
            "image_1920" in vals
            and not self.env.context.get("cun_skip_s3_native_image_sync")
        ):
            for record in self:
                CunManagedImageService.sync(record)
        return result


class ProductProductCunS3Image(models.Model):
    _inherit = "product.product"

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if not self.env.context.get("cun_skip_s3_native_image_sync"):
            for record, vals in zip(records, vals_list):
                if (
                    ("image_1920" in vals and vals.get("image_1920"))
                    or ("image_variant_1920" in vals and vals.get("image_variant_1920"))
                ):
                    CunManagedImageService.sync(record)
        return records

    def write(self, vals):
        result = super().write(vals)
        if (
            {"image_1920", "image_variant_1920"} & set(vals)
            and not self.env.context.get("cun_skip_s3_native_image_sync")
        ):
            for record in self:
                CunManagedImageService.sync(record)
        return result


class HrEmployeeCunS3Image(models.Model):
    _inherit = "hr.employee"

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if not self.env.context.get("cun_skip_s3_native_image_sync"):
            for record, vals in zip(records, vals_list):
                if "image_1920" in vals and vals.get("image_1920"):
                    CunManagedImageService.sync(record)
        return records

    def write(self, vals):
        result = super().write(vals)
        if (
            "image_1920" in vals
            and not self.env.context.get("cun_skip_s3_native_image_sync")
        ):
            for record in self:
                CunManagedImageService.sync(record)
        return result
