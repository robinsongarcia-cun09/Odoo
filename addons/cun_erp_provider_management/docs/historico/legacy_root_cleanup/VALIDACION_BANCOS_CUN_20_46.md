# Corrección de catálogo bancario Odoo 19 — v19.0.8.20.46

## Problema observado

Después de actualizar a 20.45, la pantalla mostraba 14 registros en `res.bank` (9 disponibles en el portal) pese a que `res_bank.py` definía 31 bancos. Causa: `data/bank_data.xml` estaba dentro de `<data noupdate="1">`, por lo que la función `cun_sync_financial_portal_banks()` no volvía a ejecutarse al actualizar un módulo instalado.

## Solución

- Ejecutar la función `<function model="res.bank" name="cun_sync_financial_portal_banks"/>` también durante las actualizaciones, **sin** `noupdate`.
- La función busca primero por `cun_financial_portal_bank_id` (legado), después por nombre completo o alias exacto y solo crea los bancos inexistentes.
- Nunca reemplaza ni combina cuentas `res.partner.bank`. No borra ni archiva `res.bank`.
- Si un banco ya tenía un ID histórico, se respeta la casilla de disponibilidad marcada/desmarcada por el administrador.
- Los registros nuevos nacen activos y disponibles para el Portal CUN.
- Se agregan Nu Colombia y Nequi como compañías de financiamiento, sin inventar IDs legados. DaviPlata continúa representada por Banco Davivienda.
- Total catálogo base: 31 bancos y 2 compañías de financiamiento. Pueden existir otros bancos históricos/externos en `res.bank`, por lo que el total de registros en pantalla puede ser mayor.

## Pasos manuales (Odoo 19 local)

1. Realizar copia de seguridad de PostgreSQL y filestore.
2. Reemplazar el addon por la versión 20.46 y reiniciar Odoo.
3. En Aplicaciones, actualizar `CUN Provider Management` (no basta refrescar el navegador).
4. Ir a Proveedores CUN → Configuración → Bancos Portal Financiero.
5. Quitar filtro `Disponibles en portal` para ver todos los bancos. Comparar bancos presentes y los marcados. La actualización debe haber añadido los inexistentes.
6. Buscar `Nu Colombia`, `Nequi`, `Banco AV Villas`, `Banco Popular`, `Banco GNB Sudameris`, `Banco Mundo Mujer`, etc.
7. Desmarcar `Disponible en Portal CUN` en un banco de prueba; actualizar otra vez: debe seguir desmarcado.
8. Registrar y aprobar un proveedor de prueba con un banco habilitado. Comprobar `res.partner.bank.bank_id = res.bank.id` y que no se crean bancos duplicados.

## Diagnóstico SQL de solo lectura

```sql
SELECT count(*) AS total_res_bank,
       count(*) FILTER (WHERE active AND cun_is_financial_portal_bank) AS disponibles_portal
FROM res_bank;

SELECT id, name, active, cun_is_financial_portal_bank,
       cun_financial_portal_bank_id
FROM res_bank
ORDER BY lower(name);

SELECT name, count(*)
FROM res_bank GROUP BY name HAVING count(*) > 1;
```

## Alcance y pruebas automatizadas

Solo cambian `models/res_bank.py`, `data/bank_data.xml`, la versión en manifest y esta documentación. Se valida estructura Python/XML y un simulador de registros con bancos preexistentes, cambios manuales de disponibilidad e importaciones repetidas. Las pruebas de migración real en PostgreSQL/Odoo deben realizarse en la instancia del usuario.
