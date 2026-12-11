# CUN 20.48 — Bancos y migración de proveedores

## Dos operaciones independientes
**Bancos Portal Financiero** es una vista del modelo nativo `res.bank`. Los bancos se importan allí con **Acciones > Importar registros**, NO desde Migraciones. El CSV debe mapear `id` (ID externo), `name` (Nombre), `cun_is_financial_portal_bank` (Disponible en Portal CUN) y `cun_financial_portal_bank_id` (ID legado, si existe). El banco se crea una sola vez: actualizar el módulo no debe recrearlo. Evitar reimportar el mismo CSV porque puede revertir ajustes de disponibilidad.

**Migraciones** importa proveedores históricos con XLSX/XML, y consulta bancos existentes en `res.bank`; nunca crea bancos. El proveedor aprobado se almacena como `res.partner` y su cuenta como `res.partner.bank` vinculada por `bank_id`.

## Columna bancaria en la plantilla de migración
El XLSX de cuatro hojas (`PROVEEDORES`, `CATEGORIAS`, `BANCOS`, `DOCUMENTOS`) sigue siendo válido. En la hoja BANCOS, `bank_external_id` acepta:
- ID Portal Financiero legado: `1` Bancolombia, `2` Davivienda, etc.
- ID externo Odoo importado: `__import__.cun_bank_portal_nu_colombia` o `__import__.cun_bank_portal_nequi`.
- `name:Nombre exacto` como alternativa para registros existentes sin ID legado ni externo conocido (solo si hay una coincidencia inequívoca).

El banco debe existir ANTES de migrar. Las referencias vacías, duplicadas o desconocidas bloquean la fila. Un banco archivado se reconoce para preservar referencias históricas, pero no se reactiva. El CSV adjunto `REFERENCIAS_BANCOS_PARA_MIGRACION_20_48.csv` es un mapa de referencias, NO se importa como catálogo.

## Riesgos de la migración que requieren decisión funcional
1. Se importan proveedores con estado origen `ACTIVO`, los demás se omiten.
2. La importación permite registros **Válido** o **Advertencia**. Una advertencia por documentos ausentes puede generar una solicitud aprobada marcada `cun_migration_incomplete=True`. Definir con Cumplimiento si ello se permite o si debe bloquearse.
3. `Validar existencia en S3` está apagado por defecto. Activarlo para verificar que los PDF referenciados existan. Sin esa opción no se verifica la existencia real de los archivos.
4. La certificación bancaria se trata con máximo 30 días. Definir tratamiento especial para evidencia histórica anterior a la regla vigente.
5. Validar identidad, correo único, cuenta bancaria única y creación de usuario Portal (sin migrar contraseñas).

## Prueba de visto bueno
1. Abrir **Bancos Portal Financiero**, quitar el filtro `Disponibles en portal`, revisar archivados y buscar duplicados por nombre e ID legado.
2. Cargar un banco nuevo en **esa lista** (no en Migraciones), marcar Disponible en Portal CUN; comprobar que aparezca en el portal público.
3. Desmarcarlo, actualizar el módulo y confirmar que NO se reactiva ni se recrea.
4. En **Migraciones**, cargar el Excel original; simular con `bank_external_id=2` y confirmar banco Davivienda.
5. Simular `__import__.cun_bank_portal_nequi` con Nequi importado. Confirmar que no crea otro banco.
6. Simular referencia bancaria vacía: ERROR. Duplicada: ERROR. `name:Nombre exacto`: solo una coincidencia.
7. Validar con S3 activado si las credenciales están disponibles. Revisar mensajes de documentos faltantes; NO aprobar cumplimiento por una línea con Advertencia sin autorización.
8. Importar un proveedor en una base de QA, comprobar `res.partner`, `res.partner.bank.bank_id`, solicitud CUN, lote y usuario Portal si aplica.
9. Repetir importación del mismo ID externo y comprobar que no crea duplicados de proveedor ni de cuenta.

## SQL diagnóstico (solo lectura)
```sql
SELECT id, name, active, cun_is_financial_portal_bank,
       cun_financial_portal_bank_id
FROM res_bank ORDER BY name;

SELECT cun_financial_portal_bank_id, COUNT(*)
FROM res_bank
WHERE COALESCE(TRIM(cun_financial_portal_bank_id), '') <> ''
GROUP BY cun_financial_portal_bank_id HAVING COUNT(*) > 1;

SELECT pb.id, p.name AS proveedor, b.name AS banco,
       pb.acc_number, pb.cun_account_type
FROM res_partner_bank pb JOIN res_partner p ON p.id=pb.partner_id
LEFT JOIN res_bank b ON b.id=pb.bank_id
ORDER BY pb.id DESC LIMIT 30;
```

## Alcance de comprobaciones
Pruebas aisladas del resolutor bancario, sintaxis Python y XML y comprobación de ZIP. No hay acceso a la BD Odoo local, por lo que la importación y sus resultados necesitan validación en la instancia de QA.
