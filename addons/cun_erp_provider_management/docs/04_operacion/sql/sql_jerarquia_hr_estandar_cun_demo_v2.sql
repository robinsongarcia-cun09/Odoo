-- =====================================================================
-- CUN / Odoo 19
-- JERARQUÍA ORGANIZACIONAL DEMO V2
-- SOLO MODELOS/TABLAS ESTÁNDAR DE ODOO 19
--
-- IMPORTANTE:
--  * NO crea campos custom.
--  * NO crea modelos custom.
--  * NO modifica el core.
--  * NO depende de código HR del módulo CUN.
--  * TODO este bloque de simulación se crea por SQL.
--
-- CORRECCIÓN V2:
--  El script anterior intentaba INSERT directo en hr_job.
--  En esta instalación está Reclutamiento, por lo que hr.job hereda
--  mail.alias.mixin y alias_id es obligatorio.
--  Para esta simulación NO necesitamos hr.job:
--  usamos el campo estándar hr.version.job_title.
--
-- BASE VALIDADA:
--   entrepite19_pruebas
-- COMPAÑÍA CUN:
--   res_company.id = 1
--
-- USUARIO ADMIN/TÉCNICO DE CREACIÓN:
--   res_users.id = 2
--
-- PASSWORD DEMO COMÚN:
--   Cun12345
--
-- DESPUÉS DE EJECUTAR:
--   REINICIAR ODOO para que res.users.init convierta las contraseñas
--   SQL en texto plano al hash estándar de Odoo.
-- =====================================================================

BEGIN;

-- ---------------------------------------------------------------------
-- 0. FUNCIONES TEMPORALES
--    Existen solo durante esta sesión de PostgreSQL.
-- ---------------------------------------------------------------------

-- Devuelve un xml_id.
CREATE OR REPLACE FUNCTION pg_temp.cun_xmlid(p_module text, p_name text)
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
    v_id integer;
BEGIN
    SELECT res_id
      INTO v_id
      FROM ir_model_data
     WHERE module = p_module
       AND name = p_name
     LIMIT 1;

    IF v_id IS NULL THEN
        RAISE EXCEPTION 'No se encontró xml_id %.%', p_module, p_name;
    END IF;
    RETURN v_id;
END;
$$;


-- Crea/reutiliza un departamento estándar.
CREATE OR REPLACE FUNCTION pg_temp.cun_department(
    p_name text,
    p_parent_id integer,
    p_company_id integer,
    p_admin_uid integer
)
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
    v_id integer;
BEGIN
    SELECT id
      INTO v_id
      FROM hr_department
     WHERE company_id = p_company_id
       AND COALESCE(name->>'es_CO', name->>'en_US', name::text) = p_name
     ORDER BY id
     LIMIT 1;

    IF v_id IS NULL THEN
        INSERT INTO hr_department (
            name,
            active,
            company_id,
            parent_id,
            create_uid,
            create_date,
            write_uid,
            write_date
        )
        VALUES (
            jsonb_build_object('es_CO', p_name, 'en_US', p_name),
            TRUE,
            p_company_id,
            p_parent_id,
            p_admin_uid,
            NOW(),
            p_admin_uid,
            NOW()
        )
        RETURNING id INTO v_id;
    ELSE
        UPDATE hr_department
           SET parent_id = p_parent_id,
               active = TRUE,
               write_uid = p_admin_uid,
               write_date = NOW()
         WHERE id = v_id;
    END IF;

    RETURN v_id;
END;
$$;


-- Crea/reutiliza partner + usuario interno.
-- Se copian automáticamente desde el usuario administrador SOLO las columnas
-- DB obligatorias adicionales que puedan haber sido agregadas por otros
-- módulos estándar instalados. No se copian campos opcionales/personales.
CREATE OR REPLACE FUNCTION pg_temp.cun_user(
    p_name text,
    p_login text,
    p_password text,
    p_company_id integer,
    p_admin_uid integer
)
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
    v_partner_id integer;
    v_user_id integer;
    v_cols text;
    v_vals text;
    v_sql text;
    r record;
    v_group_user integer;
