-- =====================================================================
-- CUN / Odoo 19
-- JERARQUÍA ORGANIZACIONAL DEMO - SOLO MODELOS ESTÁNDAR DE ODOO
--
-- NO crea campos custom.
-- NO crea modelos custom.
-- NO modifica el core.
-- NO depende de cun_erp_provider_management.
--
-- Usa únicamente:
--   res_company
--   hr_department
--   hr_job
--
-- Compañía CUN en esta base: id = 1
--
-- Estructura:
--
-- CORPORACION UNIFICADA NACIONAL DE EDUCACION SUPERIOR CUN
-- └── Presidencia
--     ├── Vicepresidencia Académica
--     └── Vicepresidencia Administrativa y Financiera
--         ├── Dirección de Compras
--         ├── Dirección de Tecnología
--         ├── Dirección de Infraestructura
--         └── Dirección de Mercadeo
--
-- IMPORTANTE:
-- Los nombres son datos de SIMULACIÓN. En producción se reemplazan por el
-- organigrama oficial desde Empleados > Departamentos, sin tocar código.
-- =====================================================================

BEGIN;

DO $$
DECLARE
    v_company_id integer := 1;

    v_presidencia integer;
    v_vp_academica integer;
    v_vp_admin integer;
    v_compras integer;
    v_tecnologia integer;
    v_infraestructura integer;
    v_mercadeo integer;

    v_admin_uid integer := 2;
