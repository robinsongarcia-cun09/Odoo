# Validación de bancos nativos CUN — 19.0.8.20.45

## Regla de negocio

Existe un solo modelo bancario: `res.bank`. La vista de Compras → Configuración → Bancos Portal Financiero es una vista filtrable del modelo nativo, no un catálogo paralelo.

- Alta: `Nuevo` en Bancos Portal Financiero crea un `res.bank` con `cun_is_financial_portal_bank=True` por defecto. Aparece en el desplegable del registro público inmediatamente si está activo.
- Retiro del portal: desmarcar `Disponible en Portal CUN`; desaparece del desplegable, pero su `res.bank` se conserva para las cuentas existentes. **No se archiva globalmente**.
- Reincorporación: mostrar todos los bancos quitando el filtro predeterminado; activar `Disponible en Portal CUN` de nuevo.
- Actualizaciones del módulo: el catálogo inicial solo se importa al instalar, y la resincronización explícita respeta los bancos previamente vinculados con el portal deshabilitado.
- Registro de un proveedor: antes de aprobar, existe `cun.erp.provider.application`. Al aprobar, se crea o reutiliza `res.partner` y se crea o actualiza `res.partner.bank` con `bank_id` hacia el mismo `res.bank`.

## Pruebas manuales

1. Abrir Compras → Configuración → Bancos Portal Financiero. Crear `BANCO QA CUN` (solo en base QA). Verificar mismo ID en `res.bank` y visibilidad inmediata en el desplegable del portal.
2. Desmarcar **Disponible en Portal CUN** en ese registro. Verificar que desaparece del portal y que sigue existiendo en `res.bank`.
3. Quitar el filtro predeterminado **Disponibles en portal**; encontrar `BANCO QA CUN` y volver a marcar la casilla. Confirmar que reaparece en el portal.
4. Repetir con un banco usado en `res.partner.bank`: retirar del portal, verificar que la cuenta bancaria histórica conserva el mismo `bank_id` y número.
5. Actualizar el módulo y repetir el paso 2; el banco retirado NO debe reaparecer automáticamente.
6. Registrar una solicitud QA con un banco disponible y aprobarla; verificar que exista un `res.partner` y una cuenta `res.partner.bank` cuyo `bank_id` coincide con el banco del formulario.
7. Comprobar que una solicitud **no aprobada** no crea `res.partner` automáticamente; corresponde a la regla de aprobación del flujo CUN.
8. Probar que bancos archivados en Odoo no aparezcan en el portal aunque tengan el indicador CUN activado.

### Comprobaciones SQL de solo lectura (PostgreSQL QA)

```sql
SELECT id, name, active, cun_is_financial_portal_bank, cun_financial_portal_bank_id
FROM res_bank ORDER BY name;

SELECT pb.id, pb.partner_id, pb.bank_id, b.name, pb.acc_number
FROM res_partner_bank pb
JOIN res_bank b ON b.id = pb.bank_id
ORDER BY pb.id DESC LIMIT 25;
```

## Límites de validación

Se comprobaron sintaxis Python/XML y referencias estáticas. Las acciones de crear/quitar, la aprobación de proveedor y la preservación de relaciones requieren verificación en base Odoo 19 QA.
