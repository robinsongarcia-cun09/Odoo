# Ajustes manuales Fase 1 — 2026-08-20

Cambios realizados sin avanzar de fase:

1. `res.partner.cun_financial_portal_id` cambió de `Integer` a `Char`.
2. Se agregaron 36 subcategorías del Portal Financiero usando `res.partner.category`.
3. Las subcategorías usan `parent_id` para pertenecer a una de las 6 categorías principales.
4. Se conserva el `cun_external_id` de cada subcategoría.
5. No se inventó `cun_external_code` para subcategorías porque la API no lo entrega.
6. Se mejoró la vista de categorías mostrando padre, ID externo y código externo.
7. Se agregó icono CUN para la aplicación en `static/description/icon.png`.
8. El menú raíz usa `web_icon`.
9. No se implementaron portal público, login CUN, banco, S3, aprobación ni API REST.

## Validación manual esperada

- Actualizar el módulo.
- Verificar que ID Portal Financiero quede vacío cuando no exista.
- Verificar 42 registros marcados como categorías de proveedor: 6 padres + 36 hijos.
- Verificar que cada subcategoría tenga el padre correcto.
- Verificar que el icono nuevo aparezca en el lanzador.

10. Se corrigió la selección de tipo de persona en solicitudes:
    - la lógica persistente sigue usando `is_company`;
    - la interfaz ahora muestra `Persona natural` y `Persona jurídica`;
    - el selector de interfaz está sincronizado mediante compute/inverse;
    - `is_company` queda oculto en el formulario para evitar duplicidad visual.

11. Se agregó notificación al enviar una solicitud:
    - correo a todos los usuarios activos del grupo Aprobador de proveedores;
    - actividad Odoo tipo To Do para cada aprobador;
    - la solicitud permanece Enviada si falla SMTP;
    - el error de correo queda visible y puede reintentarse;
    - plantilla CUN con enlace directo a la solicitud.
12. Se agregaron estados técnicos de correo/actividad de envío para validación manual.

13. Se corrigió la UX de rechazo:
    - el botón Rechazar abre ahora un wizard modal;
    - el wizard solicita obligatoriamente el motivo;
    - Confirmar rechazo ejecuta el workflow existente;
    - el motivo queda visible en la solicitud una vez rechazada;
    - se mantiene el correo CUN de rechazo ya existente.
14. Durante la revisión se corrigió el helper recursivo de tests `_submit_without_external_notifications`.

15. Fase 2 iniciada manualmente:
    - información tributaria agregada a la solicitud;
    - información bancaria agregada a la solicitud;
    - banco obligatorio antes de enviar;
    - subcategoría obligatoria antes de enviar;
    - categorías padre ya no son seleccionables en el onboarding;
    - catálogo de bancos reutiliza `res.bank`;
    - 9 bancos del Portal se mapean idempotentemente por ID externo/nombre;
    - solicitudes rechazadas pueden archivarse; otros estados no.
16. La aprobación continúa bloqueada y no se crea `res.partner.bank` todavía.

17. Fase 3 iniciada manualmente:
    - se creó `cun.erp.provider.document` para metadata;
    - documentos obligatorios: RUT, Documento de identidad, Referencia bancaria;
    - solo PDF;
    - Referencia bancaria con fecha obligatoria y máximo 30 días;
    - se creó wizard TransientModel para subir a `/api/v1/s3/upload`;
    - el `Binary` existe solo en el wizard temporal (`attachment=False`);
    - Odoo persiste metadata, `storage_key` y respuesta S3, no el PDF;
    - los documentos pueden cargarse/reemplazarse únicamente en Borrador;
    - `Enviar solicitud` exige los tres documentos cargados.
18. La aprobación continúa bloqueada.

19. Ajuste del contrato S3 real:
    - `/s3/upload` devuelve `fileName` y `bucket`;
    - `storage_key` guarda ahora el `fileName` REAL devuelto por la API;
    - `s3_custom_name` conserva el `customName` enviado;
    - `s3_bucket` conserva el bucket devuelto;
    - se agregó backfill idempotente para documentos cargados con la versión anterior.
20. Se agregó visualización de PDF:
    - GET `/api/v1/s3/download`;
    - parámetros `key` y `expiresIn`;
    - `key` usa exactamente `storage_key`;
    - la URL prefirmada se abre en una nueva pestaña;
    - expiración por defecto: 360 segundos.

21. Hotfix Fase 4 schema-safe:
    - se eliminó la necesidad de columnas nuevas en res.partner;
    - no se añaden columnas nuevas a res.partner.bank;
    - no se añaden columnas nuevas a cun.erp.provider.application;
    - no se añade partner_id persistente a documentos;
    - aprobación reutiliza únicamente campos existentes de Fases 1-3;
    - tributaria original se conserva en cun_financial_portal_source_data;
    - documentos del proveedor se muestran mediante campo Many2many calculado no almacenado;
    - errores/reintentos se trazan en chatter.
22. Motivo:
    - la versión 19.0.4.0.0 definía campos persistentes nuevos y, al arrancar Odoo
      antes de ejecutar upgrade del módulo, el ORM intentó leer columnas que aún
      no existían en PostgreSQL.

23. Fase 4 — validación temprana de identificación:
    - selector backend limitado a CC y NIT del catálogo colombiano;
    - NIT + Persona natural se bloquea antes de Enviar/Aprobar;
    - NIT menor a 9 dígitos se bloquea;
    - NIT con DV se valida;
    - NIT base sin DV (9-10 dígitos) calcula DV y se normaliza para Odoo;
    - CC valida solo dígitos y no permite cero inicial;
    - Reintentar aprobación vuelve a validar identificación antes de sincronizar.
