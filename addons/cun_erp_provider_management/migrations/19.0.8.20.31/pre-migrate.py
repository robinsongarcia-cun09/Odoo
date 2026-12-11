# -*- coding: utf-8 -*-
"""Retirar los flujos no definidos sin borrar datos empresariales históricos.

Se ejecuta ANTES de cargar la versión que deja de registrar esos modelos.
Solo afecta metadatos técnicos del addon: vistas, menús, acciones y permisos.
Las tablas de negocio anteriores permanecen intactas para una futura migración.
"""
from odoo import api, SUPERUSER_ID

MODULE = 'cun_erp_provider_management'
# Protección ante datos históricos que Odoo pudiera limpiar al desregistrar los modelos.
LEGACY_TABLES = (
    'cun_site_receipt', 'cun_site_receipt_line',
    'cun_stock_distribution', 'cun_stock_distribution_line',
    'cun_site_fund_execution', 'cun_asset_custody',
)
MENU_IDS = (
    'cun_contract_dossier_menu',
    'cun_site_receipt_menu',
    'cun_stock_distribution_menu',
    'cun_fund_execution_menu',
    'cun_asset_custody_menu',
)
VIEWS = (
    'cun_site_receipt_tree', 'cun_site_receipt_form',
    'cun_stock_distribution_list', 'cun_stock_distribution_form',
    'cun_fund_stock_location_inherit', 'cun_fund_execution_list',
    'cun_asset_custody_list', 'cun_asset_custody_form',
    'cun_site_receipt_sign_page', 'cun_site_receipt_signed',
)
ACTIONS = (
    'cun_contract_dossier_action', 'cun_site_receipt_action',
    'cun_stock_distribution_action', 'cun_fund_execution_action',
    'cun_asset_custody_action',
)
ACCESS = (
    'access_cun_site_receipt_purchase', 'access_cun_site_receipt_line_purchase',
    'access_cun_site_receipt_internal', 'access_cun_site_receipt_line_internal',
    'access_cun_site_fund_execution_manager', 'access_cun_asset_custody_manager',
    'access_cun_stock_distribution_purchase', 'access_cun_stock_distribution_line_purchase',
)
OTHER = ('cun_site_receipt_sequence',)


def _unlink_xmlid(env, name, expected_model):
    imd = env['ir.model.data'].sudo().search([
        ('module', '=', MODULE), ('name', '=', name), ('model', '=', expected_model),
    ], limit=1)
    if not imd:
        return
    rec = env[expected_model].sudo().browse(imd.res_id).exists()
    if rec:
        rec.unlink()
    else:
        imd.unlink()


def migrate(cr, version):
    if not version:
        return
    # No permitir la sustitución de modelos con registros existentes sin un
    # plan de archivado/migración validado. No se ejecuta ningún DROP ni DELETE
    # sobre datos de negocio.
    occupied = []
    for table in LEGACY_TABLES:
        cr.execute('SELECT to_regclass(%s)', (table,))
        if not cr.fetchone()[0]:
            continue
        # Los nombres de tabla son constantes locales, nunca entrada externa.
        cr.execute('SELECT EXISTS (SELECT 1 FROM "' + table + '" LIMIT 1)')
        if cr.fetchone()[0]:
            occupied.append(table)
    if occupied:
        raise RuntimeError(
            'No se puede retirar la funcionalidad CUN sin revisar datos previos: '
            + ', '.join(occupied)
            + '. Exporte o migre los registros en una copia de seguridad antes de actualizar.'
        )
    env = api.Environment(cr, SUPERUSER_ID, {})
    # Menús antes de sus acciones, vistas antes de desregistrar modelos.
    for name in MENU_IDS:
        _unlink_xmlid(env, name, 'ir.ui.menu')
    for name in VIEWS:
        _unlink_xmlid(env, name, 'ir.ui.view')
    for name in ACTIONS:
        _unlink_xmlid(env, name, 'ir.actions.act_window')
    for name in ACCESS:
        _unlink_xmlid(env, name, 'ir.model.access')
    for name in OTHER:
        _unlink_xmlid(env, name, 'ir.sequence')
