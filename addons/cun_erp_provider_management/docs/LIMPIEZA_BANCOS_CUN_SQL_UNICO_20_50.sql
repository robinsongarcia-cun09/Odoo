-- CUN / Odoo 19 / PostgreSQL — UNA EJECUCIÓN CONTROLADA
-- Base de pruebas: HACER BACKUP ANTES. Detener procesos Odoo que escriban bancos.
-- Realiza consolidaciones SEGURAS (mismo nombre, sin BIC o ID histórico en conflicto),
-- conserva cuentas bancarias y vincula IDs externos del CSV antiguo para que sea idempotente.
-- No modifica documentos comerciales, ni elimina nombres similares de bancos distintos.
-- Revisar primero la base seleccionada. Las comprobaciones detienen la transacción ante errores.
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '180s';

DO $precheck$
BEGIN
 IF to_regclass('res_bank') IS NULL OR to_regclass('res_partner_bank') IS NULL
    OR to_regclass('ir_model_data') IS NULL THEN
    RAISE EXCEPTION 'No está en una base Odoo compatible (tablas requeridas ausentes)';
 END IF;
 IF NOT EXISTS (
   SELECT 1 FROM information_schema.columns
   WHERE table_schema=current_schema() AND table_name='res_bank'
     AND column_name='cun_financial_portal_bank_id'
 ) THEN
   RAISE EXCEPTION 'Falta el campo bancario legado CUN: actualice primero una versión instalada y funcional';
 END IF;
 RAISE NOTICE 'BASE=% USUARIO=%', current_database(), current_user;
END $precheck$;

-- Pares para consolidar: misma denominación normalizada, NO solo parecido.
CREATE TEMP TABLE cun_bank_merge_plan (
  keep_id integer NOT NULL,
  remove_id integer PRIMARY KEY,
  name text NOT NULL
) ON COMMIT DROP;
CREATE TEMP TABLE cun_bank_omitidos (
  remove_id integer,
  name text,
  reason text
) ON COMMIT DROP;

WITH bank_data AS (
 SELECT b.id, b.name,
        lower(regexp_replace(btrim(b.name), '[[:space:]]+', ' ', 'g')) AS name_key,
        nullif(btrim(b.cun_financial_portal_bank_id), '') AS legacy,
        nullif(upper(btrim(coalesce(b.bic, ''))), '') AS bic_key,
        b.active, b.cun_is_financial_portal_bank,
        (SELECT count(*) FROM res_partner_bank pb WHERE pb.bank_id=b.id) AS account_count,
        (SELECT count(*) FROM ir_model_data im WHERE im.model='res.bank' AND im.res_id=b.id) AS external_count
 FROM res_bank b WHERE nullif(btrim(b.name),'') IS NOT NULL
), grouping AS (
 SELECT name_key, count(*) AS records,
        count(DISTINCT legacy) AS different_legacy,
        count(DISTINCT bic_key) AS different_bic
 FROM bank_data GROUP BY name_key HAVING count(*)>1
), ranking AS (
 SELECT d.*, g.different_legacy,g.different_bic,
        first_value(d.id) OVER (
          PARTITION BY d.name_key
          ORDER BY d.account_count DESC, d.external_count DESC,
                   d.cun_is_financial_portal_bank DESC, d.active DESC, d.id
        ) AS keep_id
 FROM bank_data d JOIN grouping g USING (name_key)
)
INSERT INTO cun_bank_merge_plan(keep_id,remove_id,name)
SELECT keep_id, id, name FROM ranking
WHERE id<>keep_id AND different_legacy<=1 AND different_bic<=1;

