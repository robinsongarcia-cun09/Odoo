# Tarea para Codex — ejecutar preparación de datos en Odoo 19 local (V6)

No quiero solamente un diagnóstico ni un script sugerido: ejecuta los cambios de datos, comprueba que se guardaron y entrega evidencia. No edites el código del addon ni crees módulos. El addon V6 ya corrige los selectores y el flujo. Trabaja con Odoo Shell/ORM y, si tienes navegador, valida la interfaz. No conectes QA/producción ni envíes correos reales.

## 1. Entorno y seguridad

- URL http://localhost:1869; servidor `D:\ODOOENTREPITE19\server`; addons `D:\ODOOENTREPITE19\server\cun_addons`; addon `cun_erp_budget_management`, V6 `19.0.1.5.0`.
- Identifica proceso, Python, configuración, base de datos efectiva y compañía activa del usuario Tina Williamson. No supongas el nombre de la base. Verifica que sea la instancia local de pruebas; realiza respaldo y registra cambios para reversión. Si la V6 no está instalada, informa ese hecho y realiza únicamente la preparación de datos compatible con la versión presente. No actualices el código ni instales otros addons.
- Usa registros demo exclusivamente, reutiliza existentes, no borres, no sobrescribas datos reales o credenciales, no concedas roles globales. Si Tina u Oscar no son demo verificados, no cambies sus datos reales: crea usuario de prueba equivalente y explica la limitación. No expongas documentos reales, claves o contraseñas en el informe. Usa `@example.test` para nuevos usuarios y desactiva envío de invitaciones.
- Ejecuta de manera idempotente. Si una búsqueda es ambigua, no elijas arbitrariamente. Mantén datos por compañía. Haz commit únicamente de los datos demo verificados. Las pruebas de solicitudes pueden ejecutarse en savepoint y revertirse para no dejar estados de prueba, salvo un borrador claramente identificado que dejes disponible para la demo.

## 2. Completar el usuario que aparece en la captura

Busca por nombre exacto Tina Williamson y por el login/correo de demostración de la ficha. Identifica su `res.users` y el `hr.employee` activo vinculado mediante `user_id` de la misma compañía. Comprueba que exista exactamente un empleado activo por usuario y compañía. Si existe sin vínculo y es inequívocamente de demo, vincúlalo en lugar de duplicarlo.

En el empleado de Tina (si se verifica que es de prueba):
- `identification_id`: si está vacío, registra un documento ficticio único, por ejemplo `9900000101` si no se usa. No uses `res.partner.vat` como sustituto y no sobrescribas identificaciones existentes. Si la identificación está en otro campo, identifica la causa y completa el campo nativo con datos de demo únicamente.
- `department_id`: asigna Fábrica de Software de la vicerrectoría Servicios Digitales como ejemplo, o conserva un área demo válida ya asignada y completa su equivalencia. No cambies un departamento real.
- `parent_id`: asigna líder demo de esa área, distinto de Tina, con usuario interno activo, correo y acceso a la compañía. Si Oscar Maestro ya es su jefe y es válido para ese organigrama, conserva la relación y no le asignes el rol Revisor solo por ser jefe; no inventes una identificación para Oscar si es una persona real.
- Comprueba `work_email`, `company_id`, `active` y roles. El rol de solicitante es `cun_erp_budget_management.group_budget_user`.

## 3. Crear o completar organigrama y empleados de demostración

Usa `hr.department.parent_id` y `manager_id`, `hr.employee.parent_id`, `department_id`, `user_id`, `identification_id`, `work_email`, `company_id`. Reutiliza departamentos de prueba inequívocos; no reorganices departamentos reales. Crea dos vicerrectorías y cuatro áreas, con líderes, trabajadores y usuarios internos de prueba asociados. Cada perfil debe tener documento ficticio único si falta y un correo de prueba; asignar los padres según el organigrama. No asignar jefes a sí mismos.

| Vicerrectoría | Área | Líder de prueba | Trabajador de prueba | Categoría | Subcategorías |
|---|---|---|---|---|---|
| Servicios Digitales | Tecnología | Líder Tecnología Demo CUN | Analista Tecnología Demo CUN | Operación | Software, Infraestructura |
| Servicios Digitales | Fábrica de Software | Líder Software Demo CUN | Desarrollador Demo CUN (o Tina verificada) | Proyectos | Mantenimiento, Implementación |
| Administrativa y Financiera | Servicios Administrativos | Líder Administrativo Demo CUN | Auxiliar Administrativo Demo CUN | Operación | Bienes y servicios, Servicios públicos |
| Administrativa y Financiera | Tesorería | Líder Tesorería Demo CUN | Analista Tesorería Demo CUN | Pagos | Institucionales, Caja menor |

