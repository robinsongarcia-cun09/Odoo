from odoo import api, models


class IrActionsReport(models.Model):
    _inherit = "ir.actions.report"

    @api.model
    def _build_wkhtmltopdf_args(
        self,
        paperformat_id,
        landscape,
        specific_paperformat_args=None,
        set_viewport_size=False,
    ):
        """Force UTF-8 only for CUN purchase-act PDFs.

        Odoo serializes the report body as UTF-8 before invoking wkhtmltopdf. On
        some wkhtmltopdf/Windows combinations the binary guesses another source
        encoding unless --encoding is explicit, producing mojibake such as
        ``IdentificaciÃ³n`` or ``$Â 625.000,00``.

        The context flag keeps this workaround isolated to the CUN Acta report;
        standard Odoo reports are left untouched.
        """
        args = super()._build_wkhtmltopdf_args(
            paperformat_id,
            landscape,
            specific_paperformat_args=specific_paperformat_args,
            set_viewport_size=set_viewport_size,
        )
        if self.env.context.get("cun_force_utf8_wkhtml"):
            # Avoid duplicate --encoding if another addon already added one.
            if "--encoding" not in args:
                args.extend(["--encoding", "utf-8"])
        return args
