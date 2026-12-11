# Depreciación nativa de Odoo 19 — guía para usuarios finales

## Dónde se consulta

La custodia física y la depreciación son procesos distintos. La entrega firmada no
crea por sí sola un asiento contable ni un `account.asset`.

- **Asignación de Activos CUN → Contabilidad → Activos y depreciación**: muestra
  los registros patrimoniales del módulo, con acceso al vínculo contable.
- En un registro, usar **Vincular activo existente** y seleccionar el activo
  que ya fue creado en Contabilidad de Odoo. La compañía debe coincidir.
- Si aún no existe, usar **Crear activo en Contabilidad**. Se abre el formulario
  nativo de `account.asset`, donde Contabilidad define modelos, cuentas,
  fechas, valores y vida útil conforme a su política. Al guardar desde esa
  acción, la relación CUN se establece automáticamente.
- Cuando el registro tenga activo contable, usar **Ver depreciación en
  Contabilidad**. El calendario y los asientos pertenecen a Odoo, no a este addon.

La opción requiere únicamente los **permisos nativos de Contabilidad Odoo**
(`account.group_account_user`), sujetos a las restricciones contables y de compañía.
No existe un rol adicional CUN. Ser Solicitante o Gestor CUN no otorga acceso financiero.

## Reglas

- La compra o factura histórica no es obligatoria para la custodia.
- No todos los productos de inventario son activos depreciables; Contabilidad
  decide su capitalización.
- El módulo no calcula depreciación, no crea asientos y no da de baja activos.
- Una devolución o reasignación cambia la custodia física, no la depreciación.
- No completar valores ni vida útil sin instrucción del área contable.


## Control de permisos desde 19.0.1.3.9

La vinculación, creación y consulta de `account.asset` se autorizan únicamente con el rol nativo de Contabilidad de Odoo (`account.group_account_user`). Se elimina la necesidad de un rol contable adicional de CUN.
