def migrate(cr, version):
    # Actualizar exclusivamente las plantillas históricas de este addon.
    cr.execute("""UPDATE ir_model_data SET noupdate = FALSE
                  WHERE module = %s AND model = 'mail.template'
                    AND name = ANY(%s)""", (
        'cun_erp_asset_assignment', ['mail_template_cun_asset_' + key for key in (
            'submitted', 'rejected', 'ready_to_sign', 'delivered',
            'return_requested', 'returned', 'portal_generic')]))
