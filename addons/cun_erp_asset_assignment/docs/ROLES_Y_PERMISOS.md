## 19.0.1.7.6 — Recepción de devolución y roles (07/12/2026)

- El asistente de recepción se guarda en servidor con las líneas obligatorias antes de abrir la ventana; se usa `res_id` y `force_save` para las referencias ocultas. No se elimina la obligatoriedad de `assignment_line_id`.
- Solicitante original (RR. HH.): inicia devolución o cambio de custodia de sus solicitudes, aunque el trabajador sea otra persona. Gestor (Almacén) y Administrador CUN: pueden iniciar y confirmar la recepción física en compañías autorizadas. El administrador hereda los permisos del gestor.
- No se amplían ACL ni se cambian firmas: individual requiere firma del colaborador y Almacén; compartido conserva firma del solicitante y Almacén. Se conserva la operación técnica vinculada, movimientos y actas. Ver `docs/DEVOLUCION_ROLES_176.md`.
- Pruebas ORM de apertura real del asistente con líneas persistidas, recepción por gestor/administrador y solicitante distinto del trabajador, pendientes de ejecución en Odoo Enterprise.

## 19.0.1.6.7 — Consulta y firma de actas por el solicitante (07/12/2026)

- Corrige el 404 del visor de firma y el AccessError sobre `stock.picking` al abrir actas preliminares. El acceso al expediente se verifica con el usuario autenticado antes de elevar exclusivamente la validación técnica de sus movimientos.
- El asistente de firma conserva las reglas de rol, fase e identidad, verifica evidencia de entrega/devolución y ejecuta la formalización interna con el expediente autorizado. Se mantiene el UID del firmante, incluso si es quien completa la segunda firma.
- Sin cambios en ACL, grupos, menús, transferencias, firmas existentes, configuración de correo, S3 ni esquema. Se conserva el envío inmediato de 1.6.6. Pruebas ORM incorporadas; ejecución real pendiente.
- Ver `docs/ACCESO_ACTAS_SOLICITANTE_167.md`.

> **Actualización 19.0.1.5.2:** Abrir ficha de colaborador con permisos nativos HR; no se conceden ACL adicionales. La ruta PDF exige grupo CUN y lectura de expediente. Los pendientes respetan las reglas de solicitudes propias y compañía. Detalle: [AJUSTES_INSTITUCIONALES_152.md](AJUSTES_INSTITUCIONALES_152.md). Las secciones anteriores se conservan como historial cuando corresponda.

# Roles y permisos de Asignación de Activos CUN

Versión 19.0.1.3.10 — tres perfiles operativos; Contabilidad siempre nativa.

| Perfil | Puede hacer | No puede hacer por sí solo |
|---|---|---|
| Solicitante de activos CUN (`group_cun_asset_user`) | Crea y consulta sus solicitudes para colaboradores autorizados | No valida inventario ni lleva depreciación |
| Gestor de activos CUN (`group_cun_asset_manager`) | Solicitudes, entregas, devoluciones, firmas, carga inicial y registro patrimonial | No recibe derechos contables |
| Administrador de activos CUN (`group_cun_asset_admin`) | Todo lo permitido al Gestor y configuración técnica y funcional de Custodia CUN | No recibe automáticamente permisos de Contabilidad ni de administración general de usuarios |
| Contabilidad nativa (`account.group_account_user`) | Gestiona `account.asset` conforme a permisos estándar | No sustituye un rol de operación de Custodia |

## Selector de usuarios

**Asignación de Activos CUN**: Solicitante / Gestor / Administrador. La pertenencia al grupo Administrador implica Gestor, que a su vez hereda los permisos operativos necesarios. No se crea un rol contable CUN.

## Compatibilidad

Se mantiene el mismo XML ID `group_cun_asset_admin`: las membresías existentes deben conservarse. Los grupos históricos `group_cun_asset_approver`, `group_cun_asset_warehouse` y `group_cun_asset_accountant` permanecen para compatibilidad pero no aparecen como opciones independientes en el selector.

## Seguridad y límites