24. Chatter:
    - mensajes HTML de aprobación/error ahora usan Markup y no muestran etiquetas
      <br/> / <strong> como texto literal.

25. Fase 5A — Registro público / Validación:
    - ruta pública `/proveedores/registro`;
    - link `Regístrate aquí` desde `/web/login`;
    - interfaz CUN con fondo azul, tarjeta blanca y stepper;
    - validación Persona natural / jurídica + CC / NIT;
    - proveedor aprobado muestra acceso al Portal;
    - Enviada / En revisión / Error de sincronización bloquean nueva solicitud;
    - Rechazada permite nueva solicitud;
    - al validar correctamente se crea inmediatamente CUN-PROV-xxxxx en Borrador;
    - un borrador público anterior se archiva y reemplaza;
    - un borrador interno nunca se elimina automáticamente.
26. Opción A implementada sin columnas nuevas Phase 5:
    - `provider_name`, `email` y `economic_sector_id` dejan de ser required a nivel ORM;
    - siguen siendo obligatorios en formulario interno y en `action_submit`;
    - `is_public_registration` es calculado/no almacenado a partir de `create_uid`;
    - no se añade una columna para marcar el origen público.

27. Hotfix 19.0.5.0.1 — herencia de login Odoo 19:
    - el template `web.login` usa `t-attf-class` en el formulario;
    - el XPath anterior buscaba `@class='oe_login_form'` y Odoo no lo encontraba;
    - se reemplazó por el ancla estable `//div[@id='oe_structure_login_bottom']`;
    - no cambia modelos, seguridad, base de datos ni lógica de Fase 5A.

28. Fase 5B — Datos básicos del registro público:
    - después de Validación correcta redirige a `/proveedores/registro/datos-basicos`;
    - usa exclusivamente el Borrador público guardado en la sesión;
    - no permite editar solicitudes Enviadas/Aprobadas ni borradores internos;
    - solicita nombre/razón social, sector, email, teléfono, dirección,
      departamento y ciudad;
    - país queda fijo en Colombia;
    - tipo/número de identificación son solo lectura;
    - departamento/ciudad se validan también en servidor;
    - email se normaliza con `email_normalize`;
    - ciudades se filtran en navegador por departamento usando JS aislado;
    - al guardar permanece en Borrador y Fase 5C continuará con Categorías.
29. Compatibilidad Website:
    - la página de registro sigue llamando `web.frontend_layout`;
    - usa `no_header` / `no_footer`;
    - CSS y JS están encapsulados con selectores CUN;
    - no se añade `website` como dependencia obligatoria.

30. Hotfix 19.0.5.1.1 — convivencia con Website:
    - `/proveedores/registro` y `/proveedores/registro/datos-basicos`
      ahora declaran `website=True`;
    - esto asegura que, cuando el módulo Website está instalado, Odoo
      inicialice `request.website` y el contexto frontend antes de renderizar
      `web.frontend_layout` y sus herencias de Website;
    - `multilang=False` mantiene las rutas funcionales en la URL acordada;
    - Website NO se agregó como dependencia obligatoria;
    - no se modifican modelos, tablas, seguridad ni datos de Fases 1-4.
31. Nota de diagnóstico:
    - los `ValueError: No possible route found for incoming message...`
      reportados en fetchmail pertenecen al cron de correo entrante y NO son
      la excepción del GET `/proveedores/registro`.

32. Fase 5 — cambio de arquitectura solicitado:
    - NO se crea `cun.erp.provider.application` al validar el documento;
    - NO se guarda Borrador público durante Datos básicos/Categorías/Tributaria/Banco;
    - todos los datos intermedios se mantienen únicamente en la sesión HTTP;
    - al entrar de nuevo desde cero a `/proveedores/registro`, la sesión del wizard se limpia;
    - el consecutivo CUN-PROV solo se consume al final.
33. Registro público completo:
    - Validación → Datos básicos → Categorías → Información tributaria
      → Información bancaria → Documentos;
    - cada botón Siguiente redirige al paso siguiente;
    - categorías múltiples usando el catálogo CUN ya existente;
    - banco usando `res.bank` ya sincronizado;
    - documentos PDF se cargan a S3 únicamente al pulsar `Enviar solicitud`;
    - referencia bancaria exige fecha <= 30 días y no futura.
34. Persistencia final:
    - solo después de validar los seis pasos se crea la solicitud;
    - se crean los tres metadatos `cun.erp.provider.document`;
    - inmediatamente se ejecuta `action_submit()`;
    - el resultado persistido queda en `Enviada`, no como Borrador incompleto;
    - proveedor operativo/usuario Portal siguen creándose únicamente en aprobación.
35. Modelo:
    - `provider_name`, `email` y `economic_sector_id` vuelven a `required=True`
      a nivel ORM porque ya no existen borradores públicos incompletos.
36. Corrección visual:
    - el contexto QWeb usa `zip_code` y evita mostrar `<class 'zip'>`.

37. Hotfix 19.0.5.2.1 — schema-safe:
    - se mantiene el nuevo flujo sin Borrador público;
    - `provider_name`, `email` y `economic_sector_id` NO vuelven a required=True
      a nivel ORM para evitar cambios NOT NULL durante el upgrade;
    - siguen siendo obligatorios en la vista interna y en
      `_validate_submission_completeness()`;
    - el registro público final siempre los exige antes de crear la solicitud;
    - no se agrega, elimina ni altera ninguna columna.