-- Advertir: identificadores o BIC en conflicto se dejan intactos.
WITH candidates AS (
 SELECT lower(regexp_replace(btrim(b.name), '[[:space:]]+', ' ', 'g')) AS key,
        count(DISTINCT nullif(btrim(b.cun_financial_portal_bank_id), '')) AS legacies,
        count(DISTINCT nullif(upper(btrim(coalesce(b.bic,''))), '')) AS bics
 FROM res_bank b GROUP BY 1 HAVING count(*)>1
)
INSERT INTO cun_bank_omitidos(remove_id,name,reason)
SELECT b.id,b.name,'BIC o ID histórico incompatible'
FROM res_bank b JOIN candidates c
  ON c.key=lower(regexp_replace(btrim(b.name), '[[:space:]]+', ' ', 'g'))
WHERE c.legacies>1 OR c.bics>1;

-- No tocar identificadores de terceros que puedan volver a cargar un registro.
INSERT INTO cun_bank_omitidos(remove_id,name,reason)
SELECT DISTINCT p.remove_id,p.name,'ID externo de otro módulo requiere inspección'
FROM cun_bank_merge_plan p JOIN ir_model_data i
  ON i.model='res.bank' AND i.res_id=p.remove_id
WHERE i.module NOT IN ('__import__','__export__');

-- La base puede contener otras referencias FK de addons adicionales.
-- Solo se reasignan tres campos bancarios conocidos; si existe otro FK con datos, se omite ese banco.
DO $references$
DECLARE r record; n integer;
BEGIN
 FOR r IN
   SELECT format('%I.%I', n.nspname,t.relname) AS table_name,
          t.relname AS table_base,
          a.attname AS field_name
   FROM pg_constraint c
   JOIN pg_class t ON t.oid=c.conrelid
   JOIN pg_namespace n ON n.oid=t.relnamespace
   JOIN pg_attribute a ON a.attrelid=t.oid AND a.attnum=c.conkey[1]
   WHERE c.contype='f' AND c.confrelid='res_bank'::regclass
     AND cardinality(c.conkey)=1
 LOOP
   IF (r.table_base,r.field_name) IN (
      ('res_partner_bank','bank_id'),
      ('cun_erp_provider_application','bank_id'),
      ('cun_erp_provider_change_request','proposed_bank_id')
   ) THEN CONTINUE; END IF;
   EXECUTE format(
     'INSERT INTO cun_bank_omitidos(remove_id,name,reason)
      SELECT p.remove_id,p.name,%L FROM cun_bank_merge_plan p
      WHERE EXISTS (SELECT 1 FROM %s t WHERE t.%I=p.remove_id)',
      'Referenciado por '||r.table_name||'.'||r.field_name,
      r.table_name,r.field_name
   );
 END LOOP;
 -- Odoo guarda ciertas referencias genéricas sin FK: bloquear si existen.
 FOR r IN SELECT * FROM (VALUES
  ('ir_attachment','res_model'), ('mail_message','model'),
  ('mail_activity','res_model'),('mail_followers','res_model')
 ) AS x(tbl,model_column) LOOP
   IF to_regclass(r.tbl) IS NOT NULL
      AND EXISTS(SELECT 1 FROM information_schema.columns WHERE table_name=r.tbl AND column_name=r.model_column)
      AND EXISTS(SELECT 1 FROM information_schema.columns WHERE table_name=r.tbl AND column_name='res_id') THEN
     EXECUTE format(
       'INSERT INTO cun_bank_omitidos(remove_id,name,reason)
        SELECT p.remove_id,p.name,%L FROM cun_bank_merge_plan p
        WHERE EXISTS(SELECT 1 FROM %I x WHERE x.%I=%L AND x.res_id=p.remove_id)',
       'Referencia indirecta en '||r.tbl,r.tbl,r.model_column,'res.bank'
     );
   END IF;
 END LOOP;
 -- Referencias históricas genéricas en ir.property (cuando existe ese modelo).
 IF to_regclass('ir_property') IS NOT NULL AND EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_name='ir_property' AND column_name='value_reference'
 ) THEN
    INSERT INTO cun_bank_omitidos(remove_id,name,reason)
    SELECT p.remove_id,p.name,'ir_property.value_reference'
    FROM cun_bank_merge_plan p
    WHERE EXISTS (
      SELECT 1 FROM ir_property x
      WHERE x.value_reference='res.bank,'||p.remove_id::text
    );
 END IF;