Crear/completar Vicerrector Digital Demo CUN y Vicerrector Financiero Demo CUN como jefes de los líderes respectivos, y un usuario administrador presupuestal demo distinto del solicitante. Asignar roles existentes mediante el ORM de Odoo 19 (verifica `res.users._fields` antes de escribir): `group_budget_user`, `group_budget_reviewer` y `group_budget_manager` (este último para aprobación y catálogo; el Revisor también aprueba; no asignar el rol finance retirado), todos bajo el prefijo `cun_erp_budget_management.`. Conservar los grupos ajenos al módulo.

## 4. Completar catálogo de clasificación (imprescindible)

En `cun.erp.budget.org`, crear o completar las dos vicerrectorías (`level='vice'`), las cuatro áreas (`area`), las categorías (`category`) y subcategorías (`subcategory`) de la tabla anterior. `parent_id` debe respetar ese orden y todos deben estar activos en la compañía de prueba. Para cada área, asignar `hr_department_id` al departamento nativo correcto. Este campo es exclusivo del nivel área. No dejar categorías huérfanas, duplicar nombres bajo el mismo padre ni compartir un departamento entre dos áreas. Comprueba que `_requester_values` de Tina devuelva documento, `reviewer_id`, `vice_id` y `area_id`.

## 5. Catálogo de códigos y finalidades

En `cun.erp.budget.code`, verificar que haya códigos activos para la compañía de prueba y mes actual/siguiente. Crear los que falten como demo, con cuenta, actividad, regional, sede, localidad, tipo, proyecto, concepto y detalle del HTML. Reutilizar el código/periodo existente. Ejemplos CC-CE-101-5105, CC-CE-102-5105, CC-CE-103-5135. Los valores assigned/available son solo referencia; no modificar saldos reales. Verifica que haya finalidades activas en `cun.erp.budget.route`, incluidas Compras y Gastos (clasificación, no integración).

## 6. Ejecutar y verificar

Con `with_user()` y compañía correcta (sin `sudo()` en operaciones del solicitante):
1. Verifica los valores de `default_get` y la creación real del borrador de Tina o su equivalente demo. Confirma identificación no vacía, vicerrectoría, área, jefe distinto, correo y compañía. Verifica que la categoría del área y sus subcategorías aparezcan usando búsqueda ORM bajo ese usuario.
2. Si está instalada V6, el solicitante debe poder seleccionar `source_id` al crear o editar borrador y leer inmediatamente campos relacionados `source_account`, `source_activity`, `budget_period`, `budget_region`, `budget_site`, `budget_concept`, etc. En navegador, valida que el selector está habilitado y que Detalle del trámite muestre la ficha antes del envío. Verifica cambio entre dos códigos, categorías y subcategorías. Si el navegador no está disponible, declara esa prueba pendiente.
3. Crear un borrador completo y enviarlo a los Revisores y Administradores de la compañía. Aprobar directamente con un usuario Revisor o Administrador elegible (V11), sin remisión financiera. Verificar que `approved_code_id == source_id` original, que nadie pueda sustituir `source_id` tras enviar y que no cambie ningún saldo. No probar contra solicitudes reales ni aprobadas existentes. Si la versión instalada es anterior a V6, no simules éxito: deja la prueba de nuevo flujo pendiente hasta actualizar.
4. Si existe `CUN-PRE-2026-00003` u otro borrador de prueba perteneciente al usuario demo, en V8 volver a seleccionar al solicitante desde el borrador para comprobar el autocompletado; no existe botón de actualización manual. No cambiar otros registros. Conserva un borrador demo completo para que pueda abrirlo desde el tablero y verificarlo visualmente.
5. Releer los datos después del commit y verificar que persisten. No declarar éxito por solo ejecutar un script o por usar superusuario.

## 7. Entrega

Informe breve con base/compañía, usuarios demo y roles, departamentos y equivalencias (IDs), documento de demo cargado o comprobado sin exponer datos reales, número de categorías/subcategorías visibles, radicado del borrador, código probado, resultados de envío/revisión/aprobación y evidencia de persistencia. Registra problemas y bloqueos por separado. Guarda el script reproducible y reversión fuera del addon. Si encuentras un problema de código, reporta archivo/línea/método sin modificarlo. El trabajo no se considera completo hasta aplicar y verificar los datos locales, o explicar exactamente qué acceso/condición lo impidió.

## Validación específica V6
Comprueba que cada usuario tenga un único nivel presupuestal efectivo en la interfaz. Para V11, los Revisores y Administradores activos de la compañía son los destinatarios de CUN-PRE-2026-00064, independientemente del jefe. No cambies el organigrama para dirigir correo. Para prueba de correo usa capturador SMTP local (Mailpit/MailHog) o buzón controlado autorizado, no envíes mensajes a direcciones reales ajenas. Revisa el correo de los usuarios con rol de revisión, la cola y el chatter; ejecuta Notificar / reintentar en la solicitud existente únicamente si está identificada como demo. Verifica que la segunda pulsación no genere duplicados y que el filtro Pendientes de mi revisión muestre el radicado con cualquier revisor elegible. Verifica delegación con cualquiera de los tres roles. No cambies código del addon.
