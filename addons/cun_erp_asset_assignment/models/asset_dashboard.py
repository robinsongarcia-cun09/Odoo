"""Panel patrimonial CUN: lectura del inventario real, sin copiar quants ni fabricar activos.

Los métodos de este modelo abstracto devuelven únicamente datos funcionales y
verifican el rol CUN y las compañías autorizadas ANTES de realizar búsquedas sudo.
"""
from .asset_assignment import ACTIVE_CUSTODY_STATES, PENDING_REQUEST_STATES

from odoo import api, models, _
from odoo.exceptions import AccessError


class CunAssetDashboard(models.AbstractModel):
    _name = 'cun.asset.dashboard'
    _description = 'Panel de existencias y asignaciones CUN'

    @api.model
    def get_data(self):
        user = self.env.user
        is_manager = user.has_group('cun_erp_asset_assignment.group_cun_asset_manager')
        if not user.has_group('cun_erp_asset_assignment.group_cun_asset_user'):
            raise AccessError(_('No tiene permisos de Asignación de Activos CUN.'))

        companies = self.env.companies
        company_ids = companies.ids
        Warehouse = self.env['stock.warehouse'].sudo()
        warehouses = Warehouse.search([('company_id', 'in', company_ids)])
        # La ubicación principal representa las existencias disponibles; su
        # jerarquía NO incluye bienes bajo custodia en una ubicación separada.
        roots = [(w, w.view_location_id.parent_path or '') for w in warehouses]
        roots.sort(key=lambda pair: len(pair[1]), reverse=True)

        def find_warehouse(location):
            path = location.parent_path or ''
            for wh, root_path in roots:
                if root_path and path.startswith(root_path):
                    return wh
            return False

        def in_stock_area(warehouse, location):
            stock_path = warehouse.lot_stock_id.parent_path if warehouse else ''
            return bool(stock_path and (location.parent_path or '').startswith(stock_path))

        Registry = self.env['cun.asset.registry'].sudo().with_context(active_test=False)
        registries = Registry.search([
            ('company_id', 'in', company_ids),
            ('custody_state', '=', 'assigned'),
        ], limit=12000)
        # Solo un registro por unidad serializada; los activos no serializados
        # históricos se identifican por su registro patrimonial separado.
        by_serial = {}
        for reg in registries:
            if reg.lot_id and reg.product_id.tracking == 'serial':
                by_serial[(reg.company_id.id, reg.product_id.id, reg.lot_id.id)] = reg

        # La solicitud en borrador también compromete la serie. Esto impide
        # ofrecerla otra vez desde el panel antes de que llegue a Almacén.
        active_lines = self.env['cun.asset.assignment.line'].sudo().search([
            ('company_id', 'in', company_ids),
            ('lot_id', '!=', False),
            ('assignment_id.state', 'in', ACTIVE_CUSTODY_STATES), ('return_case_id', '=', False), ('receipt_status', '!=', 'rejected'),
        ], limit=16000)
        pending_by_serial = {}
        for line in active_lines:
            key = (line.company_id.id, line.product_id.id, line.lot_id.id)
            pending_by_serial[key] = line.assignment_id

        # El compromiso se detecta con sudo, pero la navegación se autoriza
        # mediante una sola búsqueda ORM con el usuario real (incluye borradores).
        linked_ids = set(active_lines.mapped('assignment_id').ids)
        linked_ids.update(registries.mapped('assignment_line_id.assignment_id').ids)
        linked_ids.update(self.env['cun.asset.assignment'].sudo().browse(list(linked_ids)).mapped('return_parent_id').ids)
        readable_assignments = self.env['cun.asset.assignment'].search([
            ('id', 'in', list(linked_ids)), ('company_id', 'in', company_ids),
        ])
        readable_names = {req.id: req.name for req in readable_assignments}

        # La consulta de solicitudes respeta las reglas de acceso nativas. No depende
        # de quants ni de los límites del listado patrimonial.
        pending_requests = self.env['cun.asset.assignment'].search([
            ('company_id', 'in', company_ids), ('state', 'in', PENDING_REQUEST_STATES),
        ])
        pending_ids = set(pending_requests.ids)
        pending_info = []
        for req in pending_requests:
            # Solo se exponen los datos funcionales de solicitudes legibles.
            pending_info.append({
                'id': req.id, 'root_id': req.return_parent_id.id or req.id, 'name': req.return_parent_id.name or req.name, 'company_id': req.company_id.id,
                'warehouse_id': req.warehouse_id.id or False,
                'site': req.warehouse_id.name or 'Sin sede',
                'location': req.source_location_id.complete_name or '',
                'custodian': ((req.receiver_name or '') + ' / ' + req.environment_id.name) if req.assignment_type == 'shared' and req.environment_id else (req.receiver_name or ''),
                'assignment_type':req.assignment_type, 'environment':req.environment_id.name or '',
                'lines': [{
                    'product_id': line.product_id.id, 'lot_id': line.lot_id.id or False,
                    'product': line.product_id.display_name,
                    'reference': line.product_id.default_code or '',
                    'serial': line.lot_id.name or '', 'plaque': line.patrimonial_code or '',
                    'category': line.product_id.categ_id.complete_name or '',
                } for line in req.line_ids.filtered(lambda l:l.receipt_status != 'rejected')],
            })
        rows = {}
        Quants = self.env['stock.quant'].sudo()
        # La lectura no realiza movimientos ni ajustes de existencias.
        quants = Quants.search([
            ('company_id', 'in', company_ids),
            ('location_id.usage', '=', 'internal'),
            ('quantity', '>', 0),
            ('product_id.is_storable', '=', True),
            ('lot_id', '!=', False),
        ], limit=12001, order='id')
        truncated = len(quants) > 12000
        visible_quants = quants[:12000]
        # También conservar condiciones físicas de bienes no asignados.
        for reg in Registry.search([
            ('company_id', 'in', company_ids), ('lot_id', 'in', visible_quants.lot_id.ids),
            ('custody_state', '!=', 'assigned'), ('product_id.tracking', '=', 'serial'),
        ], order='id desc'):
            by_serial.setdefault((reg.company_id.id, reg.product_id.id, reg.lot_id.id), reg)
        condition_labels = dict(Registry._fields['physical_state'].selection)
        for quant in visible_quants:
            product, lot, location = quant.product_id, quant.lot_id, quant.location_id
            company = quant.company_id or location.company_id
            if not company or company.id not in company_ids:
                continue
            wh = find_warehouse(location)
            reg = by_serial.get((company.id, product.id, lot.id))
            if not wh and reg and reg.assignment_line_id:
                wh = reg.assignment_line_id.assignment_id._custody_warehouse()
            # Agrupar por serie y ubicación: dos ubicaciones para una misma serie
            # se mantienen visibles para detectar una posible inconsistencia.
            key = ('quant', company.id, product.id, lot.id, location.id)
            qty = float(quant.quantity)
            reserved = max(0.0, float(quant.reserved_quantity))
            assigned = bool(reg and reg.custody_state == 'assigned')
            pending = pending_by_serial.get((company.id, product.id, lot.id))
            physical_state = reg.physical_state if reg else 'unknown'
            condition = condition_labels.get(physical_state, 'Sin evaluar')
            if assigned:
                state, label = 'assigned', 'Asignado'
            elif physical_state in ('damaged', 'repair'):
                state, label = 'maintenance', 'Reparación / daño'
            elif pending:
                state, label = ('pending', 'Solicitud pendiente') if pending.state in PENDING_REQUEST_STATES else ('reserved', 'Comprometido en borrador')
            elif wh and in_stock_area(wh, location) and qty - reserved > 0:
                state, label = 'available', 'Disponible'
            else:
                state, label = 'reserved', 'No disponible'
            linked_request = pending or (reg.assignment_line_id.assignment_id if assigned and reg.assignment_line_id else False)
            linked_id = linked_request.id if linked_request and linked_request.id in readable_names else False
            if linked_id and linked_request.return_parent_id.id in readable_names:
                linked_id = linked_request.return_parent_id.id
            row = rows.setdefault(key, {
                'key': '-'.join(str(n) for n in key),
                'registry_id': reg.id if reg else False,
                'assignment_id': linked_id,
                'assignment_name': readable_names.get(linked_id, ''),
                'pending_request_id': pending.id if pending and pending.id in pending_ids else False,
                'lot_id': lot.id, 'product_id': product.id,
                'product': product.display_name, 'reference': product.default_code or '',
                'serial': lot.name, 'tracking': product.tracking,
                'plaque': reg.patrimonial_code if reg else '',
                'category': product.categ_id.complete_name or '',
                'company_id': company.id, 'company': company.name,
                'warehouse_id': wh.id if wh else False,
                'location_id': location.id,
                'site': wh.name if wh else 'Ubicación sin almacén',
                'location': location.complete_name,
                'state': state, 'state_label': label,
                'condition': condition, 'physical_state': physical_state,
                'custodian': (((reg.warehouse_custodian_id.name or reg.employee_id.sudo().name or '') + ' / ' + reg.environment_id.name) if reg.assignment_type == 'shared' and reg.environment_id else reg.employee_id.name) if reg and is_manager else '',
                'assignment_type': pending.assignment_type if pending and (is_manager or pending.requester_id == user) else (reg.assignment_type if reg and reg.custody_state == 'assigned' and is_manager else ''), 'environment': (reg.environment_id.name or '') if assigned and reg and (is_manager or linked_id) else ((pending.environment_id.name or '') if not assigned and pending and pending.id in readable_names else ''),
                'quantity': 0.0, 'available_qty': 0.0, 'assigned_qty': 0.0,
                'reasons': [],
            })
            row['quantity'] += qty
            if assigned:
                row['assigned_qty'] += qty
            if state == 'available':
                row['available_qty'] += max(0.0, qty - reserved)
            if not row['plaque']:
                if 'Sin placa institucional' not in row['reasons']:
                    row['reasons'].append('Sin placa institucional')
            if assigned:
                row['reasons'].append('Custodia vigente')
            elif pending:
                row['reasons'].append('Solicitud activa: %s' % pending.name if pending.id in readable_names else 'Serie comprometida')
            elif reserved > 0:
                row['reasons'].append('Unidades reservadas')
            elif not wh or not in_stock_area(wh, location):
                row['reasons'].append('Fuera de existencias disponibles')
            if product.tracking == 'serial' and qty != 1:
                row['reasons'].append('Verificar cantidad por serie')

        # Custodias históricas sin quant no se presentan como existencias
        # físicas. Se muestran separadamente como pendientes de conciliación.
        registered = {(row['company_id'], row['product_id'], row['lot_id']) for row in rows.values()}
        for reg in registries:
            identity = (reg.company_id.id, reg.product_id.id, reg.lot_id.id if reg.lot_id else False)
            if reg.lot_id and identity in registered:
                continue
            wh = find_warehouse(reg.location_id) or (reg.assignment_line_id.assignment_id._custody_warehouse() if reg.assignment_line_id else False)
            if not reg.lot_id and not reg.patrimonial_code:
                # No se puede inventar una identidad individual a partir de un
                # registro agrupado sin serie ni placa.
                continue
            historical_request = reg.assignment_line_id.assignment_id
            historical_id = historical_request.id if historical_request.id in readable_names else False
            if historical_id and historical_request.return_parent_id.id in readable_names:
                historical_id = historical_request.return_parent_id.id
            rows[('historical', reg.id)] = {
                'key': 'historical-%s' % reg.id,
                'registry_id': reg.id,
                'assignment_id': historical_id,
                'assignment_name': readable_names.get(historical_id, ''),
                'pending_request_id': (reg.assignment_line_id.assignment_id.id
                    if reg.assignment_line_id and reg.assignment_line_id.assignment_id.id in pending_ids else False),
                'lot_id': reg.lot_id.id or False,
                'product_id': reg.product_id.id, 'product': reg.product_id.display_name,
                'reference': reg.product_id.default_code or '',
                'serial': reg.lot_id.name if reg.lot_id else '',
                'tracking': reg.product_id.tracking,
                'plaque': reg.patrimonial_code or '',
                'category': reg.product_id.categ_id.complete_name or '',
                'company_id': reg.company_id.id, 'company': reg.company_id.name,
                'warehouse_id': wh.id if wh else False,
                'location_id': reg.location_id.id or False,
                'site': wh.name if wh else 'Sede por identificar',
                'location': reg.location_id.complete_name,
                'state': 'assigned', 'state_label': 'Asignado',
                'condition': condition_labels.get(reg.physical_state, 'Sin evaluar'),
                'custodian': (((reg.warehouse_custodian_id.name or reg.employee_id.sudo().name or '') + ' / ' + reg.environment_id.name) if reg.assignment_type == 'shared' and reg.environment_id else reg.employee_id.name) if is_manager else '',
                'assignment_type':reg.assignment_type, 'environment': (reg.environment_id.name or '') if is_manager or historical_id else '',
                'physical_state': reg.physical_state,
                'quantity': float(reg.quantity) if reg.inventory_reconciled else 0.0,
                'available_qty': 0.0, 'assigned_qty': float(reg.quantity),
                'reasons': ['Custodia vigente'] + ([] if reg.inventory_reconciled else ['Pendiente de conciliación']),
            }

        all_rows = list(rows.values())
        # Los resultados se limitan a los datos que el usuario puede consultar
        # dentro de compañías autorizadas. No se devuelven precios ni facturas.
        all_rows.sort(key=lambda r: (r['site'], r['product'], r['serial'], r['key']))
        return {
            'rows': all_rows,
            'pending_requests': pending_info,
            'can_manage': is_manager,
            'can_open_product': user.has_group('cun_erp_asset_assignment.group_cun_asset_admin'),
            'current_company_id': self.env.company.id,
            'companies': [{'id': c.id, 'name': c.name} for c in companies],
            'warehouses': [{'id': w.id, 'name': w.name, 'company_id': w.company_id.id} for w in warehouses],
            'truncated': truncated,
        }