BEGIN
    -- Usuario existente: reutilizar.
    SELECT id, partner_id
      INTO v_user_id, v_partner_id
      FROM res_users
     WHERE lower(login) = lower(p_login)
     LIMIT 1;

    IF v_user_id IS NOT NULL THEN
        UPDATE res_partner
           SET name = p_name,
               email = p_login,
               active = TRUE,
               write_uid = p_admin_uid,
               write_date = NOW()
         WHERE id = v_partner_id;

        UPDATE res_users
           SET password = p_password,
               active = TRUE,
               company_id = p_company_id,
               write_uid = p_admin_uid,
               write_date = NOW()
         WHERE id = v_user_id;

        INSERT INTO res_company_users_rel (cid, user_id)
        VALUES (p_company_id, v_user_id)
        ON CONFLICT DO NOTHING;

        v_group_user := pg_temp.cun_xmlid('base', 'group_user');

        INSERT INTO res_groups_users_rel (gid, uid)
        VALUES (v_group_user, v_user_id)
        ON CONFLICT DO NOTHING;

        RETURN v_user_id;
    END IF;

    -- Partner del nuevo usuario.
    INSERT INTO res_partner (
        name,
        email,
        active,
        company_type,
        type,
        company_id,
        create_uid,
        create_date,
        write_uid,
        write_date
    )
    VALUES (
        p_name,
        p_login,
        TRUE,
        'person',
        'contact',
        p_company_id,
        p_admin_uid,
        NOW(),
        p_admin_uid,
        NOW()
    )
    RETURNING id INTO v_partner_id;

    -- Columnas explícitas conocidas.
    v_cols :=
        'partner_id, login, password, company_id, active, create_uid, create_date, write_uid, write_date';

    v_vals := format(
        '%s, %L, %L, %s, TRUE, %s, NOW(), %s, NOW()',
        v_partner_id,
        p_login,
        p_password,
        p_company_id,
        p_admin_uid,
        p_admin_uid
    );

    -- Si otro módulo estándar agregó alguna columna NOT NULL sin default
    -- a res_users, se toma únicamente ese valor obligatorio del admin.
    FOR r IN
        SELECT column_name
          FROM information_schema.columns
         WHERE table_schema = 'public'
           AND table_name = 'res_users'
           AND is_nullable = 'NO'
           AND column_default IS NULL
           AND COALESCE(is_identity, 'NO') = 'NO'
           AND COALESCE(is_generated, 'NEVER') = 'NEVER'
           AND column_name NOT IN (
               'id',
               'partner_id',
               'login',
               'password',
               'company_id',
               'active',
               'create_uid',
               'create_date',
               'write_uid',
               'write_date'
           )
         ORDER BY ordinal_position
    LOOP
        v_cols := v_cols || ', ' || quote_ident(r.column_name);
        v_vals := v_vals || ', src.' || quote_ident(r.column_name);
    END LOOP;

    v_sql :=
        'INSERT INTO res_users (' || v_cols || ') ' ||
        'SELECT ' || v_vals || ' FROM res_users src WHERE src.id = $1 RETURNING id';

    EXECUTE v_sql INTO v_user_id USING p_admin_uid;

    INSERT INTO res_company_users_rel (cid, user_id)
    VALUES (p_company_id, v_user_id)
    ON CONFLICT DO NOTHING;

    v_group_user := pg_temp.cun_xmlid('base', 'group_user');

    INSERT INTO res_groups_users_rel (gid, uid)
    VALUES (v_group_user, v_user_id)
    ON CONFLICT DO NOTHING;

    RETURN v_user_id;
END;
$$;


-- Crea una versión mínima estándar Odoo 19 para el empleado.
-- Odoo 19 usa hr.version para Departamento/Título del puesto.
-- Para columnas obligatorias adicionales de módulos estándar (por ejemplo
-- Work Entries/Payroll), toma SOLO sus valores estructurales obligatorios
-- de una versión existente de la misma compañía.
CREATE OR REPLACE FUNCTION pg_temp.cun_hr_version(
    p_employee_id integer,
    p_company_id integer,
    p_department_id integer,
    p_job_title text,
    p_admin_uid integer
)
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
    v_ref_version_id integer;
    v_version_id integer;
    v_company_partner_id integer;
    v_calendar_id integer;
    v_cols text;
    v_vals text;
    v_sql text;
    r record;
