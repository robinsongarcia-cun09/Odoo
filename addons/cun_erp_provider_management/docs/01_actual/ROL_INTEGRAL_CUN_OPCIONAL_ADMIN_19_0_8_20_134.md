# Rol integral CUN opcional para Administradores — v19.0.8.20.134

## Situación corregida

En versiones anteriores, `group_cun_integral_flow_manager` era implicado automáticamente por `base.group_system` mediante el campo inverso `implied_by_ids`. Por eso los administradores aparecían con el rol integral y no podían dejarlo en «Sin rol integral» desde Ajustes → Usuarios. Era un privilegio operacional excesivo.

## Regla CUN vigente

- **Sin rol integral**, incluso siendo administrador técnico de Odoo: las requisiciones CPE conservan el circuito normal de aprobadores y responsables; no se activa automáticamente el aprobador integral por pertenecer a `base.group_system`.
- **Gestor integral CUN explícito**: puede utilizar el circuito excepcional y el botón «Aprobar como Gestor integral», sujeto a sus validaciones.
- **Administración técnica Odoo**: permanece intacta, al igual que los demás grupos CUN independientes (cotizador, validador, proveedores, contabilidad, firma, S3).

## Implementación

En `security/cun_erp_provider_management_groups.xml`, se actualiza el registro `group_cun_integral_flow_manager`:

```xml
<field name="implied_by_ids" eval="[(3, ref('base.group_system'))]"/>
```

El comando 3 elimina la relación histórica en una actualización existente y deja suelta la herencia en instalaciones nuevas. Se conserva `implied_ids` de Gestor integral para cuando el rol sí se asigne. No se suprimen asignaciones **explícitas** ya existentes de Gestor integral: deben revisarse y pueden retirarse manualmente desde la ficha del usuario.

En Odoo 19, `res.users.group_ids` identifica grupos asignados expresamente, mientras que `all_group_ids` suma grupos heredados. Al quitar la relación de herencia, los administradores sin asignación explícita dejan de tener el rol integral.

## Pruebas de regresión en localhost:1869

1. Respaldo de base y addon; actualizar módulo desde Aplicaciones tras reiniciar Odoo.
2. Abrir usuario administrador sin rol explícito; verificar «Operación integral CUN → Sin rol integral» y guardar.
3. Crear requisición CPE con ese usuario y radicar: exigir aprobadores normales, sin aprobador único integral.
4. Comprobar que no aparece «Aprobar como Gestor integral» y no puede ejecutarse manualmente la acción de excepción.
5. Asignar explícitamente «Gestor integral CUN» a un usuario de prueba; confirmar el modo integral y la trazabilidad.
6. Retirarle el rol; confirmar que se recupera el flujo segregado en una requisición **nueva**.
7. Repetir una prueba de cotización, validación, recepción y factura con responsables normales y comprobar que los roles ajenos no cambiaron.

**Atención:** CPEs anteriores con aprobadores ya creados conservan su historial. El cambio de rol aplica a la selección de aprobadores de nuevas requisiciones, no reescribe aprobadores de expedientes existentes.

## Alcance

No modifica compras, contratos, actas, S3, evaluación, facturas, usuarios Portal ni `no_reset_password=True`. No añade campos ni pantallas invasivas.

Validación efectuada: inspección estructural XML y pruebas estáticas; pendiente ejecutar el escenario integral sobre la base real de Odoo 19.