38. Hotfix 19.0.5.2.2 — Session API Odoo 19:
    - se eliminó `request.session.modified = True`;
    - Odoo 19 no expone el atributo Flask-style `Session.modified`;
    - asignar/eliminar claves en `request.session` es suficiente para persistir
      la sesión del wizard;
    - corrige el 500 al abrir `/proveedores/registro`;
    - no cambia modelos, tablas, seguridad ni lógica del flujo.

39. Fase 5 final — Finalización del registro:
    - se agrega séptimo paso `/proveedores/registro/finalizacion`;
    - muestra declaraciones de verificación, revisión 24-48 horas hábiles,
      estado de bloques y aceptación de política de privacidad;
    - URL oficial: https://cun.edu.co/politica-de-privacidad-y-manejo-de-datos/;
    - el botón final permanece deshabilitado hasta aceptar términos y el servidor
      vuelve a validar la aceptación.
40. Documentos temporales S3:
    - cada PDF se carga por separado antes de Finalización;
    - se conserva solo metadata S3 en la sesión HTTP;
    - `Ver` usa GET `/api/v1/s3/download`;
    - `Eliminar` usa DELETE `/api/v1/s3/delete?key=<fileName>`;
    - reemplazo: carga el nuevo y elimina el anterior; si el borrado anterior
      falla, intenta limpiar el nuevo y mantiene el documento previo;
    - al iniciar un registro nuevo se intenta limpiar los temporales de la sesión;
    - objetos abandonados fuera de la sesión requerirán lifecycle/limpieza S3
      cuando exista política/endpoint de listado.
41. Email duplicado:
    - bloquea Enviada, En revisión, Error de sincronización, Aprobada,
      proveedor operativo o login Odoo existente;
    - Rechazada no bloquea reutilización del email;
    - la validación se ejecuta en Datos básicos y nuevamente al enviar.
42. Persistencia:
    - no existe CUN-PROV durante pasos 1-7;
    - solo `Enviar solicitud de registro` crea solicitud/documentos y ejecuta
      `action_submit()`;
    - resultado persistido: Enviada;
    - aceptación de política se registra en chatter sin agregar columnas.
43. Confirmación:
    - mantiene 24-48 horas hábiles;
    - NO envía contraseña por correo;
    - después de aprobación se mantiene enlace seguro para que el proveedor
      configure su propia contraseña.

39. Hotfix visual 19.0.5.3.1 — Documentos:
    - se elimina la doble interacción "Seleccionar archivo" + "Cargar";
    - el input file queda oculto y un único botón azul abre el selector;
    - al seleccionar el PDF, el formulario se envía automáticamente a S3;
    - para referencia bancaria, la fecha se sincroniza con el formulario de carga;
    - si el usuario selecciona PDF sin fecha, se solicita la fecha y al completarla
      se realiza la carga automáticamente;
    - documento cargado muestra acciones Ver (verde), Eliminar (rojo) y Cargar/Reemplazar (azul).
40. Rediseño visual Documentos:
    - layout en filas amplias, similar al Portal Financiero anterior;
    - descripción izquierda, acciones derecha;
    - referencia bancaria incorpora la fecha dentro del mismo bloque;
    - mejora de espaciado, bordes, foco y responsive;
    - sin cambios de modelos, DB, seguridad o lógica S3.

41. Hotfix 19.0.5.3.2 — botón Siguiente de Documentos:
    - el controller enviaba la variable `documents_ready`;
    - el QWeb evaluaba por error `documents_complete`;
    - por eso el botón "Siguiente: Finalización" quedaba deshabilitado aun con
      los tres documentos cargados;
    - la vista ahora usa `documents_ready`;
    - el cálculo se fortaleció para exigir `storage_key` real en RUT,
      identidad y referencia bancaria, más fecha válida de referencia;
    - sin cambios de DB, modelos, seguridad ni S3.

42. Portal proveedor 19.0.6.0.0 — `/my/account`:
    - se mantiene el formulario estándar del Portal Odoo;
    - se agrega Sector económico CUN;
    - para Colombia, Ciudad usa `res.city` y filtra por Departamento;
    - `city` Char estándar se mantiene sincronizado con `city_id`;
    - tipo y número de identificación quedan en solo lectura;
    - el backend ignora intentos POST de modificar VAT/tipo de identificación;
    - cada cambio real genera una nota de trazabilidad en el chatter de `res.partner`;
    - no se agregan columnas nuevas.
43. Aprobación:
    - NIT (`rut`) fuerza `res.partner.is_company=True` / `company_type=company`;
    - Cédula (`national_citizen_id`) fuerza Persona;
    - el tipo documental es la fuente de verdad para Contactos.

44. Hotfix 19.0.6.0.1 — guardar `/my/account`:
    - el Portal estándar de Odoo valida `vat` y
      `l10n_latam_identification_type_id` como campos obligatorios;
    - la primera versión los eliminaba del POST para bloquear su edición;
    - eso provocaba `invalid_fields` al guardar;
    - ahora se mantienen en el POST, pero se fuerzan siempre con los valores
      actuales del `res.partner`;
    - resultado: pasan la validación estándar y siguen siendo inmutables desde Portal.

45. Hotfix 19.0.6.0.2 — `/my/account` muestra JSON al guardar:
    - el problema NO estaba en el redirect del controller;
    - el endpoint estándar `/my/address/submit` devuelve JSON por diseño y el
      frontend estándar debe interceptar el botón Guardar y redirigir;
    - nuestra vista eliminaba del DOM el campo estándar `city` usando `t-if`;
    - la interacción estándar `portal.customer_address` de Odoo 19 espera
      `form.city` durante su inicialización;
    - al faltar ese input, la interacción no terminaba de iniciar y el navegador
      hacía un POST HTML normal, mostrando `{"redirectUrl": "/my"}`.