BEGIN
    SELECT partner_id, resource_calendar_id
      INTO v_company_partner_id, v_calendar_id
      FROM res_company
     WHERE id = p_company_id;

    SELECT hv.id
      INTO v_ref_version_id
      FROM hr_version hv
     WHERE hv.company_id = p_company_id
     ORDER BY hv.id
     LIMIT 1;

    IF v_ref_version_id IS NULL THEN
        SELECT id
          INTO v_ref_version_id
          FROM hr_version
         ORDER BY id
         LIMIT 1;
    END IF;

    IF v_ref_version_id IS NULL THEN
        RAISE EXCEPTION
            'No existe ninguna fila hr_version para usar como referencia estructural.';
    END IF;

    v_cols :=
        'employee_id, company_id, name, active, date_version, ' ||
        'last_modified_uid, last_modified_date, employee_type, ' ||
        'department_id, job_title, hr_responsible_id, address_id, ' ||
        'resource_calendar_id, create_uid, create_date, write_uid, write_date';

    v_vals := format(
        '%s, %s, %L, TRUE, CURRENT_DATE, %s, NOW(), %L, %s, %L, %s, %s, %s, %s, NOW(), %s, NOW()',
        p_employee_id,
        p_company_id,
        p_job_title,
        p_admin_uid,
        'employee',
        p_department_id,
        p_job_title,
        p_admin_uid,
        COALESCE(v_company_partner_id, 0),
        COALESCE(v_calendar_id, 0),
        p_admin_uid,
        p_admin_uid
    );

    -- Copiar exclusivamente columnas DB obligatorias sin default
    -- que no hayamos definido arriba.
    FOR r IN
        SELECT column_name
          FROM information_schema.columns
         WHERE table_schema = 'public'
           AND table_name = 'hr_version'
           AND is_nullable = 'NO'
           AND column_default IS NULL
           AND COALESCE(is_identity, 'NO') = 'NO'
           AND COALESCE(is_generated, 'NEVER') = 'NEVER'
           AND column_name NOT IN (
               'id',
               'employee_id',
               'company_id',
               'name',
               'active',
               'date_version',
               'last_modified_uid',
               'last_modified_date',
               'employee_type',
               'department_id',
               'job_title',
               'hr_responsible_id',
               'address_id',
               'resource_calendar_id',
               'create_uid',
               'create_date',
               'write_uid',
               'write_date'
           )
         ORDER BY ordinal_position
    LOOP
        v_cols := v_cols || ', ' || quote_ident(r.column_name);
        v_vals := v_vals || ', ref.' || quote_ident(r.column_name);
    END LOOP;

    v_sql :=
        'INSERT INTO hr_version (' || v_cols || ') ' ||
        'SELECT ' || v_vals ||
        ' FROM hr_version ref WHERE ref.id = $1 RETURNING id';

    EXECUTE v_sql INTO v_version_id USING v_ref_version_id;

    RETURN v_version_id;
END;
$$;


-- Crea/reutiliza empleado estándar con usuario, recurso y versión.
CREATE OR REPLACE FUNCTION pg_temp.cun_employee(
    p_name text,
    p_login text,
    p_password text,
    p_company_id integer,
    p_department_id integer,
    p_job_title text,
    p_manager_employee_id integer,
    p_admin_uid integer
)
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
    v_user_id integer;
    v_partner_id integer;
    v_resource_id integer;
    v_employee_id integer;
    v_version_id integer;
    v_calendar_id integer;
    v_tz text;
    v_ref_employee_id integer;
    v_cols text;
    v_vals text;
    v_sql text;
    r record;