BEGIN
    -- ---------------------------------------------------------------
    -- Validar compañía.
    -- ---------------------------------------------------------------
    IF NOT EXISTS (SELECT 1 FROM res_company WHERE id = v_company_id) THEN
        RAISE EXCEPTION 'No existe res_company.id = %', v_company_id;
    END IF;

    -- ---------------------------------------------------------------
    -- PRESIDENCIA
    -- ---------------------------------------------------------------
    SELECT id INTO v_presidencia
    FROM hr_department
    WHERE company_id = v_company_id
      AND COALESCE(name->>'es_CO', name->>'en_US', '') = 'Presidencia'
    LIMIT 1;

    IF v_presidencia IS NULL THEN
        INSERT INTO hr_department
            (name, active, company_id, parent_id, create_uid, create_date, write_uid, write_date)
        VALUES
            (
                jsonb_build_object('es_CO', 'Presidencia', 'en_US', 'Presidency'),
                TRUE,
                v_company_id,
                NULL,
                v_admin_uid,
                NOW(),
                v_admin_uid,
                NOW()
            )
        RETURNING id INTO v_presidencia;
    END IF;

    UPDATE hr_department
       SET parent_path = v_presidencia::text || '/',
           master_department_id = v_presidencia
     WHERE id = v_presidencia;

    -- ---------------------------------------------------------------
    -- VICEPRESIDENCIA ACADÉMICA
    -- ---------------------------------------------------------------
    SELECT id INTO v_vp_academica
    FROM hr_department
    WHERE company_id = v_company_id
      AND COALESCE(name->>'es_CO', name->>'en_US', '') = 'Vicepresidencia Académica'
    LIMIT 1;

    IF v_vp_academica IS NULL THEN
        INSERT INTO hr_department
            (name, active, company_id, parent_id, create_uid, create_date, write_uid, write_date)
        VALUES
            (
                jsonb_build_object(
                    'es_CO', 'Vicepresidencia Académica',
                    'en_US', 'Academic Vice Presidency'
                ),
                TRUE,
                v_company_id,
                v_presidencia,
                v_admin_uid,
                NOW(),
                v_admin_uid,
                NOW()
            )
        RETURNING id INTO v_vp_academica;
    ELSE
        UPDATE hr_department
           SET parent_id = v_presidencia,
               active = TRUE
         WHERE id = v_vp_academica;
    END IF;

    UPDATE hr_department
       SET parent_path = v_presidencia::text || '/' || v_vp_academica::text || '/',
           master_department_id = v_presidencia
     WHERE id = v_vp_academica;

    -- ---------------------------------------------------------------
    -- VICEPRESIDENCIA ADMINISTRATIVA Y FINANCIERA
    -- ---------------------------------------------------------------
    SELECT id INTO v_vp_admin
    FROM hr_department
    WHERE company_id = v_company_id
      AND COALESCE(name->>'es_CO', name->>'en_US', '') =
          'Vicepresidencia Administrativa y Financiera'
    LIMIT 1;

    IF v_vp_admin IS NULL THEN
        INSERT INTO hr_department
            (name, active, company_id, parent_id, create_uid, create_date, write_uid, write_date)
        VALUES
            (
                jsonb_build_object(
                    'es_CO', 'Vicepresidencia Administrativa y Financiera',
                    'en_US', 'Administrative and Financial Vice Presidency'
                ),
                TRUE,
                v_company_id,
                v_presidencia,
                v_admin_uid,
                NOW(),
                v_admin_uid,
                NOW()
            )
        RETURNING id INTO v_vp_admin;
    ELSE
        UPDATE hr_department
           SET parent_id = v_presidencia,
               active = TRUE
         WHERE id = v_vp_admin;
    END IF;

    UPDATE hr_department
       SET parent_path = v_presidencia::text || '/' || v_vp_admin::text || '/',
           master_department_id = v_presidencia
     WHERE id = v_vp_admin;

    -- ---------------------------------------------------------------
    -- HIJOS DE VICEPRESIDENCIA ADMINISTRATIVA Y FINANCIERA
    -- ---------------------------------------------------------------
    SELECT id INTO v_compras
    FROM hr_department
    WHERE company_id = v_company_id
      AND COALESCE(name->>'es_CO', name->>'en_US', '') = 'Dirección de Compras'
    LIMIT 1;

    IF v_compras IS NULL THEN
        INSERT INTO hr_department
            (name, active, company_id, parent_id, create_uid, create_date, write_uid, write_date)
        VALUES
            (
                jsonb_build_object('es_CO','Dirección de Compras','en_US','Purchasing Directorate'),
                TRUE, v_company_id, v_vp_admin, v_admin_uid, NOW(), v_admin_uid, NOW()
            )
        RETURNING id INTO v_compras;
    ELSE
        UPDATE hr_department SET parent_id = v_vp_admin, active = TRUE WHERE id = v_compras;
    END IF;

    SELECT id INTO v_tecnologia
    FROM hr_department
    WHERE company_id = v_company_id
      AND COALESCE(name->>'es_CO', name->>'en_US', '') = 'Dirección de Tecnología'
    LIMIT 1;

    IF v_tecnologia IS NULL THEN
        INSERT INTO hr_department
            (name, active, company_id, parent_id, create_uid, create_date, write_uid, write_date)
        VALUES
            (
                jsonb_build_object('es_CO','Dirección de Tecnología','en_US','Technology Directorate'),
                TRUE, v_company_id, v_vp_admin, v_admin_uid, NOW(), v_admin_uid, NOW()
            )
        RETURNING id INTO v_tecnologia;
    ELSE
        UPDATE hr_department SET parent_id = v_vp_admin, active = TRUE WHERE id = v_tecnologia;
    END IF;

    SELECT id INTO v_infraestructura
    FROM hr_department
    WHERE company_id = v_company_id
      AND COALESCE(name->>'es_CO', name->>'en_US', '') = 'Dirección de Infraestructura'
    LIMIT 1;

    IF v_infraestructura IS NULL THEN
        INSERT INTO hr_department
            (name, active, company_id, parent_id, create_uid, create_date, write_uid, write_date)
        VALUES
            (
                jsonb_build_object('es_CO','Dirección de Infraestructura','en_US','Infrastructure Directorate'),
                TRUE, v_company_id, v_vp_admin, v_admin_uid, NOW(), v_admin_uid, NOW()
            )
        RETURNING id INTO v_infraestructura;
    ELSE
        UPDATE hr_department SET parent_id = v_vp_admin, active = TRUE WHERE id = v_infraestructura;
    END IF;

    SELECT id INTO v_mercadeo
    FROM hr_department
    WHERE company_id = v_company_id
      AND COALESCE(name->>'es_CO', name->>'en_US', '') = 'Dirección de Mercadeo'
    LIMIT 1;

    IF v_mercadeo IS NULL THEN
        INSERT INTO hr_department
            (name, active, company_id, parent_id, create_uid, create_date, write_uid, write_date)
        VALUES
            (
                jsonb_build_object('es_CO','Dirección de Mercadeo','en_US','Marketing Directorate'),
                TRUE, v_company_id, v_vp_admin, v_admin_uid, NOW(), v_admin_uid, NOW()
            )
        RETURNING id INTO v_mercadeo;
    ELSE
        UPDATE hr_department SET parent_id = v_vp_admin, active = TRUE WHERE id = v_mercadeo;
    END IF;

    UPDATE hr_department
       SET parent_path = v_presidencia::text || '/' || v_vp_admin::text || '/' || id::text || '/',
           master_department_id = v_presidencia
     WHERE id IN (v_compras, v_tecnologia, v_infraestructura, v_mercadeo);

    -- ---------------------------------------------------------------
    -- CARGOS ESTÁNDAR
    -- Solo crea si no existen con ese nombre.
    -- ---------------------------------------------------------------
    IF NOT EXISTS (
        SELECT 1 FROM hr_job
        WHERE company_id = v_company_id
          AND COALESCE(name->>'es_CO', name->>'en_US', '') = 'Presidente'
    ) THEN
        INSERT INTO hr_job
            (name, active, company_id, create_uid, create_date, write_uid, write_date)
        VALUES
            (jsonb_build_object('es_CO','Presidente','en_US','President'),
             TRUE, v_company_id, v_admin_uid, NOW(), v_admin_uid, NOW());
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM hr_job
        WHERE company_id = v_company_id
          AND COALESCE(name->>'es_CO', name->>'en_US', '') = 'Vicepresidente Académico'
    ) THEN
        INSERT INTO hr_job
            (name, active, company_id, create_uid, create_date, write_uid, write_date)
        VALUES
            (jsonb_build_object('es_CO','Vicepresidente Académico','en_US','Academic Vice President'),
             TRUE, v_company_id, v_admin_uid, NOW(), v_admin_uid, NOW());
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM hr_job
        WHERE company_id = v_company_id
          AND COALESCE(name->>'es_CO', name->>'en_US', '') =
              'Vicepresidente Administrativo y Financiero'
    ) THEN
        INSERT INTO hr_job
            (name, active, company_id, create_uid, create_date, write_uid, write_date)
        VALUES
            (jsonb_build_object(
                 'es_CO','Vicepresidente Administrativo y Financiero',
                 'en_US','Administrative and Financial Vice President'
             ),
             TRUE, v_company_id, v_admin_uid, NOW(), v_admin_uid, NOW());
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM hr_job
        WHERE company_id = v_company_id
          AND COALESCE(name->>'es_CO', name->>'en_US', '') = 'Director de Compras'
    ) THEN
        INSERT INTO hr_job
            (name, active, company_id, department_id, create_uid, create_date, write_uid, write_date)
        VALUES
            (jsonb_build_object('es_CO','Director de Compras','en_US','Purchasing Director'),
             TRUE, v_company_id, v_compras, v_admin_uid, NOW(), v_admin_uid, NOW());
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM hr_job
        WHERE company_id = v_company_id
          AND COALESCE(name->>'es_CO', name->>'en_US', '') = 'Profesional de Compras'
    ) THEN
        INSERT INTO hr_job
            (name, active, company_id, department_id, create_uid, create_date, write_uid, write_date)
        VALUES
            (jsonb_build_object('es_CO','Profesional de Compras','en_US','Purchasing Professional'),
             TRUE, v_company_id, v_compras, v_admin_uid, NOW(), v_admin_uid, NOW());
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM hr_job
        WHERE company_id = v_company_id
          AND COALESCE(name->>'es_CO', name->>'en_US', '') = 'Director de Tecnología'
    ) THEN
        INSERT INTO hr_job
            (name, active, company_id, department_id, create_uid, create_date, write_uid, write_date)
        VALUES
            (jsonb_build_object('es_CO','Director de Tecnología','en_US','Technology Director'),
             TRUE, v_company_id, v_tecnologia, v_admin_uid, NOW(), v_admin_uid, NOW());
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM hr_job
        WHERE company_id = v_company_id
          AND COALESCE(name->>'es_CO', name->>'en_US', '') = 'Director de Infraestructura'
    ) THEN
        INSERT INTO hr_job
            (name, active, company_id, department_id, create_uid, create_date, write_uid, write_date)
        VALUES
            (jsonb_build_object('es_CO','Director de Infraestructura','en_US','Infrastructure Director'),
             TRUE, v_company_id, v_infraestructura, v_admin_uid, NOW(), v_admin_uid, NOW());
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM hr_job
        WHERE company_id = v_company_id
          AND COALESCE(name->>'es_CO', name->>'en_US', '') = 'Director de Mercadeo'
    ) THEN
        INSERT INTO hr_job
            (name, active, company_id, department_id, create_uid, create_date, write_uid, write_date)
        VALUES
            (jsonb_build_object('es_CO','Director de Mercadeo','en_US','Marketing Director'),
             TRUE, v_company_id, v_mercadeo, v_admin_uid, NOW(), v_admin_uid, NOW());
    END IF;

    RAISE NOTICE 'Jerarquía estándar creada/actualizada correctamente.';
