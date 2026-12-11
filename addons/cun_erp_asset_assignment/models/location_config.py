"""Configuracion administrable de almacenes y ubicaciones de custodia."""

import re

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


class CunAssetLocationConfig(models.Model):
    _name = 'cun.asset.location.config'
    _description = 'Configuracion de ubicaciones para custodia CUN'
    _order = 'is_default desc, company_id, warehouse_id'
    _check_company_auto = True

    name = fields.Char(string='Configuración de sede', compute='_compute_name', store=True)
    active = fields.Boolean(string='Activo', default=True)
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, default=lambda self: self.env.company,
        index=True,
    )
    warehouse_id = fields.Many2one(
        'stock.warehouse', string='Almacén', required=True, check_company=True,
        domain="[('company_id', '=', company_id)]",
    )
    source_location_id = fields.Many2one(
        'stock.location', string='Ubicación origen de inventario', required=True,
        check_company=True,
        domain="[('usage', '=', 'internal'), '|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help='Ubicacion interna desde la que se entregan y a la que regresan los bienes.',
    )
    custody_location_id = fields.Many2one(
        'stock.location', string='Ubicación técnica de bienes entregados', check_company=True,
        domain="[('usage', '=', 'internal'), '|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help='Ubicacion interna que representa los bienes entregados a colaboradores.',
    )
    custody_location_name = fields.Char(
        string='Nombre para crear la ubicación', required=True,
        default=lambda self: _('Custodia de activos'),
        help='Nombre administrable utilizado solo si se crea una ubicacion nueva.',
    )
    notification_user_ids = fields.Many2many(
        'res.users', 'cun_asset_config_mail_user_rel', 'config_id', 'user_id',
        string='Responsables de almacén',
        groups='cun_erp_asset_assignment.group_cun_asset_admin',
        domain="[('active', '=', True), ('share', '=', False), ('company_ids', 'in', [company_id])]",
        help='Solo reciben los usuarios seleccionados, incluidos los administradores si se añaden. '
             'Sin un responsable válido se bloquean los envíos a Almacén.',
    )
    notification_email_summary = fields.Text(
        string='Correos de destino', compute='_compute_notification_email_summary',
        groups='cun_erp_asset_assignment.group_cun_asset_admin',
        help='Vista de los correos actuales de los usuarios; no se almacenan copias de las direcciones.',
    )
    is_default = fields.Boolean(
        string='Predeterminada para la compañía', default=False,
        help='Se usa automaticamente en solicitudes nuevas. Solo puede existir una por compania.',
    )

    _company_warehouse_unique = models.Constraint(
        'unique(company_id, warehouse_id)',
        'Solo puede existir una configuracion de custodia por almacen y compania.',
    )

    @api.depends('warehouse_id', 'company_id')
    def _compute_name(self):
        for config in self:
            config.name = '%s - %s' % (
                config.company_id.display_name or _('Sin compañía'),
                config.warehouse_id.display_name or _('Sin almacén'),
            )

    @api.model
    def _default_warehouse(self):
        return self.env['stock.warehouse'].search([
            ('company_id', '=', self.env.company.id),
        ], limit=1)

    @api.model
    def default_get(self, field_list):
        values = super().default_get(field_list)
        warehouse = self._default_warehouse()
        if warehouse:
            if 'warehouse_id' in field_list:
                values.setdefault('warehouse_id', warehouse.id)
            if 'source_location_id' in field_list:
                values.setdefault('source_location_id', warehouse.lot_stock_id.id)
        return values

    @api.onchange('warehouse_id')
    def _onchange_warehouse_id(self):
        if self.warehouse_id:
            self.company_id = self.warehouse_id.company_id
            self.source_location_id = self.warehouse_id.lot_stock_id
            if self.custody_location_id and (
                self.custody_location_id.company_id
                and self.custody_location_id.company_id != self.company_id
            ):
                self.custody_location_id = False

    @api.model
    def _notification_address(self, user):
        """Una sola dirección de usuario, nunca una lista de destinatarios."""
        address = (user.partner_id.email or user.email or '').strip()
        return address if re.fullmatch(r'[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+', address) else False

    def _is_notification_user_eligible(self, user):
        self.ensure_one()
        return bool(
            user.active and not user.share and self.company_id in user.company_ids
            and user.has_group('cun_erp_asset_assignment.group_cun_asset_manager')
            and self._notification_address(user)
        )

    def _eligible_notification_users(self):
        self.ensure_one()
        config = self.sudo().with_context(active_test=False)
        if not config.active:
            return config.env['res.users']
        return config.notification_user_ids.filtered(config._is_notification_user_eligible)

    @api.depends('notification_user_ids', 'notification_user_ids.name',
                 'notification_user_ids.email', 'notification_user_ids.active',
                 'notification_user_ids.company_ids', 'notification_user_ids.group_ids',
                 'company_id', 'active')
    def _compute_notification_email_summary(self):
        for config in self:
            current = config.sudo().with_context(active_test=False)
            rows = []
            for user in current.notification_user_ids.sorted('name'):
                address = current._notification_address(user) or _('Sin correo válido')
                status = '' if current.active and current._is_notification_user_eligible(user) else _(' (no elegible para envío)')
                rows.append('%s — %s%s' % (user.name, address, status))
            config.notification_email_summary = '\n'.join(rows) or _('Sin responsables configurados')

    @api.constrains('notification_user_ids', 'company_id')
    def _check_notification_user_company(self):
        for config in self.sudo().with_context(active_test=False):
            for user in config.notification_user_ids:
                if not config._is_notification_user_eligible(user):
                    raise ValidationError(_(
                        'El responsable %s debe ser un gestor o administrador de activos activo, '
                        'interno, autorizado para la compañía y con un correo válido.'
                    ) % user.display_name)

    @api.constrains('is_default', 'company_id', 'active')
    def _check_single_default(self):
        for config in self.filtered(lambda item: item.active and item.is_default):
            duplicate = self.search_count([
                ('id', '!=', config.id),
                ('company_id', '=', config.company_id.id),
                ('active', '=', True),
                ('is_default', '=', True),
            ])
            if duplicate:
                raise ValidationError(_(
                    'Solo puede existir una configuracion predeterminada por compania.'
                ))

    @api.constrains(
        'company_id', 'warehouse_id', 'source_location_id', 'custody_location_id'
    )
    def _check_locations(self):
        for config in self:
            if config.warehouse_id.company_id != config.company_id:
                raise ValidationError(_('El almacen debe pertenecer a la compania configurada.'))
            for location in config.source_location_id | config.custody_location_id:
                if location.usage != 'internal':
                    raise ValidationError(_('Las ubicaciones de custodia deben ser internas.'))
                if location.company_id and location.company_id != config.company_id:
                    raise ValidationError(_('La ubicacion pertenece a otra compania.'))
            source = config.source_location_id
            custody = config.custody_location_id
            if source and custody:
                if source == custody:
                    raise ValidationError(_(
                        'La ubicacion disponible y la ubicacion de custodia deben ser diferentes.'
                    ))
                # Una ubicación hija de Existencias sigue siendo parte del stock
                # disponible al calcular las cantidades en jerarquía.
                source_path = (source.parent_path or '').split('/')
                custody_path = (custody.parent_path or '').split('/')
                if str(source.id) in custody_path or str(custody.id) in source_path:
                    raise ValidationError(_(
                        'La custodia no puede estar dentro de Existencias ni ser su ubicación padre. '
                        'Seleccione ubicaciones internas en ramas separadas del almacén.'
                    ))

    @api.model
    def _get_default_for_company(self, company):
        """Devuelve una configuracion inequívoca sin depender de IDs locales."""
        configs = self.search([
            ('company_id', '=', company.id), ('active', '=', True),
        ])
        default = configs.filtered('is_default')
        if len(default) == 1:
            return default
        if not default and len(configs) == 1:
            return configs
        return self.browse()

    @api.model
    def _ensure_for_warehouse(self, warehouse):
        """Configuración técnica automática por sede, sin pasos para RR. HH.

        Mantiene bienes entregados fuera de Existencias, usando una ubicación
        INTERNA hermana (no hija) del stock del almacén. Nunca crea quants,
        ajustes de inventario, facturas o traslados.
        """
        warehouse.ensure_one()
        company = warehouse.company_id
        if not company or warehouse.company_id.id not in self.env.companies.ids and not self.env.su:
            raise AccessError(_('No tiene acceso a la compañía del almacén.'))
        Configuration = self.sudo().with_company(company).with_context(active_test=False)
        config = Configuration.search([
            ('warehouse_id', '=', warehouse.id), ('company_id', '=', company.id),
        ], limit=1)
        if not warehouse.lot_stock_id:
            raise ValidationError(_(
                'La sede %s no tiene una ubicación de existencias configurada en Inventario.'
            ) % warehouse.display_name)
        if not config:
            config = Configuration.create({
                'company_id': company.id,
                'warehouse_id': warehouse.id,
                'source_location_id': warehouse.lot_stock_id.id,
                'custody_location_name': _('Bienes entregados a colaboradores'),
                'active': True,
            })
        if not config.custody_location_id:
            config.action_ensure_custody_location()
        config._check_locations()
        return config

    def _require_admin(self):
        if not self.env.su and not self.env.user.has_group(
            'cun_erp_asset_assignment.group_cun_asset_admin'
        ):
            raise AccessError(_('Solo el administrador de activos CUN puede modificar la configuración.'))
        self.check_access('write')

    def action_ensure_custody_location(self):
        """Encuentra o crea de forma idempotente la ubicacion administrada."""
        self._require_admin()
        for config in self:
            source = config.source_location_id or config.warehouse_id.lot_stock_id
            custody = config.custody_location_id
            Location = self.env['stock.location'].sudo().with_company(config.company_id)
            parent = config.warehouse_id.view_location_id or source.location_id
            if not parent or parent.usage != 'view':
                raise ValidationError(_(
                    'El almacén no dispone de una ubicación virtual padre segura. '
                    'Configure manualmente una ubicación de custodia fuera de Existencias.'
                ))
            if not custody:
                custody = Location.search([
                    ('name', '=', config.custody_location_name),
                    ('location_id', '=', parent.id),
                    ('usage', '=', 'internal'),
                    '|', ('company_id', '=', False),
                    ('company_id', '=', config.company_id.id),
                ], limit=1)
            if not custody:
                custody = Location.create({
                    'name': config.custody_location_name,
                    'location_id': parent.id,
                    'usage': 'internal',
                    'company_id': config.company_id.id,
                })
            config.write({
                'source_location_id': source.id,
                'custody_location_id': custody.id,
            })
            config._check_locations()
        return True

    def action_set_default(self):
        self._require_admin()
        for config in self:
            others = self.search([
                ('id', '!=', config.id),
                ('company_id', '=', config.company_id.id),
                ('is_default', '=', True),
            ])
            others.write({'is_default': False})
            config.write({'is_default': True, 'active': True})
        return True
