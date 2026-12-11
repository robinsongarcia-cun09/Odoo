{
    'name': 'CUN - Asignación y Custodia de Activos',
    'summary': 'Solicitudes, entrega, devolución y custodia con Contabilidad nativa',
    'description': '''
CUN — Asignación y Custodia de Activos

Gestión de activos institucionales individuales y de uso compartido, desde la solicitud hasta la entrega y devolución. En uso compartido la custodia corresponde a Almacén y la firma receptora al solicitante.

FUNCIONALIDADES
- Usuarios autorizados solicitan equipos para colaboradores de la compañía.
- Ubicaciones de destino vinculadas a Inventario en asignaciones individuales y compartidas, sin cambiar el custodio según el tipo.
- Selección de sede / almacén y productos existentes en Inventario.
- Entrega física registrada con transferencias nativas de Odoo.
- Acta de entrega con firma del responsable CUN y del colaborador.
- Firma manuscrita presencial supervisada para colaboradores sin usuario interno.
- Acta de devolución con motivo, estado físico y firmas.
- Firma segura en portal mediante enlace sin usuario de Odoo, incluso para empleado archivado.
- Copia del acta definitiva S3 a correo personal y laboral, al completar ambas firmas.
- Documentos oficiales PDF almacenados mediante el servicio AWS S3 CUN.
- Relación del equipo con Empleados y el botón Equipo de Mantenimiento.
- Carga inicial masiva de bienes existentes, sin compras históricas obligatorias.
- Depreciación y registros contables exclusivamente mediante Contabilidad de Odoo.

El proceso no exige factura o compra histórica para asignar bienes ya registrados.
Los bienes de nuevas solicitudes deben tener número de serie único en Inventario.
La ubicación técnica de los bienes entregados se resuelve internamente; el solicitante
selecciona colaborador, sede, producto y motivo; para uso compartido, también la ubicación compartida.

Compatible con Odoo 19 Enterprise.
    ''',
    'version': '19.0.1.8.2',
    'category': 'CUN/Operations',
    'author': 'CUN - Desarrollo TI',
    'license': 'LGPL-3',
    'depends': [
        'base', 'mail', 'hr_maintenance', 'stock', 'purchase_stock',
        'account_asset', 'cun_erp_provider_management',
    ],
    'data': [
        'security/cun_asset_groups.xml',
        'security/ir.model.access.csv',
        'security/cun_asset_rules.xml',
        'data/cun_asset_sequences.xml',
        'data/cun_asset_mail_templates.xml',
        'reports/cun_asset_acta.xml',
        'reports/cun_asset_clearance.xml',
        'views/cun_asset_product_views.xml',
        'views/cun_asset_configuration_views.xml',
        'views/cun_asset_initial_import_views.xml',
        'views/cun_asset_assignment_views.xml',
        'views/cun_asset_stock_picking_views.xml',
        'views/cun_asset_account_link_wizard_views.xml',
        'views/cun_asset_employee_views.xml',
        'views/cun_asset_signature_wizard_views.xml',
        'views/cun_asset_receipt_wizard_views.xml',
        'views/cun_asset_document_preview_wizard_views.xml',
        'views/cun_asset_rejection_wizard_views.xml',
        'views/cun_asset_menus.xml',
        'views/cun_asset_environment_views.xml',
        'views/cun_asset_return_change_wizard_views.xml',
        'views/cun_asset_return_receive_wizard_views.xml',
        'views/cun_asset_nonreturn_wizard_views.xml',
        'views/cun_asset_portal_templates.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'cun_erp_asset_assignment/static/src/css/cun_asset_ux.css',
            'cun_erp_asset_assignment/static/src/preview/asset_pdf.js',
            'cun_erp_asset_assignment/static/src/preview/asset_pdf.xml',
            'cun_erp_asset_assignment/static/src/dashboard/asset_dashboard.js',
            'cun_erp_asset_assignment/static/src/dashboard/asset_dashboard.xml',
            'cun_erp_asset_assignment/static/src/dashboard/asset_dashboard.css',
        ],
    },
    'application': True,
    'installable': True,
}