BEGIN
    v_user_id := pg_temp.cun_user(
        p_name,
        p_login,
        p_password,
        p_company_id,
        p_admin_uid
    );

    SELECT partner_id
      INTO v_partner_id
      FROM res_users
     WHERE id = v_user_id;

    SELECT resource_calendar_id
      INTO v_calendar_id
      FROM res_company
     WHERE id = p_company_id;

    SELECT COALESCE(rp.tz, 'America/Bogota')
      INTO v_tz
      FROM res_company rc
      JOIN res_partner rp ON rp.id = rc.partner_id
     WHERE rc.id = p_company_id;

    -- Reutilizar empleado ya creado por este login/compañía.
    SELECT he.id, he.resource_id
      INTO v_employee_id, v_resource_id
      FROM hr_employee he
     WHERE he.user_id = v_user_id
       AND he.company_id = p_company_id
     ORDER BY he.id
     LIMIT 1;

    IF v_employee_id IS NOT NULL THEN
        UPDATE resource_resource
           SET name = p_name,
               active = TRUE,
               user_id = v_user_id,
               company_id = p_company_id,
               calendar_id = v_calendar_id,
               tz = COALESCE(v_tz, 'America/Bogota'),
               write_uid = p_admin_uid,
               write_date = NOW()
         WHERE id = v_resource_id;

        UPDATE hr_employee
           SET name = p_name,
               active = TRUE,
               user_id = v_user_id,
               work_email = p_login,
               work_contact_id = v_partner_id,
               parent_id = p_manager_employee_id,
               write_uid = p_admin_uid,
               write_date = NOW()
         WHERE id = v_employee_id;

        -- Actualizar la versión actual si existe.
        SELECT current_version_id
          INTO v_version_id
          FROM hr_employee
         WHERE id = v_employee_id;

        IF v_version_id IS NULL THEN
            SELECT id
              INTO v_version_id
              FROM hr_version
             WHERE employee_id = v_employee_id
             ORDER BY date_version DESC, id DESC
             LIMIT 1;
        END IF;

        IF v_version_id IS NULL THEN
            v_version_id := pg_temp.cun_hr_version(
                v_employee_id,
                p_company_id,
                p_department_id,
                p_job_title,
                p_admin_uid
            );
        ELSE
            UPDATE hr_version
               SET company_id = p_company_id,
                   name = p_job_title,
                   department_id = p_department_id,
                   job_id = NULL,
                   job_title = p_job_title,
                   employee_type = 'employee',
                   address_id = (
                       SELECT partner_id FROM res_company WHERE id = p_company_id
                   ),
                   resource_calendar_id = v_calendar_id,
                   active = TRUE,
                   last_modified_uid = p_admin_uid,
                   last_modified_date = NOW(),
                   write_uid = p_admin_uid,
                   write_date = NOW()
             WHERE id = v_version_id;
        END IF;

        UPDATE hr_employee
           SET current_version_id = v_version_id
         WHERE id = v_employee_id;

        RETURN v_employee_id;
    END IF;

    -- Recurso humano estándar.
    INSERT INTO resource_resource (
        name,
        active,
        company_id,
        resource_type,
        user_id,
        time_efficiency,
        calendar_id,
        tz,
        create_uid,
        create_date,
        write_uid,
        write_date
    )
    VALUES (
        p_name,
        TRUE,
        p_company_id,
        'user',
        v_user_id,
        100,
        v_calendar_id,
        COALESCE(v_tz, 'America/Bogota'),
        p_admin_uid,
        NOW(),
        p_admin_uid,
        NOW()
    )
    RETURNING id INTO v_resource_id;

    -- Referencia estructural por si otro módulo estándar agregó una columna
    -- obligatoria a hr_employee.
    SELECT id
      INTO v_ref_employee_id
      FROM hr_employee
     WHERE company_id = p_company_id
     ORDER BY id
     LIMIT 1;

    IF v_ref_employee_id IS NULL THEN
        SELECT id INTO v_ref_employee_id FROM hr_employee ORDER BY id LIMIT 1;
    END IF;

    IF v_ref_employee_id IS NULL THEN
        RAISE EXCEPTION
            'No existe empleado de referencia para completar columnas estructurales.';
    END IF;

    v_cols :=
        'resource_id, company_id, name, active, user_id, work_email, ' ||
        'work_contact_id, parent_id, create_uid, create_date, write_uid, write_date';

    v_vals := format(
        '%s, %s, %L, TRUE, %s, %L, %s, %s, %s, NOW(), %s, NOW()',
        v_resource_id,
        p_company_id,
        p_name,
        v_user_id,
        p_login,
        v_partner_id,
        CASE
            WHEN p_manager_employee_id IS NULL THEN 'NULL'
            ELSE p_manager_employee_id::text
        END,
        p_admin_uid,
        p_admin_uid
    );

    FOR r IN
        SELECT column_name
          FROM information_schema.columns
         WHERE table_schema = 'public'
           AND table_name = 'hr_employee'
           AND is_nullable = 'NO'
           AND column_default IS NULL
           AND COALESCE(is_identity, 'NO') = 'NO'
           AND COALESCE(is_generated, 'NEVER') = 'NEVER'
           AND column_name NOT IN (
               'id',
               'resource_id',
               'company_id',
               'name',
               'active',
               'user_id',
               'work_email',
               'work_contact_id',
               'parent_id',
               'current_version_id',
               'create_uid',
               'create_date',
               'write_uid',
               'write_date'
           )
         ORDER BY ordinal_position
    LOOP
        v_cols := v_cols || ', ' || quote_ident(r.column_name);
        v_vals := v_vals || ', ref.' || quote_ident(r.column_name);
    END LOOP;

    v_sql :=
        'INSERT INTO hr_employee (' || v_cols || ') ' ||
        'SELECT ' || v_vals ||
        ' FROM hr_employee ref WHERE ref.id = $1 RETURNING id';

    EXECUTE v_sql INTO v_employee_id USING v_ref_employee_id;

    v_version_id := pg_temp.cun_hr_version(
        v_employee_id,
        p_company_id,
        p_department_id,
        p_job_title,
        p_admin_uid
    );

    UPDATE hr_employee
       SET current_version_id = v_version_id
     WHERE id = v_employee_id;

    RETURN v_employee_id;
