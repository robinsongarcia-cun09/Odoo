import re
import unicodedata


def _normalize(name):
    value = (name or "").strip().upper()
    value = re.sub(r"^CUN\s*-\s*", "", value)
    value = "".join(
        char
        for char in unicodedata.normalize("NFKD", value)
        if not unicodedata.combining(char)
    )
    return re.sub(r"\s+", " ", value).strip()


def migrate(cr, version):
    # Ubicaciones creadas por el antiguo catálogo paralelo v146-v150.
    cr.execute("""
        SELECT h.id, h.name, h.company_id
          FROM ir_model_data imd
          JOIN hr_work_location h ON h.id = imd.res_id
         WHERE imd.module = 'cun_erp_provider_management'
           AND imd.model = 'hr.work.location'
           AND imd.name LIKE 'work_location_cun_%'
    """)
    legacy_rows = cr.fetchall()

    cr.execute("SELECT id, name, company_id FROM hr_work_location WHERE active IS TRUE")
    active_rows = cr.fetchall()

    for legacy_id, legacy_name, company_id in legacy_rows:
        target_id = False
        legacy_norm = _normalize(legacy_name)
        for candidate_id, candidate_name, candidate_company in active_rows:
            if candidate_id == legacy_id:
                continue
            if candidate_company not in (False, company_id) and company_id not in (False, candidate_company):
                continue
            if _normalize(candidate_name) == legacy_norm:
                target_id = candidate_id
                break

        if target_id:
            cr.execute(
                "UPDATE approval_request SET cun_site_id=%s, cun_site=(SELECT name FROM hr_work_location WHERE id=%s) WHERE cun_site_id=%s",
                (target_id, target_id, legacy_id),
            )
            cr.execute(
                "UPDATE hr_employee SET work_location_id=%s WHERE work_location_id=%s",
                (target_id, legacy_id),
            )

        # Nunca se borran: se archivan para mantener referencias históricas.
        cr.execute(
            "UPDATE hr_work_location SET active=FALSE, cun_purchase_site=FALSE WHERE id=%s",
            (legacy_id,),
        )

    # El indicador legado deja de tener efecto funcional.
    cr.execute("UPDATE hr_work_location SET cun_purchase_site=FALSE WHERE cun_purchase_site IS TRUE")

    # Retirar el ACL legado que permitía a Gerentes de Compras administrar el
    # catálogo paralelo. Las Ubicaciones de trabajo vuelven a su seguridad HR estándar.
    cr.execute("""
        SELECT res_id FROM ir_model_data
         WHERE module='cun_erp_provider_management'
           AND name='access_hr_work_location_cun_purchase_manager'
           AND model='ir.model.access'
         LIMIT 1
    """)
    row = cr.fetchone()
    if row:
        cr.execute("DELETE FROM ir_model_access WHERE id=%s", (row[0],))
        cr.execute("""DELETE FROM ir_model_data
                      WHERE module='cun_erp_provider_management'
                        AND name='access_hr_work_location_cun_purchase_manager'
                        AND model='ir.model.access'""")
