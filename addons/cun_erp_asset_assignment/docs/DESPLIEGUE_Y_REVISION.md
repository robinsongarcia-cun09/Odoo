> **Actualización 19.0.1.5.2:** Actualizar sin desinstalar. Copiar módulo y respaldar BD; migración cambia siete plantillas de correo propias, no SMTP ni configuración de almacén. Reiniciar Odoo y recargar assets del navegador. Detalle: [AJUSTES_INSTITUCIONALES_152.md](AJUSTES_INSTITUCIONALES_152.md). Las secciones anteriores se conservan como historial cuando corresponda.

# Despliegue y verificación de v19.0.1.3.3

## Actualizar una base con versión 19.0.1.2.1

1. Respaldar PostgreSQL y filestore antes de actualizar.
2. Sustituir la carpeta del addon en el `addons_path` cargado efectivamente por Odoo, sin tocar `cun_erp_provider_management`.
3. Reiniciar Odoo, actualizar lista de aplicaciones y **Actualizar** el addon. No desinstalarlo ni crear nuevas bases por SQL.
4. Comprobar que los menús visibles sean Solicitudes / Entregas y devoluciones / Activos asignados / Carga inicial. El menú técnico de ubicaciones queda oculto y el gestor no debe pedir configurarlo a RR. HH.
5. Asignar grupo RR. HH. (solicitante) a quienes gestionan nuevos colaboradores y Almacén a los encargados de entrega, con compañías y empleados correctos.
6. Codex puede crear/reutilizar sedes y almacenes reales en la base local y asociar roles autorizados, pero NO editar el addon.
7. Crear solicitud nueva para un empleado distinto del solicitante y producto con existencia. Probar movimiento, actas S3 y devolución. Conservar capturas y errores si aparecen.

## Compatibilidad de datos

Los expedientes de estados antiguos se conservan. Los nuevos formularios no intentan adivinar qué colaborador recibiría una solicitud antigua: el campo de empleado debe estar correcto. Se mantienen los modelos técnicos y las claves S3 de versiones previas, así como la secuencia CUN-ASIG. No hay scripts de eliminación o migración de datos destructivos.

## Límites

Las firmas presenciales requieren que el colaborador efectivamente firme en el dispositivo del responsable de Almacén y que este marque la declaración de presencia; se registra al testigo, no se finge una autenticación del colaborador. El módulo no emite firma electrónica certificada.

La carga inicial no ajusta stock. Para custodias históricas sin movimiento anterior se puede emitir devolución documental, pero no se crea un movimiento retroactivo ni se vuelve a ofrecer stock hasta conciliar existencias mediante Inventario estándar.

No se han ejecutado pruebas Odoo sobre la instancia del usuario en el entorno de compilación. Todos los flujos deben validarse en local antes de producción.

## Prueba del rechazo con motivo
Abrir una solicitud pendiente de entrega y pulsar **Rechazar solicitud**. En la ventana emergente, introducir el motivo y confirmar. Verificar que la solicitud quede rechazada y que el texto aparezca en el historial. Cancelar sin motivo no debe cambiar la solicitud.

## Actualización 19.0.1.3.5 — pasos de despliegue

1. Respaldar `entrepite19_pruebas` y la carpeta del addon.
2. Reemplazar `cun_erp_asset_assignment` en el `addons_path` efectivo (diagnóstico previo: `D:\ODOOENTREPITE19\server\cun_addons-1`).
3. Reiniciar servicio Odoo y actualizar el módulo instalado desde Aplicaciones. No desinstalar.
4. Volver a una solicitud que esté En preparación, validar el picking en Inventario y regresar al expediente.
5. Abrir el PDF del acta preliminar y comprobar que coincide con los bienes y el empleado; completar ambas firmas y confirmar el PDF S3 oficial.
6. Repetir el procedimiento con devolución. No crear ni simular facturas de proveedor para ello.

**Dependencias externas**: debe funcionar el generador de PDFs QWeb (wkhtmltopdf configurado) y Odoo debe permitir abrir `/report/pdf/` bajo autenticación. El enlace de vista previa no requiere un nuevo bucket ni credenciales S3.

## 19.0.1.4.1 — Panel inicial y corrección Owl

