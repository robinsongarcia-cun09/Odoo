def migrate(cr, version):
    # Conservar el contrato de firma y custodia de expedientes anteriores enviados.
    cr.execute("ALTER TABLE cun_asset_assignment ADD COLUMN IF NOT EXISTS legacy_shared_custody boolean DEFAULT false")
    cr.execute("SELECT 1 FROM information_schema.columns WHERE table_name = 'cun_asset_assignment' AND column_name = 'assignment_type'")
    if cr.fetchone():
        cr.execute("UPDATE cun_asset_assignment SET legacy_shared_custody = true WHERE assignment_type = 'shared' AND state != 'draft'")
    # Solo plantillas del módulo, nunca correo nativo o global.
    cr.execute("UPDATE ir_model_data SET noupdate = false WHERE module = 'cun_erp_asset_assignment' AND model = 'mail.template'")
