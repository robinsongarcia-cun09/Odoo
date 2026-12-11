"""Extensión CUN de res.bank sin cargas automáticas del catálogo.

Protege la creación por formulario/importación CUN. Los registros existentes,
su estado activo y las cuentas bancarias asociadas se conservan intactos.
"""
import re
import unicodedata

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


def _cun_bank_exact_name(value):
    """Normaliza tildes, puntuación y espacios, sin equiparar bancos distintos."""
    text = unicodedata.normalize('NFKD', str(value or ''))
    text = ''.join(c for c in text if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9]+', ' ', text.lower())).strip()


class ResBank(models.Model):
    _inherit = 'res.bank'

    cun_is_financial_portal_bank = fields.Boolean(
        string='Disponible en Portal CUN', default=False, index=True,
        help='Solo controla la visibilidad en el portal, no archiva el banco de Odoo.',
    )
    cun_financial_portal_bank_id = fields.Char(
        string='ID Portal Financiero CUN', index=True, copy=False,
        help='Identificador histórico. No es el ID de la tabla res.bank.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Previene duplicados solo si la creación procede del catálogo CUN.

        Las escrituras/modificaciones normales no son interceptadas; otras
        aplicaciones conservan el comportamiento nativo de res.bank.
        """
        portal_context = bool(self.env.context.get('default_cun_is_financial_portal_bank'))
        checking = [vals for vals in vals_list if (
            portal_context
            or 'cun_is_financial_portal_bank' in vals
            or 'cun_financial_portal_bank_id' in vals
        )]
        if checking:
            banks = self.sudo().with_context(active_test=False).search([])
            existing_names = {}
            existing_legacy = {}
            for bank in banks:
                key = _cun_bank_exact_name(bank.name)
                if key:
                    existing_names.setdefault(key, (bank.id, bank.name))
                legacy = str(bank.cun_financial_portal_bank_id or '').strip()
                if legacy:
                    existing_legacy.setdefault(legacy, (bank.id, bank.name))
            batch_names, batch_legacy = set(), set()
            for vals in checking:
                name = str(vals.get('name') or '').strip()
                key = _cun_bank_exact_name(name)
                legacy = str(vals.get('cun_financial_portal_bank_id') or '').strip()
                if key and key in existing_names:
                    duplicate_id, duplicate_name = existing_names[key]
                    raise ValidationError(_(
                        "Banco duplicado: '%(name)s' ya existe en res.bank como "
                        "'%(other)s' (ID %(id)s). Reutilice ese registro en vez de importarlo."
                    ) % {'name': name, 'other': duplicate_name, 'id': duplicate_id})
                if legacy and legacy in existing_legacy:
                    duplicate_id, duplicate_name = existing_legacy[legacy]
                    raise ValidationError(_(
                        "ID histórico duplicado '%(code)s': ya pertenece a "
                        "'%(name)s' (ID %(id)s)."
                    ) % {'code': legacy, 'name': duplicate_name, 'id': duplicate_id})
                if (key and key in batch_names) or (legacy and legacy in batch_legacy):
                    raise ValidationError(_(
                        "El archivo contiene un nombre o identificador bancario repetido: '%s'."
                    ) % name)
                if key:
                    batch_names.add(key)
                if legacy:
                    batch_legacy.add(legacy)
        return super().create(vals_list)