46. Corrección:
    - el campo estándar `city` vuelve a existir siempre en el DOM;
    - se oculta únicamente con CSS dentro de `.cun-provider-account-form`;
    - el selector CUN `city_id` sincroniza el nombre de ciudad en el input
      estándar `city`;
    - se preserva la interacción estándar de Odoo y su redirect client-side;
    - sin cambios de DB, modelos, seguridad o rutas.

47. Hotfix 19.0.6.0.3 — validación de Ciudad en `/my/account`:
    - Odoo 19 marca dinámicamente `city` como required;
    - el CSS anterior usaba `display:none`, lo que producía:
      `An invalid form control with name='city' is not focusable`;
    - el campo estándar `city` permanece ahora focusable y fuera de pantalla;
    - el selector CUN `city_id` sincroniza el nombre al cargar, cambiar ciudad
      y justo antes de pulsar Guardar;
    - se conserva intacta la interacción estándar `portal.customer_address`.
48. Email bloqueado:
    - el correo aprobado queda readonly en `/my/account`;
    - backend fuerza siempre el email actual del `res.partner`, por lo que un
      POST manipulado tampoco puede modificarlo;
    - motivo: el email forma parte de la validación del onboarding y del acceso Portal.

49. Portal proveedor 19.0.6.1.0 — Dashboard + Perfil:
    - decisión de diseño A: conservar `portal.portal_my_home` estándar y mejorarlo;
    - se agrega resumen del proveedor sobre las tarjetas estándar de Odoo;
    - se agrega acceso `Perfil de proveedor CUN` al dashboard;
    - se muestran tarjetas financieras provisionales en cero:
      Facturas radicadas, Pagos programados, Facturas pagadas;
    - no crean lógica financiera ni modelos paralelos.
50. Ruta `/my/proveedor`:
    - perfil especializado de solo lectura;
    - datos básicos enlazan a `/my/account`;
    - categorías, tributaria, bancaria y documentos muestran etiqueta
      `Requiere aprobación`;
    - documentos aprobados pueden visualizarse de forma segura mediante S3;
    - la ruta de documento valida que el documento pertenezca al VAT del usuario Portal.
51. Cambios controlados:
    - Categorías/Tributaria: decisión B, deben ir a solicitud de cambio;
    - Bancaria: decisión B, debe ir a solicitud y aprobación;
    - Documentos: decisión B, un nuevo documento debe validarse antes de reemplazar oficial;
    - este release NO inventa todavía el workflow de solicitudes de cambio:
      será el siguiente gate funcional.

52. Hotfix 19.0.6.1.1 — acceso exclusivo Portal proveedor:
    - `supplier_rank > 0` ya NO es suficiente para identificar un proveedor CUN;
    - `cun_economic_sector_id` tampoco habilita el Portal especializado;
    - se agrega `res.partner.cun_is_approved_provider`, Boolean calculado/no almacenado;
    - solo es True si existe `cun.erp.provider.application`:
      `state = approved` y `partner_id = partner.id`;
    - además el usuario debe pertenecer a `base.group_portal`.
53. Efecto:
    - cliente Portal normal: ve `/my` estándar Odoo, sin resumen CUN ni Perfil proveedor;
    - proveedor genérico Odoo sin onboarding CUN: tampoco ve bloques CUN;
    - proveedor CUN aprobado + usuario Portal: sí ve dashboard CUN y `/my/proveedor`;
    - `/my/proveedor` y documentos siguen protegidos en backend, no solo ocultos en QWeb.
54. Seguridad:
    - la solicitud aprobada se resuelve por `partner_id` exacto, no por VAT compartido;
    - no se agregan columnas de base de datos.

55. Hotfix crítico 19.0.6.1.2 — 500 en `/my`:
    - v27 intentó endurecer el acceso buscando
      `cun.erp.provider.application.partner_id`;
    - ese campo NO existe en el modelo actual;
    - al evaluar `cun_is_approved_provider` desde `/my`, el ORM podía lanzar
      error por dominio con campo inexistente.
56. Corrección sin migración:
    - NO se agrega `partner_id` ni ninguna columna;
    - proveedor CUN aprobado se identifica mediante:
      `state=approved + VAT exacto + email validado + supplier_rank > 0`;
    - email y VAT ya están protegidos contra edición libre en Portal;
    - `/my/proveedor` y documentos usan la misma regla.
57. Los errores Fetchmail `No possible route found for incoming message`
    son independientes de este 500 y pertenecen al correo entrante.

58. Portal proveedor 19.0.6.2.0 — Solicitudes de modificación:
    - una solicitud puede incluir varios bloques;
    - estados: Borrador → Enviada → En revisión → Aprobada/Rechazada;
    - se reutiliza grupo `Aprobador de proveedores`;
    - Enviar genera email + actividad a aprobadores;
    - Rechazo exige motivo y envía correo al proveedor;
    - Aprobación aplica automáticamente cambios y deja traza en chatter del contacto;
    - solo una solicitud activa por proveedor.
59. Bloques controlados:
    - Categorías;
    - Información tributaria;
    - Información bancaria;
    - Documentos.
60. Documentos:
    - nuevos PDF quedan en S3 como pendientes;
    - documento oficial permanece intacto durante revisión;
    - aprobado: metadata nueva reemplaza documento oficial;
    - rechazado: se intenta eliminar pendiente de S3;
    - errores de limpieza S3 no bloquean el rechazo, quedan en chatter/metadata.
