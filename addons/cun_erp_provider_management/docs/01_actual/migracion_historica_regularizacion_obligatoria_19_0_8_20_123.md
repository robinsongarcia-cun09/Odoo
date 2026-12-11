# CUN — Migración histórica con regularización obligatoria (19.0.8.20.123)

## Objetivo

Importar proveedores históricos del Portal Financiero cuando **les falten** correo,
teléfono, dirección, ciudad, sector, subcategorías, cuenta bancaria o los tres
PDF CUN obligatorios. Mantener el alta de proveedores nuevos estricta; nunca
fabricar datos fiscales, archivos ni cuentas.

## Validador / importador

- **Errores reales**: identificación/NIT inválidos según las reglas vigentes,
  país/departamento no resolubles, identidad duplicada, correo informado mal
  formado o en conflicto, catálogos tributarios inválidos y solicitudes CUN
  activas incompatibles. Estas filas no se importan.
- **Advertencias importables**: contacto incompleto, sector no identificado,
  falta de subcategorías, banco ausente/duplicado/no resuelto, documentos
  omitidos o no encontrados. La importación **no** inventa esos valores.
- Cuando un registro ya existe, no se borran sus datos válidos por celdas vacías
  del Excel. Tampoco se crea `res.partner.bank` con cuenta en blanco.
- Se vincula el expediente histórico aprobado con `res.partner` y se guarda
  `cun_migration_incomplete`, `cun_migration_warning`, lote, ID externo, snapshot
  y mensajes de auditoría.
- NIT, DV y reglas fiscales siguen requiriendo comprobación documental. El
  cambio no aplica a `/proveedores/registro` ni a solicitudes nuevas.
- `portal_access` vacío equivale a NO. **No se crean** usuarios Portal por
  defecto; un proveedor sin correo deberá ser contactado por CUN y habilitado
  por un funcionario antes de poder iniciar sesión.

## Acceso Portal de proveedores históricos

La protección aplica **solo** a usuarios Portal autenticados cuyo proveedor
tenga un expediente histórico `cun_origin=migration`, aprobado y con datos
pendientes. No interviene el backend ni los flujos de contratos/OC:

- Cuando navegan a `/my`, `/my/home`, `/my/cotizaciones`, `/my/purchase`,
  `/proveedores/cotizacion/*`, o acciones CUN de actas, el servidor redirige
  al perfil para regularizar datos. También protege peticiones POST, no solo
  oculta botones.
- Se permiten `/my/account` (datos básicos), `/my/proveedor` (perfil con
  secciones categorías, tributaria, bancos y documentos) y sus rutas
  `/my/proveedor/cambios/*` para cargar archivos y enviar cambios.
- El perfil muestra indicador discreto de pendientes y enlaces a secciones,
  sin recuadros azules de ayuda. Se oculta la navegación de actas mientras esté
  incompleto. Permite consultar solicitudes de cambio y rechazos.
- Los cambios de categorías, cuentas y documentos se aprueban usando el flujo
  CUN preexistente. **Enviar ≠ aprobar.** Después de aprobar, el sistema
  recalcula el estado. La cuenta bancaria debe seguir siendo única y las
  referencias bancarias nuevas cumplen la fecha de máximo 30 días.
- Al actualizar datos básicos desde `/my/account`, se vuelve a calcular el
  estado. Cuando no queda ningún campo pendiente, el acceso se libera de forma
  automática, sin aprobación especial de un estado global.

## Criterio de completitud

Correo, teléfono, dirección, ciudad, sector económico, >=1 subcategoría CUN,
cuenta bancaria con banco/número/tipo/titular y RUT, identificación y
referencia bancaria subida con su fecha de expedición. Los PDF deben quedar
aceptados como `upload_state=uploaded`. La validación NO garantiza que una
clave S3 antigua siga existiendo salvo que se haya habilitado esa comprobación.

## Riesgos / límites

1. Quien no tiene email ni acceso Portal debe ser contactado y dado de alta
   manualmente con identidad y autorización verificadas; no se expiden claves
   masivas ni se habilita el portal por defecto.
2. El bloqueo cubre rutas de uso del Portal autenticado. Los enlaces públicos
   con tokens son credenciales de acceso independientes: las invitaciones
   anónimas requieren revisión por separado si la política pretende bloquear
   también a terceros que posean un token válido.
3. La importación no cancela órdenes existentes ni reabre contratos, recepciones
   o facturas; la regularización opera únicamente en el perfil del proveedor.
4. Pruebas reales de Odoo 19 y QA de Odoo.sh son obligatorias antes de usar en
   producción: simulación de lote grande, usuarios Portal, permisos, PDF S3,
   aprobación de cada bloque, reintentos y proveedores con datos correctos.

## Casos de QA

1. Históricos sin 3 PDFs/banco/subcategoría: simulación => advertencia, importar
   => aprobado con datos pendientes, sin cuentas ficticias ni usuario Portal
   creado por defecto.
2. Histórico completo: sin bloqueo Portal.
3. Nuevo proveedor del registro público incompleto: las validaciones estrictas
   originales siguen bloqueándolo.
4. Histórico incompleto con usuario Portal: login => Perfil; URL manual a
   cotizaciones/actas, incluso POST => Perfil; perfil y solicitudes siguen OK.
5. Completar categoría, banco y PDFs; aprobar cada solicitud CUN => se
   recalcula pendientes y se habilita el Portal solo al completar todo.
6. Solicitud de cambio rechazada => se conserva bloqueo; puede corregirse
   mediante nueva solicitud.
7. Usuario interno y proveedores no migrados: sus pantallas no cambian.
8. Proveedor sin email: registro maestro creado, no cuenta de usuario Portal;
   informar a CUN para verificación y habilitación.