END $$;

COMMIT;

-- =====================================================================
-- VERIFICACIÓN VISUAL RÁPIDA
-- =====================================================================
SELECT
    d.id,
    COALESCE(d.name->>'es_CO', d.name->>'en_US') AS departamento,
    COALESCE(p.name->>'es_CO', p.name->>'en_US') AS departamento_padre,
    d.manager_id,
    d.parent_path
FROM hr_department d
LEFT JOIN hr_department p ON p.id = d.parent_id
WHERE d.company_id = 1
  AND (
      COALESCE(d.name->>'es_CO', d.name->>'en_US') IN (
          'Presidencia',
          'Vicepresidencia Académica',
          'Vicepresidencia Administrativa y Financiera',
          'Dirección de Compras',
          'Dirección de Tecnología',
          'Dirección de Infraestructura',
          'Dirección de Mercadeo'
      )
  )
ORDER BY d.parent_path, d.id;

-- =====================================================================
-- PASO SIGUIENTE
-- =====================================================================
-- Cree los empleados desde la interfaz estándar:
--
-- Empleados > Empleados > Nuevo
--
-- Presidente
-- Vicepresidente Académico
-- Vicepresidente Administrativo y Financiero
-- Director de Compras
-- Profesional de Compras / Solicitante
-- Director de Tecnología
-- Director de Infraestructura
-- Director de Mercadeo
--
-- Después se asigna:
--   Departamento
--   Puesto de trabajo
--   Jefe
--
-- y en:
-- Empleados > Departamentos
-- se configura el campo estándar Gerente.
--
-- NO requiere ningún campo custom.
-- =====================================================================