END $references$;

DELETE FROM cun_bank_merge_plan p
WHERE EXISTS (SELECT 1 FROM cun_bank_omitidos e WHERE e.remove_id=p.remove_id);

-- Volver a comprobar que no hay planes encadenados.
DO $chains$
BEGIN
 IF EXISTS (SELECT 1 FROM cun_bank_merge_plan a JOIN cun_bank_merge_plan b ON a.keep_id=b.remove_id) THEN
   RAISE EXCEPTION 'Plan encadenado no permitido: transacción cancelada';
 END IF;
END $chains$;

-- Mantener el legado si el superviviente aún no lo tiene.
UPDATE res_bank b
SET cun_financial_portal_bank_id=old.cun_financial_portal_bank_id
FROM cun_bank_merge_plan p JOIN res_bank old ON old.id=p.remove_id
WHERE b.id=p.keep_id
  AND nullif(btrim(b.cun_financial_portal_bank_id),'') IS NULL
  AND nullif(btrim(old.cun_financial_portal_bank_id),'') IS NOT NULL;

-- Reasignar todas las cuentas, solicitudes y propuestas a banco sobreviviente.
UPDATE res_partner_bank pb SET bank_id=p.keep_id
FROM cun_bank_merge_plan p WHERE pb.bank_id=p.remove_id;
DO $portal_refs$
BEGIN
 IF to_regclass('cun_erp_provider_application') IS NOT NULL THEN
   UPDATE cun_erp_provider_application a SET bank_id=p.keep_id
   FROM cun_bank_merge_plan p WHERE a.bank_id=p.remove_id;
 END IF;
 IF to_regclass('cun_erp_provider_change_request') IS NOT NULL THEN
   UPDATE cun_erp_provider_change_request a SET proposed_bank_id=p.keep_id
   FROM cun_bank_merge_plan p WHERE a.proposed_bank_id=p.remove_id;
 END IF;
END $portal_refs$;

-- Actualizar el destino de IDs de importación que ya existían.
UPDATE ir_model_data i SET res_id=p.keep_id
FROM cun_bank_merge_plan p
WHERE i.model='res.bank' AND i.res_id=p.remove_id
  AND i.module IN ('__import__','__export__');

-- Solo borrar duplicados sin referencias bloqueantes.
DELETE FROM res_bank b USING cun_bank_merge_plan p WHERE b.id=p.remove_id;

-- Registrar TODOS los IDs externos del CSV antiguo contra registros ya existentes;
-- NO inserta bancos ni modifica disponibilidad del portal.
CREATE TEMP TABLE cun_bank_csv_refs (
 external_name text PRIMARY KEY, bank_name text NOT NULL, legacy text
) ON COMMIT DROP;
INSERT INTO cun_bank_csv_refs(external_name,bank_name,legacy) VALUES
 ('cun_bank_portal_10','Banco AV Villas','10'),
 ('cun_bank_portal_11','Banco GNB Sudameris','11'),
 ('cun_bank_portal_12','Banco Popular','12'),
 ('cun_bank_portal_13','Bancamía','13'),
 ('cun_bank_portal_14','Banco Mundo Mujer','14'),
 ('cun_bank_portal_15','Banco W','15'),
 ('cun_bank_portal_16','Banco Falabella','16'),
 ('cun_bank_portal_17','Banco Finandina','17'),
 ('cun_bank_portal_18','Banco Serfinanza','18'),
 ('cun_bank_portal_19','Banco Pichincha','19'),
 ('cun_bank_portal_20','Banco Coopcentral','20'),
 ('cun_bank_portal_21','Banco Santander Colombia','21'),
 ('cun_bank_portal_22','Banco J.P. Morgan Colombia','22'),
 ('cun_bank_portal_23','Citibank Colombia','23'),
 ('cun_bank_portal_24','Banco BTG Pactual','24'),
 ('cun_bank_portal_25','Lulo Bank','25'),
 ('cun_bank_portal_27','Mibanco','27'),
 ('cun_bank_portal_28','Ban100','28'),
 ('cun_bank_portal_29','Banco Contactar','29'),
 ('cun_bank_portal_30','Bancoomeva','30'),
 ('cun_bank_portal_31','Banco Unión','31'),
 ('cun_bank_portal_32','Revolut Bank Colombia','32'),
 ('cun_bank_portal_nu_colombia','Nu Colombia',NULL),
 ('cun_bank_portal_nequi','Nequi',NULL);

