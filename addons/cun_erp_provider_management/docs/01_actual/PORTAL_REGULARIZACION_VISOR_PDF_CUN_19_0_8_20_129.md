# CUN – Regularización dirigida y visor PDF de solicitudes de cambio

Versión: `19.0.8.20.129` · Odoo 19 Enterprise · Fecha: 2026-11-27

## 1. Objetivo

Dos ajustes de experiencia de usuario (sin modificar la migración, los requisitos, el flujo de aprobación ni la política de cuentas):

1. Mostrar en el Perfil CUN **únicamente** los campos faltantes que calcula `_cun_migration_missing_requirements()` y enlazar directamente a la sección o solicitud de cambio correspondiente.
2. Mostrar los PDF en modales sin abandonar la pantalla, tanto para el proveedor en su portal como para el aprobador en `Solicitudes de cambio`.

## 2. Regularización histórica

- El servidor sigue calculando los requisitos pendientes en cada carga del Perfil CUN; no se confía en el estado original de Excel como prueba de cumplimiento.
- Cada obligación concreta muestra su nombre: correo, teléfono, dirección, departamento, ciudad, sector, subcategorías, cuenta, RUT, identificación o certificación bancaria.
- Los datos básicos conducen a `/my/account`.
- Categorías, banco y documentos conducen a una solicitud nueva o a la solicitud activa según corresponda. Si está enviada o en revisión se explica ese estado; enviar no equivale a aprobar.
- Al aprobarse el cambio y quedar completo el expediente desaparecen las tareas. No se modificaron reglas de acceso operativo ni controles de `ir.http`.
- El bloque es pequeño; sin alertas azules extensas. El icono de información explica la necesidad de aprobación.

## 3. Vista previa PDF

**Portal**

- Los botones `Ver PDF` de documentos oficiales y pendientes usan el visor HTML `<dialog>` ya existente de CUN.
- Conserva las rutas autenticadas y la comprobación de propiedad del proveedor.
- El visor permite descargar con `?download=1` usando `Content-Disposition: attachment`. Por defecto se entrega `inline` para iframe.
- El contenido pasa por Odoo y se obtiene de AWS S3; no se muestra `storage_key` al navegador.

**Backoffice**

- El botón `Ver PDF` en `cun.erp.provider.change.document` abre `cun.requisition.pdf.viewer.wizard` en modal, como otros documentos del proyecto.
- El wizard utiliza una nueva relación `change_document_id` y una ruta interna protegida: `/cun/proveedores/cambios/documento/<id>/pdf`.
- Solo `group_cun_erp_provider_approver` o `base.group_system` pueden abrir el PDF de solicitud de cambio.
- Los documentos inexistentes o borrados se rechazan; el servicio verifica la cabecera PDF.

## 4. Pruebas funcionales en local

1. Abrir `/my/proveedor?tab=documents` con un proveedor migrado que solo tiene la certificación bancaria pendiente. Debe mostrar exclusivamente esa tarea.
2. Hacer clic en la tarea; debe abrir la solicitud existente o iniciar la solicitud documental. Si se envió, debe decir `Ver solicitud en revisión` (sin pedir cargar dos veces).
3. Subir un PDF a la solicitud documental y abrir `Ver PDF`: modal del portal, sin abrir otra pestaña. Cerrar; se conserva la pantalla.
4. Con la sesión de aprobador, abrir `CUN-CAMB-00004` y `Ver PDF` del documento pendiente: modal backend CUN y PDF visible.
5. Intentar abrir la ruta backend sin rol aprobador: respuesta HTTP 403. Intentar acceder en el portal a un documento de otro proveedor: denegación.
6. Aprobar la solicitud documental y verificar que desaparece la tarea de ese documento solo si su PDF quedó vigente.
7. Comprobar que otros documentos, cotizaciones, actas y S3 siguen trabajando igual.

## 5. Restricciones preservadas

No se cambia `no_reset_password=True`, no se crean usuarios Portal, no se alteran OC, contratos, actas, facturas, devolución, migraciones ni evaluaciones. Esta versión requiere pruebas de navegador y Odoo 19 local antes de subir a Odoo.sh.
