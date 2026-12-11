{
    'name': 'Gestión Presupuestal CUN',
    'version': '19.0.1.14.0',
    'summary': 'Solicitud, aprobación y consulta de códigos presupuestales CUN',
    'author': 'CUN', 'category': 'Accounting/Accounting', 'license': 'LGPL-3',
    'depends': ['mail', 'hr', 'web'],
    'data': ['security/budget_security.xml', 'security/ir.model.access.csv',
             'data/sequence.xml', 'data/route_data.xml', 'views/budget_views.xml', 'wizard/budget_reject_wizard_views.xml', 'views/budget_notification_views.xml'],
    'assets': {'web.assets_backend': ['cun_erp_budget_management/static/src/js/budget_request_form.js']},
    'demo': ['demo/budget_demo.xml'],
    'application': True, 'installable': True,
}