DO $csv_ids$
DECLARE ref record; found_id integer; matches integer; existing record;
BEGIN
 FOR ref IN SELECT * FROM cun_bank_csv_refs LOOP
   -- ID legado y nombre deben ser coherentes: no se enlaza uno ambiguo.
   SELECT count(*), min(b.id) INTO matches,found_id FROM res_bank b
   WHERE lower(regexp_replace(btrim(b.name),'[[:space:]]+',' ','g')) =
         lower(regexp_replace(btrim(ref.bank_name),'[[:space:]]+',' ','g'))
      OR (ref.legacy IS NOT NULL AND b.cun_financial_portal_bank_id=ref.legacy);
   IF matches<>1 THEN
     RAISE NOTICE 'CSV %: % coincidencias; NO se vinculó (revisión manual)',ref.bank_name,matches;
     CONTINUE;
   END IF;
   SELECT i.model,i.res_id INTO existing FROM ir_model_data i
     WHERE i.module='__import__' AND i.name=ref.external_name;
   IF FOUND THEN
     IF existing.model<>'res.bank' OR existing.res_id<>found_id THEN
       RAISE NOTICE 'CSV %: ID externo apunta a un registro distinto; NO se modificó',ref.bank_name;
     END IF;
   ELSE
     INSERT INTO ir_model_data (module,name,model,res_id,noupdate)
       VALUES ('__import__',ref.external_name,'res.bank',found_id,false);
   END IF;
 END LOOP;
END $csv_ids$;

-- Comprobación final de seguridad antes de confirmar.
DO $finalcheck$
DECLARE missing integer; removed integer; skipped integer;
BEGIN
 SELECT count(*) INTO missing FROM res_partner_bank pb
   JOIN cun_bank_merge_plan p ON pb.bank_id=p.remove_id;
 IF missing<>0 THEN RAISE EXCEPTION 'Persisten cuentas referenciando bancos eliminados'; END IF;
 SELECT count(*) INTO removed FROM cun_bank_merge_plan;
 SELECT count(DISTINCT remove_id) INTO skipped FROM cun_bank_omitidos;
 RAISE NOTICE 'Consolidación segura: % bancos duplicados eliminados; % pendientes por conflictos o relaciones. Base: %',
              removed,skipped,current_database();
END $finalcheck$;
COMMIT;

-- RESULTADOS (se ejecutan al finalizar el mismo SQL):
SELECT current_database() AS base,
       count(*) AS total_bancos,
       count(*) FILTER(WHERE cun_is_financial_portal_bank) AS disponibles_portal,
       (SELECT count(*) FROM res_partner_bank) AS cuentas_conservadas
FROM res_bank;
SELECT lower(regexp_replace(btrim(name),'[[:space:]]+',' ','g')) AS nombre_normalizado,
       count(*) AS repetidos, string_agg(id::text||':'||name,' | ' ORDER BY id) AS bancos
FROM res_bank GROUP BY 1 HAVING count(*)>1 ORDER BY 1;
-- Exporta esta última consulta si deseas probar una importación repetida.
-- No uses el CSV viejo con campos de disponibilidad que podrían reactivarse.
SELECT '__import__.'||i.name AS id, b.name AS name
FROM ir_model_data i JOIN res_bank b ON b.id=i.res_id
WHERE i.module='__import__' AND i.model='res.bank' AND i.name LIKE 'cun_bank_portal_%'
ORDER BY b.name,i.name;