61. Portal:
    - `/my/proveedor` muestra historial y solicitud activa;
    - `/my/proveedor/cambios/nueva`;
    - `/my/proveedor/cambios/<id>`;
    - usuario Portal no tiene ACL directo sobre los modelos: acceso únicamente por controller con verificación de partner.

62. Ajustes preventivos del release 19.0.6.2.0:
    - eliminado form HTML anidado en la lista de documentos pendientes;
    - Eliminar usa `formaction` del formulario principal;
    - errores de documento se codifican con `quote_plus`;
    - si `res.partner.bank` expone `cun_account_type`, también se sincroniza;
    - Portal avisa guardar otros bloques antes de una carga S3 para evitar perder
      cambios todavía no enviados al servidor.

63. Hotfix 19.0.6.2.1 — captura de bloques en solicitud de cambio:
    - ya no depende exclusivamente de que el proveedor marque manualmente
      "Modificar categorías/tributaria/bancaria";
    - backend compara los valores propuestos contra la solicitud aprobada;
    - si detecta diferencias, activa automáticamente el bloque correspondiente;
    - frontend también marca visualmente el checkbox al editar un campo.
64. Hotfix aprobación:
    - operaciones internas de partner/application/documentos usan sudo después
      de que el botón ya fue restringido al grupo Aprobador;
    - si un bloque falla, Odoo muestra exactamente cuál bloque falló;
    - la transacción sigue siendo atómica: un error revierte toda la aprobación.

65. Hotfix 19.0.6.2.2 — aprobación CUN-CAMB:
    - traceback real: `KeyError: 'complete_name'`;
    - `_snapshot_for_trace()` usaba `mapped("complete_name")` sobre
      `res.partner.category`;
    - en la instalación Odoo 19 actual ese campo no existe;
    - la trazabilidad construye ahora el nombre jerárquico explícitamente:
      `Categoría padre / Subcategoría`;
    - no cambia DB, seguridad, workflow, S3 ni la lógica de rechazo.

66. Migración 19.0.7.0.0 — Excel/XML:
    - nuevo menú Proveedores CUN → Migraciones;
    - consecutivo MIG-CUN-00001;
    - soporta XLSX de 4 hojas: PROVEEDORES/CATEGORIAS/BANCOS/DOCUMENTOS;
    - soporta XML validado contra XSD v2 incluido en el módulo;
    - solo procesa estado ACTIVO;
    - Validar/Simular no modifica proveedores;
    - Importar válidos procesa cada proveedor con savepoint independiente;
    - permite importación parcial y deja errores por línea.
67. Migración y trazabilidad:
    - proveedor migrado queda como solicitud CUN Aprobada;
    - origen Migración Portal Financiero cuando la solicitud es creada por el importador;
    - partner se crea/reutiliza por VAT;
    - CUN-PROV queda vinculado al lote y external_id;
    - chatter de solicitud y contacto registra lote/origen/resultado;
    - se conserva snapshot en res.partner.
68. Portal migrado:
    - portal_access=SI crea/reutiliza usuario Portal con portal_login;
    - no envía invitación ni contraseña;
    - el usuario utiliza Restablecer contraseña estándar en caso de primer acceso/olvido;
    - portal_access=NO no crea accesos nuevos y no revoca accesos existentes automáticamente.
69. S3:
    - documentos permanecen físicamente en S3;
    - Excel/XML entrega s3_key/fileName exacto;
    - Odoo solo crea/actualiza cun.erp.provider.document;
    - faltantes generan Advertencia / migración incompleta;
    - referencia bancaria con más de 30 días se omite para respetar la regla vigente.

66. Hotfix crítico 19.0.7.0.1 — registry Odoo:
    - se elimina el import incompatible usado para localizar recursos del módulo;
    - se reemplaza por `odoo.tools.file_path`;
    - la búsqueda del XSD ocurre dentro de `_parse_xml`, no al importar el addon;
    - si falta el XSD, el fallo queda limitado a la validación del XML;
    - no hay cambios de base de datos ni de negocio en este hotfix.

67. Hotfix 19.0.7.0.3 — actualización de proveedor histórico existente:
    - la simulación podía detectar `res.partner` existente y mostrar `Actualizar`;
    - durante la importación la solicitud aprobada se buscaba por VAT + email;
    - si el correo histórico era distinto al correo actual, no se encontraba la
      solicitud existente y se intentaba crear una segunda solicitud;
    - `_check_active_duplicate()` bloqueaba correctamente esa creación con:
      `There is already an active provider application with the same identification`.
68. Nueva regla:
    - primero buscar por `cun_migration_external_id`;
    - después buscar por:
      `identification_type_id + vat + country_id + estado activo`;
    - si la solicitud encontrada está `approved`, reutilizarla y actualizarla;
    - si está `draft/sent/under_review/sync_error`, marcar conflicto y NO
      aprobarla silenciosamente;
    - el correo no se usa como identidad para decidir si es la misma solicitud.

69. Hotfix 19.0.7.0.4 — unicidad de correo de proveedor:
    - cada proveedor CUN debe tener un correo único;
    - correo repetido dentro del mismo XLSX/XML = Error;
    - correo ya perteneciente a otro contacto = Error;
    - correo asociado a otra solicitud CUN activa/aprobada = Error;
    - portal_login repetido en el mismo archivo = Error;
    - login/email de usuario Odoo perteneciente a otro partner = Error;
    - si es el mismo partner identificado por VAT, se permite reutilizar su
      propio correo/login;
    - si el mismo VAT trae un correo NUEVO, solo se actualiza cuando ese correo
      está libre.