END;
$$;


-- ---------------------------------------------------------------------
-- 1. DATOS DE SIMULACIÓN
-- ---------------------------------------------------------------------
DO $$
DECLARE
    v_company_id integer := 1;
    v_admin_uid integer := 2;
    v_password text := 'Cun12345';

    -- Departamentos
    d_presidencia integer;
    d_vp_academica integer;
    d_vp_admin integer;
    d_compras integer;
    d_tecnologia integer;
    d_infraestructura integer;
    d_mercadeo integer;

    -- Empleados
    e_presidente integer;
    e_vp_academico integer;
    e_vp_admin integer;
    e_director_compras integer;
    e_solicitante integer;
    e_director_tecnologia integer;
    e_director_infra integer;
    e_director_mercadeo integer;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM res_company WHERE id = v_company_id) THEN
        RAISE EXCEPTION 'No existe la compañía CUN con id=%', v_company_id;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM res_users WHERE id = v_admin_uid) THEN
        RAISE EXCEPTION 'No existe el usuario técnico/admin id=%', v_admin_uid;
    END IF;

    -- ---------------------------------------------------------------
    -- DEPARTAMENTOS
    -- ---------------------------------------------------------------
    d_presidencia := pg_temp.cun_department(
        'Presidencia',
        NULL,
        v_company_id,
        v_admin_uid
    );

    d_vp_academica := pg_temp.cun_department(
        'Vicepresidencia Académica',
        d_presidencia,
        v_company_id,
        v_admin_uid
    );

    d_vp_admin := pg_temp.cun_department(
        'Vicepresidencia Administrativa y Financiera',
        d_presidencia,
        v_company_id,
        v_admin_uid
    );

    d_compras := pg_temp.cun_department(
        'Dirección de Compras',
        d_vp_admin,
        v_company_id,
        v_admin_uid
    );

    d_tecnologia := pg_temp.cun_department(
        'Dirección de Tecnología',
        d_vp_admin,
        v_company_id,
        v_admin_uid
    );

    d_infraestructura := pg_temp.cun_department(
        'Dirección de Infraestructura',
        d_vp_admin,
        v_company_id,
        v_admin_uid
    );

    d_mercadeo := pg_temp.cun_department(
        'Dirección de Mercadeo',
        d_vp_admin,
        v_company_id,
        v_admin_uid
    );

    -- parent_path / master_department_id
    UPDATE hr_department
       SET parent_path = d_presidencia::text || '/',
           master_department_id = d_presidencia
     WHERE id = d_presidencia;

    UPDATE hr_department
       SET parent_path = d_presidencia::text || '/' || id::text || '/',
           master_department_id = d_presidencia
     WHERE id IN (d_vp_academica, d_vp_admin);

    UPDATE hr_department
       SET parent_path =
               d_presidencia::text || '/' ||
               d_vp_admin::text || '/' ||
               id::text || '/',
           master_department_id = d_presidencia
     WHERE id IN (
         d_compras,
         d_tecnologia,
         d_infraestructura,
         d_mercadeo
     );

    -- ---------------------------------------------------------------
    -- EMPLEADOS + USUARIOS
    -- NO usamos hr_job. El cargo visible se guarda en job_title estándar.
    -- ---------------------------------------------------------------
    e_presidente := pg_temp.cun_employee(
        'Presidente Demo CUN',
        'presidente.demo@cun.local',
        v_password,
        v_company_id,
        d_presidencia,
        'Presidente',
        NULL,
        v_admin_uid
    );

    e_vp_academico := pg_temp.cun_employee(
        'Vicepresidente Académico Demo CUN',
        'vicepresidente.academico.demo@cun.local',
        v_password,
        v_company_id,
        d_vp_academica,
        'Vicepresidente Académico',
        e_presidente,
        v_admin_uid
    );

    e_vp_admin := pg_temp.cun_employee(
        'Vicepresidente Administrativo y Financiero Demo CUN',
        'vicepresidente.admin.demo@cun.local',
        v_password,
        v_company_id,
        d_vp_admin,
        'Vicepresidente Administrativo y Financiero',
        e_presidente,
        v_admin_uid
    );

    e_director_compras := pg_temp.cun_employee(
        'Director de Compras Demo CUN',
        'director.compras.demo@cun.local',
        v_password,
        v_company_id,
        d_compras,
        'Director de Compras',
        e_vp_admin,
        v_admin_uid
    );

    e_solicitante := pg_temp.cun_employee(
        'Solicitante de Compras Demo CUN',
        'solicitante.compras.demo@cun.local',
        v_password,
        v_company_id,
        d_compras,
        'Profesional de Compras',
        e_director_compras,
        v_admin_uid
    );

    e_director_tecnologia := pg_temp.cun_employee(
        'Director de Tecnología Demo CUN',
        'director.tecnologia.demo@cun.local',
        v_password,
        v_company_id,
        d_tecnologia,
        'Director de Tecnología',
        e_vp_admin,
        v_admin_uid
    );

    e_director_infra := pg_temp.cun_employee(
        'Director de Infraestructura Demo CUN',
        'director.infraestructura.demo@cun.local',
        v_password,
        v_company_id,
        d_infraestructura,
        'Director de Infraestructura',
        e_vp_admin,
        v_admin_uid
    );

    e_director_mercadeo := pg_temp.cun_employee(
        'Director de Mercadeo Demo CUN',
        'director.mercadeo.demo@cun.local',
        v_password,
        v_company_id,
        d_mercadeo,
        'Director de Mercadeo',
        e_vp_admin,
        v_admin_uid
    );

    -- ---------------------------------------------------------------
    -- GERENTES DE DEPARTAMENTO
    -- ---------------------------------------------------------------
    UPDATE hr_department SET manager_id = e_presidente WHERE id = d_presidencia;
    UPDATE hr_department SET manager_id = e_vp_academico WHERE id = d_vp_academica;
    UPDATE hr_department SET manager_id = e_vp_admin WHERE id = d_vp_admin;
    UPDATE hr_department SET manager_id = e_director_compras WHERE id = d_compras;
    UPDATE hr_department SET manager_id = e_director_tecnologia WHERE id = d_tecnologia;
    UPDATE hr_department SET manager_id = e_director_infra WHERE id = d_infraestructura;
    UPDATE hr_department SET manager_id = e_director_mercadeo WHERE id = d_mercadeo;

    RAISE NOTICE 'Jerarquía CUN demo creada/actualizada correctamente.';
    RAISE NOTICE 'Password común demo: %', v_password;