- Reglas multicompañía de `ir.rule` sin cambios.
- Acceso a activos contables solo mediante permisos nativos de Odoo.
- Administrar usuarios y sus grupos requiere permisos nativos de Ajustes o del administrador general; ser Administrador del addon no equivale a administrador del sistema.
- Una actualización no debe alterar automáticamente las asignaciones existentes.


## Acceso y roles (19.0.1.3.11)

En **Ajustes → Usuarios → Asignación de activos CUN**, seleccionar:

- **Sin acceso**: el usuario no ve la aplicación y no puede acceder a modelos de custodia mediante ORM. En Odoo 19 este valor reemplaza visualmente a `No`, sin crear un cuarto rol.
- **Solicitante**: presenta y consulta únicamente sus solicitudes.
- **Gestor**: coordina entregas, devoluciones y seguimiento.
- **Administrador**: hereda las funciones de gestor y accede a la administración del módulo según menús autorizados.

**Contabilidad** continúa usando sus roles nativos en la aplicación Contabilidad. Ser contador NO permite abrir automáticamente Asignación de Activos CUN. Para vincular desde el registro patrimonial, el usuario debe ser Gestor/Administrador CUN **y** tener acceso contable nativo.

Los grupos históricos (Aprobador, Almacén y Consulta contable CUN) se mantienen como referencias técnicas, pero no conceden acceso al módulo ni aparecen en la selección de roles. Sus ACL obsoletas quedan inactivas. No se alteran solicitudes, inventarios, firmas ni facturas.

**Comprobación importante:** al cambiar el rol de un usuario, guardar la ficha e iniciar una sesión nueva. Si un usuario aún conserva permisos antiguos de manera explícita, revisar los grupos asignados en modo desarrollador; no se eliminan datos de membresía de usuarios automáticamente durante esta actualización.


## Compatibilidad del menú con Odoo 19 — 19.0.1.3.12

- Odoo 19 renombró el campo Many2many de seguridad de `ir.ui.menu` a `group_ids`. El anterior `groups_id` provoca un `ValueError` al actualizar el addon.
- El menú `menu_cun_asset_root` reemplaza explícitamente sus grupos permitidos para retirar accesos históricos por Contabilidad; la pertenencia al rol Solicitante (directa o heredada por Gestor/Administrador) es necesaria.
- Verificación manual: actualiza sobre `entrepite19_pruebas`; usa un usuario interno con **Sin acceso** (y sin roles heredados de Activos CUN), entra con sesión nueva y confirma que no aparece la aplicación. Repite con Solicitante y con Administrador.
- No ejecutar SQL ni borrar usuarios para solucionar este error; instalar la versión corregida y actualizar el módulo.

## Portal externo de firma
No añade roles nuevos. Los roles CUN siguen siendo Solicitante, Gestor y Administrador. El portal utiliza autorización por token de un solo uso para un acta concreta, sin privilegios generales de usuario o registro de inventario. Solo Gestor/Administrador reenvían enlaces, configuran correo alternativo o reenvían copias.

## 19.0.1.5.1 — Seguridad de responsables de almacén

| Operación | Solicitante | Gestor | Administrador CUN |
|---|---|---|---|
| Leer parámetros técnicos necesarios para operación | Sí | Sí | Sí |
| Ver campos de destinatarios y correo de configuración | No | No | Sí |
| Crear, modificar, archivar o eliminar configuración | No | No | Sí |
| Ejecutar botones de ubicación técnica y predeterminada | No | No | Sí |

La ACL `access_cun_asset_location_manager` pasa a lectura. `notification_user_ids` y `notification_email_summary` tienen seguridad por campo (`groups`). Los botones validan rol y acceso de escritura antes de operar. Se conserva la regla global por compañías autorizadas. La resolución de destinatarios utiliza `sudo()` solo en el servidor, acotada a compañía y almacén de la solicitud; los métodos son privados. Los correos efectivamente encolados permanecen en el chatter del expediente conforme a sus permisos actuales. No se crea un nuevo grupo.

## Actualización 19.0.1.6.2
Solicitante: Panel y Solicitudes, sin Ver producto. Gestor: Almacén y Custodia adicionales. Administrador: Configuración y Ver producto. El cambio de responsable compartido requiere autorización de almacén por línea. Los permisos nativos de productos de otros módulos no se modifican.