70. La validación de correo/login se ejecuta tanto en Simular como nuevamente
    al Importar para evitar carreras entre ambas operaciones.
71. No se crea restricción SQL global sobre `res.partner.email` porque podría
    romper contactos/clientes estándar; la regla pertenece al dominio CUN.

72. Documentación 19.0.7.0.5:
    - se incorpora evidencia de revalidación `MIG-CUN-00002`;
    - estado: Total 2 / Válidos 1 / Advertencias 1 / Errores 0;
    - PF-000001 queda Actualizar/Válido;
    - PF-000002 queda Actualizar/Advertencia por documentos históricos faltantes;
    - la evidencia visual se guarda en `docs/evidencias`;
    - siguiente prueba: ejecutar nuevamente `Importar válidos`.

73. Evidencia 19.0.7.0.6 — cierre XLSX:
    - MIG-CUN-00002 termina en Importado;
    - Importados: 0 / Actualizados: 2 / Errores: 0 / Omitidos: 0;
    - PF-000001 se reutiliza sin duplicación;
    - PF-000002 se actualiza y conserva advertencia documental;
    - se valida idempotencia y control de correo/login;
    - siguiente prueba: XML validado contra XSD.

74. Evidencia 19.0.7.0.7 — validación XML:
    - MIG-CUN-00003 queda Validado;
    - Total 2 / Válidos 1 / Advertencias 1 / Errores 0 / Omitidos 0;
    - PF-000001: Actualizar / Válido;
    - PF-000002: Actualizar / Advertencia documental;
    - XML y XSD aceptados correctamente;
    - siguiente prueba: `Importar válidos`.

75. Evidencia 19.0.7.0.8 — cierre XML/XSD:
    - MIG-CUN-00003 termina en Importado;
    - Importados 0 / Actualizados 2 / Errores 0 / Omitidos 0;
    - PF-000001 y PF-000002 actualizados de forma idempotente;
    - advertencia documental histórica se conserva;
    - Migración XLSX + XML queda cerrada funcionalmente.

76. Gate 19.0.7.0.9 — Catálogo/Aprobaciones:
    - product.template estándar + subcategoría CUN;
    - elegibilidad inicial por subcategorías aprobadas del proveedor;
    - solicitud con múltiples bienes/servicios;
    - proveedor no se selecciona al crear requerimiento;
    - Compras selecciona uno o varios proveedores después de aprobación;
    - una RFQ estándar por proveedor;
    - solicitante crea/envía, Jefe inmediato y Vicerrector aprueban;
    - validación técnica condicional mediante representantes por área;
    - pendiente aclarar punto 3 y comportamiento exacto del rechazo técnico.

77. Gate 19.0.7.1.0 — cerrado:
    - nueva categoría de Aprobaciones:
      `Requerimiento de bienes y servicios CUN`;
    - solicitante crea/envía;
    - validación técnica condicional por representantes de áreas;
    - Mercadeo, Tecnología e Infraestructura como áreas iniciales;
    - observación técnica devuelve al solicitante para corrección;
    - Jefe inmediato y Vicerrector aprueban después;
    - Compras selecciona proveedores elegibles;
    - una RFQ estándar por proveedor seleccionado.
78. Se añade SQL de pre-flight solo lectura para levantar estructura real antes
    de desarrollar el formulario CPE-FO02.

79. Pre-flight 19.0.7.1.1: categoría 9 `Crear solicitudes de cotización` usa approval_type=purchase; approval_product_line tiene seller_id y purchase_order_line_id; diagnóstico reducido a dos consultas sobre APPR00003.

80. Pre-flight 19.0.7.1.2 cerrado:
    - APPR00003 tiene aprobador de solicitud status=approved;
    - no se observaron aprobadores fijos de categoría 9;
    - approval_product_line id 2 enlaza purchase_order_line id 27;
    - purchase_order id 6 / P00006 / draft / Wood Corner / 1550.20;
    - se confirma integración estándar Aprobaciones -> RFQ;
    - no crear generador paralelo de RFQ;
    - `seller_id` no debe asumirse como res.partner.id.

81. Decisión 19.0.7.1.3:
    - prohibidos usuarios/IDs/correos quemados para aprobadores CUN;
    - crear configuración de Vicerrectorías y Áreas técnicas en base de datos;
    - responsables editables por pantalla;
    - jefe inmediato por hr.employee.parent_id;
    - empleado tendrá Vicerrectoría CUN;
    - grupos de seguridad separados de la asignación funcional;
    - datos demo se crean solo en base local mediante ORM/UI.

82. Corrección 19.0.7.1.4:
    - v46 / 19.0.8.0.0 queda descartada para jerarquía HR;
    - no agregar campos custom a hr.department/hr.employee para Presidencia;
    - usar únicamente estructura estándar de Departamentos, Gerentes, Cargos y Jefes;
    - se añade SQL demo para crear departamentos/cargos en entrepite19_pruebas;
    - empleados y responsables quedan administrables desde Empleados estándar.

83. Corrección 19.0.7.1.5:
    - error detectado: hr_job.alias_id NOT NULL por hr_recruitment;
    - se elimina hr_job del SQL de jerarquía;
    - se utiliza hr.version.job_title estándar;
    - empleados, usuarios, recursos, versiones, departamentos y jerarquía se
      crean completamente por SQL;
    - script usa introspección de information_schema para columnas NOT NULL
      adicionales de módulos estándar;
    - password demo común Cun12345;
    - reinicio Odoo requerido después del SQL para hash de passwords.