END;
$$;

COMMIT;


-- =====================================================================
-- 2. VERIFICACIÓN
-- =====================================================================

-- Departamentos y gerentes.
SELECT
    d.id,
    COALESCE(d.name->>'es_CO', d.name->>'en_US', d.name::text) AS departamento,
    COALESCE(p.name->>'es_CO', p.name->>'en_US', p.name::text) AS departamento_padre,
    d.manager_id,
    mgr.name AS gerente,
    d.parent_path
FROM hr_department d
LEFT JOIN hr_department p
       ON p.id = d.parent_id
LEFT JOIN hr_employee mgr
       ON mgr.id = d.manager_id
WHERE d.company_id = 1
  AND COALESCE(d.name->>'es_CO', d.name->>'en_US', d.name::text) IN (
      'Presidencia',
      'Vicepresidencia Académica',
      'Vicepresidencia Administrativa y Financiera',
      'Dirección de Compras',
      'Dirección de Tecnología',
      'Dirección de Infraestructura',
      'Dirección de Mercadeo'
  )
ORDER BY d.parent_path, d.id;


-- Empleados, cargo, departamento y jefe.
SELECT
    he.id AS employee_id,
    he.name AS empleado,
    ru.login,
    hv.job_title AS cargo,
    COALESCE(d.name->>'es_CO', d.name->>'en_US', d.name::text) AS departamento,
    he.parent_id AS jefe_id,
    jefe.name AS jefe