1. Sustituir el addon dentro del `addons_path` real de Odoo 19, conservando el módulo instalado y los datos.
2. Reiniciar Odoo y actualizar `cun_erp_asset_assignment` en la base de pruebas. No desinstalar.
3. Recargar la sesión con `Ctrl+Shift+R` (para descartar la versión antigua del bundle JS/XML).
4. Entrar desde el selector de aplicaciones a «Asignación de Activos CUN»; el primer contenido debe ser **Panel de activos**, sin pasar por Solicitudes.
5. Probar filtro Compañía con una empresa y con Todas; no debe aparecer `ctx.String is not a function`.
6. Probar «Crear solicitud de asignación» desde el panel. Los usuarios sin rol CUN no deben tener acceso.
7. Si el servidor responde con error al cargar indicadores, debe aparecer «No fue posible cargar...» y el botón «Reintentar».

Este parche no realiza operaciones de inventario ni migraciones de datos comerciales.


### Actualización 19.0.1.4.2
Reemplazar únicamente el directorio `cun_erp_asset_assignment` por esta distribución; no instalar una segunda copia en otro addons_path. Reiniciar Odoo, actualizar el módulo desde Aplicaciones y recargar assets (`Ctrl+Shift+R`). No desinstalar ni modificar PostgreSQL manualmente. Probar como usuario con rol Solicitante y como Gestor, especialmente la selección contextual de sede, ubicación, producto y serie, y la entrega que reserva la serie exacta. Ante una instalación fallida, usar el traceback completo antes de volver a intentar.

## Portal externo 19.0.1.4.3 — Requisitos de despliegue
- URL pública HTTPS (`web.base.url`) accesible desde el dispositivo del colaborador y `dbfilter`/enrutamiento a la base correcta. Congelar `web.base.url` si la política de Odoo del entorno lo requiere.
- SMTP de salida, remitente corporativo y correo personal/laboral del colaborador. Para empleados archivados utilizar su correo personal o alternativo verificado.
- Servicio `CunS3Service` configurado y probada la descarga del PDF definitivo.
- Instalar/actualizar la base de pruebas Odoo 19 con respaldo; ejecutar manualmente `docs/FIRMA_PORTAL_EXTERNA.md` antes de producción.


### Nota de actualización 19.0.1.4.4 — Recuperación de Odoo

Se retiró el campo personalizado `ir.attachment.cun_asset_mail_copy` que causaba errores HTTP 500 cuando el archivo Python se cargaba antes de actualizar la base de datos. Las copias técnicas para SMTP se distinguen ahora por un marcador en el **campo estándar** `ir.attachment.description`; el PDF oficial permanece en S3. No crear ni alterar columnas por SQL.

Si Odoo no permite entrar a Aplicaciones, detener el servidor y ejecutar una actualización de módulo desde consola con el mismo archivo de configuración de la instancia, la base `entrepite19_pruebas`, `-u cun_erp_asset_assignment` y `--stop-after-init`. Luego iniciar el servidor normalmente. Conservar respaldo de base y filestore.

## Actualización a 19.0.1.4.9

Reemplazar el addon completo, reiniciar Odoo y actualizar `cun_erp_asset_assignment` (sin desinstalar). Recargar el navegador para cargar cambios JavaScript. No requiere SQL ni creación de columnas. Después crear una solicitud para dos variantes con series disponibles y validar que `lot_id` se complete automáticamente; verificar el botón Ver producto y las reservas reales en Inventario. Realizar respaldo antes de cualquier actualización del módulo.

## Actualización 19.0.1.5.1

1. Respaldar base y filestore; reemplazar únicamente `cun_erp_asset_assignment` en el addons_path efectivo y actualizar el módulo instalado (sin desinstalar).
2. Entrar como Administrador CUN a Configuración → Responsables de almacén. Revisar la compañía, sede, usuarios y correos actuales; configurar todas las sedes operativas antes de enviar nuevas solicitudes o devoluciones. Para una sede sin configuración, crear una y seleccionar su almacén; la ubicación origen se propone desde Inventario.
3. Confirmar que gestores y solicitantes no ven configuración ni pueden modificarla mediante RPC. Repetir con sesión nueva.
4. Ejecutar las pruebas de `docs/RESPONSABLES_ALMACEN_151.md` y `docs/PRUEBAS_MANUALES.md`. Revisar cola SMTP y chatter en local. Los expedientes ya enviados no se reinician y no se reenvían correos históricos.
5. No ejecutar SQL de limpieza o migración. Validar en Odoo 19 Enterprise antes de promover el addon.
