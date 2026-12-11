# Validación CUN de bancos nativos – 19.0.8.20.44

## Modelo nativo conservado
- `res.bank`: catálogo; `cun_is_financial_portal_bank=True` para habilitar en portal. `cun_financial_portal_bank_id` es solo referencia a ID histórico de integración; no sustituye el ID de Odoo.
- `cun.erp.provider.application.bank_id`: Many2one real a `res.bank`.
- `res.partner.bank`: cuenta bancaria cuando se aprueba; relaciona `partner_id`, `bank_id`, `acc_number`, `acc_holder_name`, `cun_account_type` y `cun_source_application_id`.
- `cun.erp.provider.change.request`: ajustes aprobados actualizan `res.partner.bank` y la solicitud sin nuevo catálogo.

## Migración / catalogo
Sincroniza 31 bancos con nombre y alias controlados según referencia Fogafín/SFC de 2026; se respetan IDs históricos 1–28. No duplica por nombres legales equivalentes, no fusiona bancos, ni reescribe cuentas antiguas. Si hay dos candidatos ambiguos registra `WARNING` y requiere inspección manual. No reactiva bancos archivados, no fuerza cambio de razón social/nombre previo. No añade billeteras/compañías de financiamiento como bancos.

## Consulta solo lectura en Odoo shell
```python
banks = env['res.bank'].sudo().with_context(active_test=False).search([('cun_is_financial_portal_bank','=', True)], order='name')
[(b.id,b.name,b.active,b.cun_financial_portal_bank_id) for b in banks]
```
```python
accounts = env['res.partner.bank'].sudo().search([('partner_id.supplier_rank','>',0)],limit=20)
[(a.partner_id.display_name,a.bank_id.id,a.bank_id.name,a.acc_number,a.cun_account_type) for a in accounts]
```

## Casos críticos
1. Banco existente `Banco Davivienda S.A.` se reutiliza al sincronizar, sin crear nuevo `Davivienda`.
2. Registro histórico `Scotiabank Colpatria` sigue vinculado a cuentas y se reconoce en el certificado asociado con `DAVIbank`.
3. `DAVIbank` y `Davivienda` son entidades distintas; no deben unir cuentas.
4. Banco archivado conserva su historia y no es habilitado por actualización.
5. Crear y aprobar una solicitud con banco autorizado y documentos reales debe generar una cuenta en `res.partner.bank` con el mismo ID de `res.bank`.
6. Ejecutar dos actualizaciones del addon no duplica banco ni cuenta del proveedor.
7. Si hay un alias duplicado, resolver manualmente la coincidencia antes de dar visto bueno.

**Nota:** no hay prueba integrada contra la base del usuario; hacer respaldo y verificar con QA. Los ejemplos PDF incluidos en el kit se rechazan al ser simulados; para aceptación positiva usar archivos reales autorizados.