FROM hr_employee he
LEFT JOIN res_users ru
       ON ru.id = he.user_id
LEFT JOIN hr_version hv
       ON hv.id = he.current_version_id
LEFT JOIN hr_department d
       ON d.id = hv.department_id
LEFT JOIN hr_employee jefe
       ON jefe.id = he.parent_id
WHERE he.company_id = 1
  AND ru.login IN (
      'presidente.demo@cun.local',
      'vicepresidente.academico.demo@cun.local',
      'vicepresidente.admin.demo@cun.local',
      'director.compras.demo@cun.local',
      'solicitante.compras.demo@cun.local',
      'director.tecnologia.demo@cun.local',
      'director.infraestructura.demo@cun.local',
      'director.mercadeo.demo@cun.local'
  )
ORDER BY
    CASE ru.login
        WHEN 'presidente.demo@cun.local' THEN 1
        WHEN 'vicepresidente.academico.demo@cun.local' THEN 2
        WHEN 'vicepresidente.admin.demo@cun.local' THEN 3
        WHEN 'director.compras.demo@cun.local' THEN 4
        WHEN 'solicitante.compras.demo@cun.local' THEN 5
        WHEN 'director.tecnologia.demo@cun.local' THEN 6
        WHEN 'director.infraestructura.demo@cun.local' THEN 7
        WHEN 'director.mercadeo.demo@cun.local' THEN 8
        ELSE 99
    END;


-- =====================================================================
-- 3. CREDENCIALES DEMO
-- =====================================================================
-- Todos:
--
-- PASSWORD: Cun12345
--
-- LOGIN:
-- presidente.demo@cun.local
-- vicepresidente.academico.demo@cun.local
-- vicepresidente.admin.demo@cun.local
-- director.compras.demo@cun.local
-- solicitante.compras.demo@cun.local
-- director.tecnologia.demo@cun.local
-- director.infraestructura.demo@cun.local
-- director.mercadeo.demo@cun.local
--
-- IMPORTANTE:
-- Reiniciar Odoo después de ejecutar el script para que Odoo convierta
-- automáticamente las contraseñas SQL en texto plano al hash seguro.
-- =====================================================================
