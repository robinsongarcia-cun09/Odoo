# Hotfix 19.0.8.20.144 — lectura técnica de cotización para solicitantes

## Síntoma reproducido

Al abrir RQ00107 u otra requisición por usuario interno sin rol de Compras, Odoo 19 presenta `Error de acceso ... approval.request.cun_quotation_vendor_ids`: la lectura del campo One2many requiere `read` sobre `cun.requisition.quotation.vendor`. El hotfix 143 protegió cálculos pero no atendió esa comprobación ACL del ORM.

## Corrección

- `security/ir.model.access.csv`: ACL de lectura **sin permisos de escritura, creación o eliminación** al grupo nativo `base.group_user`, únicamente para evitar la excepción al acceder a la relación técnica.
- `security/cun_erp_provider_management_groups.xml`: regla de lectura **sin resultados** para usuarios internos normales. Las reglas de cotizador y validador ya existentes siguen filtrando por asignación.
- Para Gerente de Compras, administrador del sistema y Gestor integral CUN se respetan las vías de consulta de ofertas previstas, mediante reglas de grupo explícitas; no se otorga rol integral al administrador.
- Se conserva la restricción de la pestaña «Cotización» y del comparador, el filtro «Requiere mi acción», las aprobaciones del organigrama, el campo solicitante y `no_reset_password=True`.

## Escenarios funcionales que deben probarse en localhost:1869

1. Usuario base con permiso de requisición y sin roles CUN de cotización: abrir la RQ00107, editar productos, seleccionar empleado y guardar; no debe fallar la lectura de `cun_quotation_vendor_ids`.
2. Misma cuenta: intentar acceder al modelo de proveedores invitados desde API/interfaz; debe recibir cero registros, no poder modificar, crear ni borrar cotizaciones.
3. Cotizador CUN asignado: la pestaña de cotizaciones debe ser visible y las ofertas de su requisición accesibles.
4. Validador de adjudicación: debe poder leer las ofertas de las requisiciones que tiene asignadas.
5. Responsable de Compras CUN: debe conservar los permisos heredados de cotizador/validador.
6. Gerente de Compras y admin de Odoo: conservar la lectura de ofertas sin obtener facultades de Gestor integral.
7. Comprobar el filtro «Requiere mi acción» y el flujo de aprobaciones normales.

## Alcance

Solo se cambian ACL y reglas `ir.rule` de lectura del modelo `cun.requisition.quotation.vendor`; no cambian métodos comerciales, rutas Portal, S3, facturas, contratos ni actas.

**Limitación de verificación:** pruebas estáticas OK; la prueba de la actualización real y ejecución de `web_read()` debe realizarse en Odoo 19 local con usuarios de prueba y registros reales. Si persiste un error de reglas de registro con ofertas ya existentes, obtener el traceback completo para verificar la composición de reglas en esa base.