84. Decisión 19.0.7.1.6:
    - Codex queda limitado a apoyo para preparar datos locales de simulación;
    - ChatGPT mantiene módulo, README, documentación, decisiones y evidencias;
    - no se pierde el objetivo principal de Aprobaciones -> RFQ -> OC -> factura -> pago.

85. Cierre RR. HH. demo 19.0.7.1.7:
    - script ORM local completado por Codex;
    - base correcta: entrepite19_pruebas;
    - 7 departamentos, 8 cargos, 8 usuarios, 8 empleados;
    - 8 autenticaciones OK;
    - segunda ejecución idempotente, sin duplicados;
    - screenshot de Vicepresidente Académico incorporado a evidencias;
    - no se modificó código HR/core ni el addon productivo;
    - fase de preparación local HR cerrada.

86. Implementación 19.0.8.0.0:
    - categoría `Requerimiento de bienes y servicios CUN` dentro de Aprobaciones;
    - integración `approval_type=purchase`;
    - extensión CPE-FO02 sobre approval.request y approval.product.line;
    - jerarquía jefe/vice derivada de HR estándar;
    - validaciones técnicas paralelas por gerente de departamento;
    - wizard de corrección técnica con motivo obligatorio;
    - retorno a estado editable y reenvío;
    - CeCo con account.analytic.account;
    - Presidente fuera del flujo;
    - sin IDs/usuarios/nombres organizacionales hardcodeados;
    - pendiente instalación y prueba runtime.

87. Hotfix 19.0.8.0.1:
    - corregido manager_approval de `no` a `required`;
    - Gerente del empleado queda como aprobador requerido estándar;
    - se conservan Aprobadores configurables de approval.category;
    - aprobadores configurados se integran como adicionales al flujo CUN;
    - se conserva Vicerrectoría/Vicerrector(a) en el CPE-FO02;
    - se agregan fechas de aprobación de jefe y Vicerrector(a);
    - evidencias de CPE-FO02 y Approval Settings incorporadas.

88. Simplificación 19.0.8.0.2:
    - administrador define los aprobadores en Approval Settings;
    - eliminada ruta dinámica técnico -> gerente -> vicerrector;
    - eliminados approval.approver CUN generados manualmente;
    - eliminado wizard de corrección técnica;
    - CPE-FO02 conserva información HR/Vicerrectoría como datos del formato;
    - Submit exige al menos un aprobador configurado;
    - ciclo de aprobación vuelve al estándar de Odoo;
    - approvals_purchase/RFQ estándar se conserva.

89. Reorganización 19.0.8.1.0:
    - eliminado formulario CPE duplicado debajo del notebook;
    - campos del solicitante integrados al encabezado estándar;
    - campos presupuestales integrados a product_line_ids estándar;
    - observaciones/condiciones agregadas después de reason estándar;
    - jefe inmediato automático Required=True;
    - Gerentes técnicos seleccionados automáticos Required=True;
    - aprobadores administrativos estándar se preservan;
    - rechazo estándar se conserva;
    - nueva acción `Devolver para corrección`;
    - campos Fondo/CeCo/Función/Rubro/Secuencia dejan de ser obligatorios;
    - CeCo usa account.analytic.account;
    - referencia visual y datos demo documentados.

90. Hotfix 19.0.8.1.1:
    - corregido XPath inválido product_line_ids/list/quantity;
    - Odoo 19 no expone la subvista list dentro del arch padre;
    - se reemplaza solo product_line_ids en su posición estándar;
    - se conservan Producto, Descripción, Unidad, Cantidad y Proveedores;
    - se agregan columnas CPE dentro de la misma lista;
    - se elimina herencia interna de approver_ids/list para evitar el mismo fallo;
    - pestaña Aprobadores permanece estándar.

91. Hotfix 19.0.8.1.2:
    - corregido Expected singleton de approval.approver durante onchange;
    - eliminado alta/baja de approvers virtuales NewId en onchange;
    - manager/técnicos se sincronizan al Submit;
    - deduplicación estricta de approval.approver por user_id;
    - si un aprobador admin coincide con manager/técnico se reutiliza;
    - evidencia del RPC y columnas presupuestales incorporada.

92. Decisión 19.0.8.1.3:
    - sin catálogo oficial, continuar con simulación presupuestal local;
    - estructura oficial del código: vicerrectoría+área/proyecto/grupo/año/registro;
    - no asumir significado de CS, CM, PA, CI;
    - CeCo por analítica estándar;
    - códigos PACI-101-5195-2026-000053 y CSCM-112-5195-2026-281016 como referencias;
    - Codex prepara datos locales/JSON, no modifica addon.

93. Catálogo presupuestal 19.0.8.2.0:
    - datos demo ORM reportados como validados/idempotentes;
    - 8 cuentas analíticas, proveedor, 29 productos y 29 supplierinfo disponibles;
    - nuevo catálogo estructurado de Vicerrectoría/Área/Proyecto/Grupo/Código;
    - approval.product.line usa cun_budget_code_id Many2one;
    - campo Char anterior se conserva como legado;
    - código completo calculado;
    - número de registro manual de 6 dígitos hasta conocer regla oficial;
    - CPE columns ocultas fuera de la categoría CUN;
    - no se cargan datos demo por manifest.

94. Presupuesto/organigrama 19.0.8.3.0:
    - Vicerrectoría presupuestal vinculada obligatoriamente a hr.department;
    - Área vinculada obligatoriamente y validada como descendiente;
    - bloque organizacional Vicerrectoría+Área calculado;
    - secuencia estándar de Proyecto (3 dígitos);
    - secuencia estándar de Registro (6 dígitos);
    - registro único por compañía;
    - CPE filtra códigos por Vicerrectoría;
    - Submit rechaza código de otra Vicerrectoría;
    - demo Capital Social documentada para preparación ORM local.

95. Hotfix/documentación 19.0.8.3.1:
    - demo Capital Social reportada como funcional e idempotente;
    - CS/CM + proyectos 112/113/114 + grupo 5195 validados;
    - códigos CSCM calculados correctamente;
    - secuencias siguientes 115 y 281019;
    - constraints presupuestales migrados de _sql_constraints a models.Constraint;
    - PostgreSQL 12 registrado como deuda de infraestructura para Odoo 19.

96. Compatibilidad 19.0.8.3.2:
    - migradas todas las declaraciones _sql_constraints restantes a models.Constraint;
    - modelos históricos de proveedores/documentos/sector incluidos;
    - cero _sql_constraints restantes en el addon;
    - validación estática Python/XML OK.

97. Aprobadores/UI 19.0.8.4.0:
    - Vicerrectoría refrescada siempre desde el solicitante actual;
    - context hierarchical_naming=False en Vicerrectoría/Dirección/Áreas técnicas;
    - buscador y tags muestran nombre corto de departamentos;
    - preview seguro de manager/técnicos/admin en pestaña Aprobadores;
    - no se crean approval.approver virtuales durante onchange;
    - líneas reales continúan creándose al Submit;
    - evidencias de Capital Social incorporadas.

98. Aprobación dinámica 19.0.8.4.1:
    - Vicerrector(a) resuelto desde manager_id de la Vicerrectoría del solicitante;
    - añadido campo Vicerrector(a) informativo al CPE;
    - añadido Vicerrector(a) a preview de aprobadores;
    - Vicerrector(a) agregado como approval.approver requerido al Submit;
    - aprobadores de categoría pasan a ser únicamente adicionales;
    - limpieza del aprobador demo fijo se realiza por ORM local, no en código.

99. CPE 19.0.8.4.2:
    - Código presupuestal mantiene su columna/posición;
    - selector usa company+active y no permite quick-create;
    - validación de Vicerrectoría queda en servidor al Submit;
    - category.has_product pasa a optional;
    - product_id deja de ser obligatorio en CPE;
    - descripción, UoM y cantidad pasan a ser mínimo obligatorio;
    - proveedor sigue opcional en etapa de requerimiento;
    - ruta RR. HH. refrescada al seleccionar categoría y al crear registro.

100. Restauración estándar 19.0.8.4.3:
    - approvers automáticos se persisten al crear/editar CPE draft;
    - onchange conserva preview y no crea NewId;
    - botón Enviar vuelve a depender del estándar con approver_ids reales;
    - product_line_ids estándar ya no se reemplaza globalmente;
    - vista CPE de líneas visible solo para categoría CPE;
    - demás flujos Approval conservan la subvista estándar;
    - prompt ORM para resincronizar borradores antiguos.

101. Requisición/Compras 19.0.8.5.0:
    - categoría renombrada visualmente a Requisición de compras;
    - sequence_code CPE conservado;
    - Sede, CUNAD y CeCo separados;
    - CeCo usa account.analytic.account;
    - formulario CPE seccionado en Solicitante/Requerimiento/Validación técnica;
    - proveedor retirado de la lista CPE del solicitante;
    - Descripción usa rótulo formal de justificación;
    - menú Requisiciones de compras agregado a Purchase/Orders;
    - menú Proveedores CUN agregado como navegación en Purchase;
    - Solicitudes proveedor/cambio reutilizan acciones existentes.

102. Hotfix/UI 19.0.8.5.1:
    - ocultados duplicados del encabezado estándar solo en CPE;
    - Referencia y Categoría integradas en sección Solicitante;
    - Fecha confirmada/Fecha estándar/Empresa ocultas en CPE;
    - editor estándar reason renderizado como HTML a ancho completo;
    - acción rota de Compras reemplazada por ir.actions.server dinámico;
    - sin IDs de categoría/usuario hardcodeados;
    - menús Proveedores CUN no tocados.

103. Hotfix 19.0.8.5.2:
    - corregido conflicto de XMLID entre ir.actions.act_window e ir.actions.server;
    - acción server usa nuevo XMLID action_cun_purchase_my_requisitions_server;
    - menú Requisiciones apunta al nuevo XMLID;
    - acción histórica no se convierte ni elimina automáticamente.

104. UI 19.0.8.5.3:
    - ocultado también el field name estándar, no solo su label, en Requisición;
    - date nativo permanece oculto;
    - nuevo cun_request_date es related writable a approval.request.date;
    - Fecha de solicitud queda como única presentación de la fecha del CPE;
    - sin duplicar datos ni afectar otras categorías Approval.

105. UI 19.0.8.5.4:
    - Studio confirmó que el residual era approval.request.date nativo;
    - modifier invisible de label/field date sobrescrito explícitamente;
    - se evita add/separator para date;
    - Fecha de solicitud continúa siendo related writable al mismo date;
    - otras categorías conservan date según has_date.

106. Hotfix 19.0.8.5.5:
    - eliminado xpath a label date_confirmed inexistente en Odoo 19;
    - se modifica únicamente field date_confirmed;
    - se conserva ocultamiento exacto del date nativo;
    - validación estática Python/XML OK.

108. Navegación 19.0.8.6.0:
    - agregado Compras > Aprobaciones de requisiciones;
    - mismo approval.request / approval.approver estándar;
    - filtro dinámico por categoría CPE y usuario aprobador;
    - no se elimina ni modifica Mis aprobaciones estándar.
