## 19.0.1.8.2 — Ubicación de destino en ambos tipos

- Ubicación compartida seleccionable en Individual y Uso compartido. Conserva la custodia del empleado individual, usa destino físico registrado en Inventario y refleja el ambiente en el panel y acta. Ubicación del bien se muestra debajo de Sede de origen. Compatibilidad con históricos y cambios de custodia, carga inicial y validación de recepción. Pruebas ORM pendientes de instancia Enterprise.

## 19.0.1.8.1 — Ubicaciones internas de toda la sede

- Configuración de ubicaciones compartidas: seleccionar descendientes internos de `stock.warehouse.view_location_id`, incluso fuera de `lot_stock_id`. Excluir raíz virtual y ubicaciones de otras sedes/compañías; al cambiar sede limpiar selección incompatible. La validación de servidor utiliza la misma raíz. Origen de bienes disponibles, firmas y devoluciones sin cambios. Pruebas ORM pendientes de ejecución.

## 19.0.1.8.0 — Estado tras devolución parcial

- Una devolución parcial formalizada queda en Actas e historial; la asignación vuelve a Bajo custodia mientras conserve bienes asignados. Ver `docs/FLUJO_FUNCIONAL.md`.

## 19.0.1.7.9 — Cierre de devolución y paz y salvo de Tecnología (07/12/2026)

- Estado visible de devolución y firmas en cabecera de asignación original; se conservan operaciones internas y acciones por fila para devoluciones múltiples.
- Constancia de no devolución, motivo, autor y fecha; actividad al solicitante interno, sin liberar activos ni crear descuentos. Recepción tardía conserva el historial.
- Paz y salvo individual a solicitud de Almacén, previa verificación de custodias y expedientes del empleado en toda la compañía. PDF QWeb archivado en S3 con SHA-256. No aplica como paz y salvo personal del solicitante de uso compartido.
- Pruebas ORM añadidas, no ejecutadas aquí; ver `docs/PAZ_Y_SALVO_DEVOLUCION_178.md`.

## 19.0.1.7.7 — Devolución en sede de recepción (07/12/2026)

- Se eliminan los cuadros azules informativos de las vistas propias y se conservan ayudas mediante símbolos `?` y campos `help`.
- Recibir devolución permite seleccionar la sede real de recepción; se propone el almacén de origen y su ubicación de existencias. Para otra sede se usa su ubicación configurada válida o raíz de existencias. El expediente original no cambia.
- Se localiza cada serie en los quants internos de la compañía antes de preparar la devolución; si ya está en el destino exacto se documenta recepción sin duplicar traslados. En otro caso se prepara y valida el traslado nativo desde la posición real. Una devolución ya preparada conserva su ruta.
- Se bloquea la operación si hay serie ausente, duplicada, reservada por otra operación, de terceros o si el conjunto figura en varias ubicaciones de origen. No se inventa stock ni se liberan reservas ajenas. Los históricos sin traslado conservan su conciliación independiente.
- Se conserva la firma y el acta; la sede/ubicación de recepción se registra en el acta, Chatter, registro patrimonial y origen de la siguiente asignación por cambio de custodia. El firmante CUN en devoluciones compartidas nuevas debe ser responsable configurado de la sede receptora.
- Pruebas ORM añadidas para origen real, retorno ya contabilizado, destino alternativo, ausencia de stock y seguridad; pendientes de ejecución en Odoo Enterprise. Ver `docs/DEVOLUCION_SEDE_RECEPCION_177.md`.

## 19.0.1.7.6 — Recepción de devolución y roles (07/12/2026)

- El asistente de recepción se guarda en servidor con las líneas obligatorias antes de abrir la ventana; se usa `res_id` y `force_save` para las referencias ocultas. No se elimina la obligatoriedad de `assignment_line_id`.
- Solicitante original (RR. HH.): inicia devolución o cambio de custodia de sus solicitudes, aunque el trabajador sea otra persona. Gestor (Almacén) y Administrador CUN: pueden iniciar y confirmar la recepción física en compañías autorizadas. El administrador hereda los permisos del gestor.
- No se amplían ACL ni se cambian firmas: individual requiere firma del colaborador y Almacén; compartido conserva firma del solicitante y Almacén. Se conserva la operación técnica vinculada, movimientos y actas. Ver `docs/DEVOLUCION_ROLES_176.md`.
- Pruebas ORM de apertura real del asistente con líneas persistidas, recepción por gestor/administrador y solicitante distinto del trabajador, pendientes de ejecución en Odoo Enterprise.

## 19.0.1.7.5 — Devolución desde la asignación original (07/12/2026)

- **Recibir devolución** en la cabecera cuando hay una devolución física pendiente, y en la pestaña Devoluciones para cada operación. Desde la misma asignación se consultan actas y se firman devoluciones; se conserva el registro interno vinculado por compatibilidad con devoluciones parciales, firmas, S3 y traslados.
- Asistente de inspección por equipo: Bueno por defecto, Regular o Dañado con novedad obligatoria; confirmación física explícita. Prepara y valida el traslado nativo completo únicamente si coinciden origen, destino, series y cantidades; sin traslado verifica la posición existente; carga histórica conserva su conciliación separada. Si Inventario no puede validar, la operación falla sin cerrar la devolución.
- Acta de devolución con referencia original, estado y novedad por equipo; conserva los PDF definitivos anteriores. Cada bien actualiza su condición patrimonial al completar ambas firmas. Un bien dañado permanece bloqueado; los demás bienes no se afectan. Novedades en Chatter de la asignación original, historial de actas y ficha del colaborador mediante Custodia CUN.
- El panel y las notificaciones nuevas abren la asignación original; los pendientes siguen contando operaciones y se agrupan visualmente por entrega original. No se cambian roles ni se agregan menús. Las devoluciones ya creadas permanecen utilizables; no se reescriben firmas ni responsables históricos.
- Validación estática y pruebas JS superadas. Pruebas ORM añadidas, no ejecutadas sin Odoo 19 Enterprise. Consultar `docs/DEVOLUCION_DIRECTA_175.md`.

## 19.0.1.7.4 — Sede de origen y selección de bienes (07/12/2026)

- Al cambiar la sede de origen en borrador se limpian los bienes anteriores y se actualizan la ubicación y los dominios de productos/series. No se reemplazan series automáticamente. La selección válida recibida desde el Panel se conserva.
- Se valida en servidor la pertenencia de las series al almacén; el solicitante puede retirar líneas únicamente de su borrador, sin permisos adicionales de Inventario. Se mantiene la ubicación compartida de destino independiente del origen.
- Sin cambios en estados, actas, devoluciones, inventario físico ni expedientes históricos. Pruebas ORM añadidas, pendientes de ejecución en Odoo Enterprise. Ver `docs/SEDE_ORIGEN_SOLICITUD_174.md`.

## 19.0.1.7.3 — Ubicaciones por sede y devoluciones vinculadas (07/12/2026)

- Filtra ubicaciones de configuración por raíz de existencias de la sede, limpia incompatibilidades y conserva la asignación entre sedes.
- Desactiva Almacén y Custodia como menús principales, sin borrar acciones; Registro patrimonial y Carga inicial quedan en Solicitudes. Solicitudes pendientes y panel conservan sus dominios.
- La devolución vuelve a la entrega original y aparece en su sección de devoluciones vinculadas, con referencia por línea y navegación bidireccional. El expediente técnico conserva su identificador, movimientos y acta. Se identifican las devoluciones en los listados y se evita confundirlas con nuevas asignaciones.
- Estado físico recibido visible en Datos de devolución, editable por Almacén; Preparar devolución solo aparece al elegir condición. Mensaje de servidor aclarado y barra de estados de devolución. No se alteran custodias existentes, firmas ni actas.
- Pruebas ORM actualizadas/no ejecutadas sin Odoo Enterprise. Consultar `docs/DEVOLUCIONES_VINCULADAS_173.md`.

## 19.0.1.7.2 — Recepción parcial y cancelación por no recepción (07/12/2026)

- Antes de las firmas, confirmar por serie Recibido, No recibido o No recibido por daño; botones de recepción completa y rechazo total. Motivo obligatorio al rechazar. Individual y uso compartido, sesión Odoo y enlace privado individual; registro presencial de Almacén con confirmación explícita.
- Los no recibidos siguen comprometidos hasta confirmar retorno físico. Si hubo traslado validado, Almacén prepara y valida un traslado nativo de las series rechazadas a su origen; si no hubo traslado, verifica físicamente la misma ubicación. No se escriben quants directamente.
- Solo los bienes aceptados entran en custodia, registro patrimonial, equipo y sección de recibido del acta; las líneas rechazadas se conservan en historial con motivo, serie y referencia de retorno. Rechazo total cancela sin acta de entrega firmada. Dañados permanecen no disponibles mediante su estado patrimonial. El panel, las búsquedas de series y las devoluciones excluyen los rechazados ya regularizados.
- Si existe una firma preliminar de Almacén y se rechazan bienes, se conserva esa firma anterior y se exige firmar el acta corregida. Si el receptor ya firmó en una versión anterior, su aceptación completa histórica se conserva; utilizar Solicitud para devolver esos bienes tras cerrar el acta. Las actas definitivas no se reescriben.
- Conserva cambio de custodia por devolución y nueva entrega vinculada, notificaciones institucionales poscommit, permisos y S3. Sin nuevos menús. Nuevos asistentes transitorios con ACL del módulo; sin permisos adicionales de Inventario para solicitantes. La recepción parcial de expedientes antiguos sin una serie única por unidad se bloquea para revisión física.
- Validación estática Python/XML/CSV y pruebas JS del panel correctas. Pruebas ORM nuevas y ajustadas pendientes de ejecución en Odoo Enterprise. Ver `docs/RECEPCION_PARCIAL_172.md`.

## 19.0.1.7.1 — Cambio de custodia con destino explícito (07/12/2026)

- Desde el único botón **Solicitud**, motivo **Cambio de custodia**, seleccionar Individual (colaborador) o Uso compartido (ubicación, y opcionalmente responsable autorizado de Almacén). Para la misma ubicación compartida se exige un responsable distinto.
- Una devolución firmada y archivada prepara automáticamente una nueva asignación vinculada en borrador, con las mismas series, registros patrimoniales y enlaces de equipo/compra/activo contable. El usuario envía este borrador por el flujo habitual; no se crean movimientos ficticios ni nuevas custodias antes de firmar.
- Se conservan los expedientes y actas anteriores. Los bienes no seleccionados permanecen bajo su custodia. El nuevo acta de entrega identifica el cambio y la devolución que lo precedió. Validaciones de compañía, responsable, serie, disponibilidad y permisos en servidor; no hay menús ni ACL nuevos.
- Si no puede prepararse el nuevo borrador, queda trazabilidad en Chatter y Almacén puede reintentar desde la devolución finalizada. No se adivinan destinos de cambios antiguos registrados solo en texto.
- Alcance: ruta de devolución + entrega, no acta única con traspaso directo. La recepción parcial antes de firmar sigue pendiente de una implementación independiente. Ver `docs/CAMBIO_CUSTODIA_171.md`.
- Validación estática y pruebas JS realizadas; pruebas ORM de tres escenarios añadidas/ampliadas, pendientes de ejecución en Odoo 19 Enterprise.

## 19.0.1.7.0 — Solicitud unificada (07/12/2026)

- Botón de cabecera y confirmación «Solicitud»; elimina botones de cambio por fila. Motivo «Cambio de custodia» disponible en ambos tipos, con observaciones obligatorias y selección de uno o varios bienes.
- Ruta provisional explícita: devolución documentada y nueva asignación con acta de entrega. No hay todavía expediente directo con acta única de cambio de custodia. No se modifica automáticamente el custodio ni se simulan movimientos. La nueva asignación debe tramitarse tras cerrar la devolución.
- Se deshabilitan las operaciones antiguas de cambio directo sin acta, incluyendo RPC. Las propuestas anteriores permanecen; Almacén autorizado puede cancelarlas desde la cabecera si existen. Las custodias y actas históricas no se modifican.
- Conserva mejoras 1.6.9 de selectores y carga inicial. La recepción parcial/rechazo antes de firmar continúa pendiente. Sin cambios de ACL ni nuevos menús.
- Prueba local: abrir expediente asignado, comprobar botón único, elegir Cambio de custodia, seleccionar bienes y observaciones; verificar motivo en expediente de devolución y acta, custodia original hasta finalizar y demás líneas intactas. Pruebas ORM añadidas/no ejecutadas fuera de Odoo.

## 19.0.1.6.9 — Avance: selectores con búsqueda y carga histórica (07/12/2026)

- SelectMenu nativo OWL en los nueve desplegables del panel, con búsqueda y dependencias originales; búsqueda libre de custodio conservada.
- Carga inicial de custodia compartida sin empleado: ubicación y responsable de Almacén autorizado, seleccionable explícitamente; expediente histórico y registro patrimonial, sin generar firmas, actas o movimientos ficticios.
- Las cargas confirmadas y asignaciones anteriores no se migran ni se modifican.
- Pendientes del alcance solicitado: solicitud formal de cambio de custodia con nueva acta y recepción parcial/rechazo antes de formalizar. No se alteró el mecanismo anterior de cambio ni el flujo de firma/entrega. Consultar `docs/ALCANCE_CUSTODIA_RECEPCION_169.md`.
- Validación estática y pruebas aisladas JS ejecutadas; prueba ORM añadida, no ejecutada sin Odoo Enterprise.

## 19.0.1.6.8 — Simplificación de bienes solicitados (07/12/2026)

- Oculta permanentemente la columna «Responsable de Almacén» en la lista de bienes solicitados para todos los roles. El campo técnico permanece en la vista para evaluar los botones de cambio de responsable.
- Conserva la custodia por unidad, los botones de cambio de responsable, las vistas patrimoniales, actas, firmas y permisos. Sin cambios en modelos, datos ni menús.
- Prueba local: abrir una solicitud compartida como solicitante y administrador; verificar ausencia de la columna y, bajo custodia, comprobar que los botones de cambio siguen disponibles según rol y estado. Validación funcional pendiente en Odoo.

## 19.0.1.6.7 — Consulta y firma de actas por el solicitante (07/12/2026)

- Corrige el 404 del visor de firma y el AccessError sobre `stock.picking` al abrir actas preliminares. El acceso al expediente se verifica con el usuario autenticado antes de elevar exclusivamente la validación técnica de sus movimientos.
- El asistente de firma conserva las reglas de rol, fase e identidad, verifica evidencia de entrega/devolución y ejecuta la formalización interna con el expediente autorizado. Se mantiene el UID del firmante, incluso si es quien completa la segunda firma.
- Sin cambios en ACL, grupos, menús, transferencias, firmas existentes, configuración de correo, S3 ni esquema. Se conserva el envío inmediato de 1.6.6. Pruebas ORM incorporadas; ejecución real pendiente.
- Ver `docs/ACCESO_ACTAS_SOLICITANTE_167.md`.

## 19.0.1.6.6 — Envío inmediato de correos (07/12/2026)

- Los seis eventos operativos, las invitaciones de firma externa y las copias de actas se generan en `mail.mail`, se vinculan al expediente y se envían mediante `send_after_commit()` nativo de Odoo 19, sin esperar el cron periódico.
- El intento SMTP ocurre después de confirmar la transacción; se conserva el estado real y su auditoría en Chatter. `auto_delete=False` mantiene el correo técnico. Un fallo de correo no revierte una operación ya confirmada.
- No se modifica el SMTP, el cron general, los destinatarios, las plantillas, los permisos, el inventario ni los expedientes previos. No se dispara automáticamente el envío de correos pendientes de versiones anteriores. Los límites nativos de servidores personales pueden aplazar envíos.
- Las pruebas de integración ORM y SMTP requieren Odoo local. Ver `docs/ENVIO_INMEDIATO_166.md`.

## 19.0.1.6.5 — Guardado de borradores por el solicitante (07/12/2026)

- Corregir el rechazo de `state=draft` y campos técnicos vacíos enviados por el formulario. Los estados distintos de borrador y valores técnicos reales siguen prohibidos, también en `default_*` del contexto.
- Statusbar de solo lectura; el onchange de sede no carga configuración técnica ni custodia para el solicitante. La acción de envío establece el destino compartido en servidor; Almacén mantiene la preparación y transferencia.
- Sin cambios de ACL, reglas de acceso, menús, esquema ni registros históricos. Pruebas ORM incorporadas, ejecución pendiente en Odoo local.

# Versión vigente 19.0.1.6.4 — Consulta de solicitudes desde el panel

## 19.0.1.6.4 — Consulta de solicitudes desde la ficha del bien (07/12/2026)

- Mostrar «Ver solicitud» y su consecutivo en la ficha del bien cuando hay un expediente activo vinculado y legible, incluidos los borradores.
- Resolver los expedientes legibles por búsqueda ORM sin sudo, respetando reglas de acceso y compañías. Un tercero no recibe ID, nombre ni enlace de una solicitud ajena.
- Conservar compromiso de la serie, KPI de pendientes (sin borradores), permisos de Ver producto y flujo existente. Sin cambios de esquema ni migración de datos.
- Pruebas de navegación Node superadas; pruebas ORM de regresión incorporadas, pendientes en Odoo local.

# Versión vigente 19.0.1.6.3 — Ubicaciones compartidas entre sedes

- La ubicación compartida de destino puede pertenecer a otra sede de la misma compañía; se conserva la sede de origen de la serie.
- La selección indica la sede y ubicación; no hay menús nuevos. El solicitante firma y el responsable de Almacén de destino custodia cada bien compartido nuevo.
- Se requiere un responsable válido en ambas sedes, con avisos sin duplicados; la devolución retorna al origen original y usa el mismo flujo parcial existente.
- Los expedientes y actas anteriores se conservan. Ver `docs/UBICACIONES_COMPARTIDAS_163.md`. Pruebas integrales Odoo pendientes en local.

## Histórico: 19.0.1.6.2

- Nuevas solicitudes compartidas sin trabajador custodio. Devoluciones parciales y cambios de responsable por línea. Ver `docs/AJUSTES_CUSTODIA_162.md`.

# Versión 19.0.1.6.0 — Uso compartido

- Custodia individual y compartida con trabajador responsable obligatorio, ambiente adicional, autorización vigente y trazabilidad.
- Entrega/devolución con traslado o verificación física cuando no cambia la ubicación. Catálogos y detección revisable.
- Se preserva el flujo anterior. Consultar `docs/USO_COMPARTIDO_160.md` para alcance, datos y validaciones pendientes.

# Actualización 19.0.1.5.2 — Correos institucionales y rendimiento

Versión vigente candidata para Odoo 19 Enterprise. Base: 19.0.1.5.1. Ver [ajustes institucionales y pruebas](docs/AJUSTES_INSTITUCIONALES_152.md).

- Correos con layout, logo, colores y remitente de la compañía nativa; no se agregan configuraciones de correo.
- Modales PDF de carga independiente, dentro de Odoo; se conserva S3 y la revisión previa.
- Acceso nativo a ficha del colaborador, sin permisos adicionales de Recursos Humanos.
- KPI y menú **Solicitudes pendientes**, filtros por sede/compañía y optimización OWL. Daño/reparación permanece como condición física.
- La migración actualiza las siete plantillas propias. Validar en local antes de QA/producción.

El contenido posterior conserva el historial de versiones anteriores; si hay diferencias, aplica la versión 19.0.1.5.2.

---

### Convención de idioma — versión 19.0.1.4.7

Los nombres, botones, encabezados, estados, ayudas y comunicaciones del usuario final se presentan en **español**. Usamos el término **colaborador** en lugar de «trabajador». En la lista de solicitudes se utiliza **Colaborador que recibirá el activo** y en las listas de equipos ya entregados **Colaborador que recibió**.

Los identificadores técnicos (por ejemplo, `employee_id`, `requester_id`, `account_asset_id`), APIs, campos de base de datos y XML IDs **no se renombran**, de modo que no se pierdan registros ni integraciones al actualizar.

# CUN — Asignación de Activos | Odoo 19 Enterprise

**Versión 19.0.1.4.9.** Aplicación CUN para solicitar bienes a colaboradores, controlar su entrega y devolución mediante Inventario nativo, firmar actas dentro de Odoo y almacenarlas en S3, con soporte de carga inicial y vínculos a Mantenimiento/Contabilidad.

**Pantalla inicial — Panel de activos**: al abrir la aplicación, se muestra el panel automáticamente para buscar por producto, referencia, placa, serie o custodio, filtrar por sede y estado, consultar indicadores de existencias reales y crear una solicitud de asignación. La vista **Bienes individuales** identifica unidades por serie/placa; **Resumen por producto y sede** agrega cantidades.

**Nueva regla:** los bienes solicitados en expedientes nuevos deben estar configurados con seguimiento **Por número de serie único** en Inventario. Almacén utiliza la serie real que Odoo reserve; no se generan series automáticamente ni se modifica la cantidad disponible. Una línea representa una unidad. Los registros históricos conservan sus transacciones anteriores.

**Alcance del panel:** las cifras provienen de existencias serializadas en `stock.quant`/`stock.lot` y del registro patrimonial `cun.asset.registry`; los registros históricos sin conciliación se indican como tales y no incrementan las existencias físicas. Las sedes proceden de `stock.warehouse`, no de nombres grabados en el código.

# CUN — Asignación de Activos a Colaboradores

**Odoo 19 Enterprise · versión 19.0.1.3.14** · addon `cun_erp_asset_assignment`

## Para qué sirve

RR. HH. solicita un producto del inventario para un colaborador nuevo o existente. Almacén prepara y valida la entrega. El colaborador firma personalmente el acta en pantalla; el responsable CUN también firma. El PDF se guarda en S3 y el equipo aparece en la ficha de Empleados (botón nativo **Equipo**). Si se cambia de equipo o el colaborador se retira, se registra una devolución con motivo, estado y acta firmada.

## Pasos para usuarios finales

1. **Solicitudes → Crear solicitud.** Seleccione al colaborador, la sede y el producto. Ingrese la cantidad y el motivo.
2. Pulse **Enviar a almacén**. No hay una aprobación adicional.
3. **Entregas y devoluciones → Entregas pendientes.** Un responsable pulsa **Preparar entrega**. Odoo genera un traslado interno y reserva existencia real.
4. Almacén abre el traslado, valida la transferencia en Inventario y vuelve a pulsar **Confirmar entrega física**.
5. Almacén y colaborador firman en **Entrega y acta**. Si el colaborador no tiene usuario de Odoo, firma en persona en el equipo de Almacén; el operador confirma su presencia y queda identificado como testigo.
6. Una vez firmada por las dos partes, el PDF se envía a S3 y el bien pasa a **Bajo custodia**; se vincula al botón Equipo del empleado.
7. Para devolver: abra la solicitud → **Devolución y acta**, elija motivo y detalle → **Solicitar devolución**. Almacén registra el estado físico, tramita retorno, recoge firmas y cierra el acta.

## Reglas

- **Compras/facturas opcionales:** productos con inventario o compras estándar/CUN. No se inventan recepciones, compras ni facturas.
- **Cantidad y series:** cantidad positiva; si el producto usa serie/lote, se respetan los requisitos nativos de Inventario. Para productos sin seguimiento no se exige serie.
- **Sedes:** RR. HH. selecciona únicamente el almacén. El addon resuelve de forma interna el movimiento físico y evita que el stock entregado siga disponible.
- **Históricos:** Carga inicial permite importar registros desde Excel/CSV. No modifica `stock.quant`, ni crea actas retrospectivas o traslados inexistentes. Bienes ya asignados quedan como custodia histórica documentada.
- **Depreciación:** únicamente `account.asset` nativo, vinculable desde el registro patrimonial por Contabilidad.
- **Documentos:** actas PDF en AWS S3 mediante `CunS3Service` del addon de Compras CUN.
- **Borrado:** solamente borradores propios o descartes autorizados sin firmas ni movimientos.

## Instalación y actualización

1. Respaldar base `entrepite19_pruebas` antes de actualizar (solo pruebas; nunca reutilizar en producción sin validar).
2. Reemplazar únicamente la carpeta `cun_erp_asset_assignment` dentro de `addons_path` efectivo de Odoo (en el entorno actual observado, `D:\ODOOENTREPITE19\server\cun_addons-1`).
3. Reiniciar servidor, actualizar la lista de Aplicaciones y hacer **Actualizar** (nunca desinstalar para pasar de la versión anterior).
4. En Usuarios, asignar **Solicitante**, **Gestor** o **Administrador de activos CUN**. Los usuarios que crean o vinculan activos contables solo necesitan los permisos ya existentes de Contabilidad Odoo.
5. Probar en copia o base de pruebas con productos realmente disponibles. Los productos no necesitan `cun_custody_eligible=True`.

## Documentación

`docs/FLUJO_FUNCIONAL.md`, `docs/ARQUITECTURA.md`, `docs/PRUEBAS_MANUALES.md`, `docs/CARGA_INICIAL.md`, `docs/INTEGRACION_S3.md`, `docs/DEPRECIACION.md`, `docs/CODEX_PREPARACION_BD.md`, `docs/CONTINUIDAD_PROYECTO.md`.

**Validación:** sintaxis Python/XML y coherencia estática verificables fuera de Odoo; se requiere instalación y pruebas reales en la instancia local.

### Identificación automática (v19.0.1.3.1)
El usuario de RR. HH. no registra identificadores de inventario. Cuando almacén prepara la entrega, Odoo reserva las unidades físicas y se registran los lotes/series existentes automáticamente. El módulo **no crea series inventadas** ni altera existencias históricas; si el producto tiene seguimiento por serie pero su stock fue cargado sin serial, Inventario debe regularizar esa trazabilidad.


### Rechazo profesional (v19.0.1.3.2)
El Gestor abre **Rechazar solicitud** en una solicitud pendiente de entrega. Un asistente solicita el motivo obligatorio, permite cancelar sin cambios y registra el motivo en el expediente y el historial. No altera inventario.

### Interfaz simplificada (19.0.1.3.3)
Las ventanas de rechazo y firma muestran únicamente información necesaria, campos amplios y acciones claras. Se retiraron los recuadros de instrucciones en formularios de solicitudes, devolución, configuración y carga inicial; las ayudas breves se consultan mediante el signo `?` de Odoo. El motivo de rechazo continúa siendo obligatorio y queda trazado en chatter.

### Corrección 19.0.1.3.4
La acción **Preparar entrega** crea movimientos `stock.move` compatibles con Odoo 19 sin el campo obsoleto `name`. Odoo calcula la descripción desde `product_id`; el expediente se enlaza mediante `stock.picking.origin`. Esta versión debe actualizarse sobre la anterior (no desinstalar).

## Antes de firmar: vista previa de acta (19.0.1.3.5)

En **En preparación**, el botón principal es **1. Validar traslado en Inventario**. Almacén debe entrar, validar el picking nativo y volver a la solicitud. Una vez Odoo detecte el traslado realizado (`stock.picking.state = done`), aparece **2. Continuar al acta**. La firma no puede iniciarse antes.

En **Pendiente de acta**, **3. Ver acta PDF** abre en una pestaña el documento QWeb real con los bienes, colaborador y responsable. Además, cada asistente de firma muestra **Abrir acta en PDF** antes del área manuscrita y antes de marcar la aceptación. Si todavía faltan firmas, el PDF dice **DOCUMENTO PARA REVISIÓN**. El documento definitivo solo se guarda en S3 tras ambas firmas. La vista previa no se guarda como versión oficial.

El mismo criterio rige la devolución. Las acciones siguen siendo manuales y autorizadas: la vista previa no valida movimientos ni firma por nadie.


### Lectura de documentos en la misma pantalla (19.0.1.3.6)

Antes de firmar, el PDF preliminar se muestra **dentro de la ventana de firma**, sobre el área de firma. No se solicita abrir enlaces o pestañas externas. Las actas finales siguen en el AWS S3 de Compras CUN, pero se leen desde un visor integrado en Odoo: solo se descargan los bytes temporalmente para la vista, sin adjuntos permanentes ni credenciales nuevas. Se verifica la huella SHA-256 de los PDF definitivos.

### Firma guiada (19.0.1.3.7)

El asistente presenta el acta en la misma ventana con tres pasos: **Lea el acta**, **Firme aquí** y **Confirme la revisión**. La casilla de conformidad aparece con un texto explícito, legible y asociado al control. La casilla adicional de testigo solo se presenta cuando un usuario de Almacén registra presencialmente la firma de otro colaborador. El sistema continúa comprobando la firma y la aceptación en el servidor antes de guardar, sin alterar S3 ni Inventario.


## Versión 19.0.1.3.8 — solicitudes y vínculo contable

- Nuevo acceso **Solicitudes → Crear solicitud** sin etiqueta exclusiva de RR. HH.
- Roles operativos simplificados en 19.0.1.3.9 y Administrador restaurado como tercer perfil visible en 19.0.1.3.10. Sin rol contable adicional.
- Opción **Contabilidad → Activos y depreciación** para vincular o crear el activo en la aplicación nativa y consultar su calendario.
- La contabilidad sigue a cargo de Odoo; no se alteran asientos ni se crean datos financieros automáticamente.


## Permisos simplificados — 19.0.1.3.10

Los tres perfiles que se asignan desde el selector **Asignación de Activos CUN** son:

- **Solicitante de activos CUN**: crea y consulta sus solicitudes para colaboradores.
- **Gestor de activos CUN**: preparación, entregas, devoluciones, firmas, inventario patrimonial y carga inicial.
- **Administrador de activos CUN**: hereda la operación del Gestor y administra la configuración técnica y funcional del addon. La gestión de usuarios de Odoo requiere permisos nativos de Ajustes.

No existe un rol contable específico de CUN. La vinculación con `account.asset`,
la creación del activo y sus depreciaciones exigen `account.group_account_user` de
Odoo, así como los permisos nativos aplicables. Estos permisos pueden coexistir
con cualquiera de los tres perfiles CUN.

Los grupos de aprobación, almacén y consulta contable históricos se conservan internamente (sin privilegio visible) para no perder las asignaciones existentes. El grupo Administrador CUN sí es visible y mantiene el mismo XML ID.


## Acceso y roles (19.0.1.3.11)

En **Ajustes → Usuarios → Asignación de activos CUN**, seleccionar:

- **Sin acceso**: el usuario no ve la aplicación y no puede acceder a modelos de custodia mediante ORM. En Odoo 19 este valor reemplaza visualmente a `No`, sin crear un cuarto rol.
- **Solicitante**: presenta y consulta únicamente sus solicitudes.
- **Gestor**: coordina entregas, devoluciones y seguimiento.
- **Administrador**: hereda las funciones de gestor y accede a la administración del módulo según menús autorizados.

**Contabilidad** continúa usando sus roles nativos en la aplicación Contabilidad. Ser contador NO permite abrir automáticamente Asignación de Activos CUN. Para vincular desde el registro patrimonial, el usuario debe ser Gestor/Administrador CUN **y** tener acceso contable nativo.

Los grupos históricos (Aprobador, Almacén y Consulta contable CUN) se mantienen como referencias técnicas, pero no conceden acceso al módulo ni aparecen en la selección de roles. Sus ACL obsoletas quedan inactivas. No se alteran solicitudes, inventarios, firmas ni facturas.

**Comprobación importante:** al cambiar el rol de un usuario, guardar la ficha e iniciar una sesión nueva. Si un usuario aún conserva permisos antiguos de manera explícita, revisar los grupos asignados en modo desarrollador; no se eliminan datos de membresía de usuarios automáticamente durante esta actualización.


## Corrección de seguridad de menús en Odoo 19 — v19.0.1.3.12

En la actualización de Odoo 19 el campo del modelo `ir.ui.menu` es `group_ids`, no `groups_id`. La regla de menú raíz se configura mediante el grupo Solicitante, heredado por Gestor y Administrador. La opción «Sin acceso» del selector Odoo no asigna ningún grupo de esta aplicación y no debe mostrar el menú.

Si la instalación anterior falló con `Invalid field 'groups_id' in 'ir.ui.menu'`, reemplazar el addon por esta versión y actualizar (sin desinstalar ni modificar PostgreSQL). Prueba de acceso: sesión nueva con usuario interno sin rol CUN, después Solicitante y Gestor/Administrador.

## Notificaciones de correo (regla actual 19.0.1.5.1)

- Al **Enviar a almacén**, se encola un correo únicamente a responsables válidos seleccionados para esa sede y compañía, con rol **Gestor** o **Administrador**. No se crea un rol adicional.
- Al **Rechazar solicitud**, el solicitante recibe el motivo indicado por Almacén.
- Tras validar la entrega se comunica al solicitante que el acta está pendiente de firmas. Al finalizar ambas firmas, se le comunica la entrega completada.
- Al solicitar devolución, se avisa a los responsables válidos seleccionados. Al cerrar el acta firmada, el solicitante recibe el resultado.
- Las seis plantillas son editables desde la configuración técnica de Odoo. No tienen correos de destinatario fijos.
- **Requisitos operativos:** usuarios con correo válido, permisos CUN y compañía correspondiente; correo saliente SMTP y servicio de cola de Odoo funcionando. Si no hay responsables elegibles de Almacén, se bloquea el envío de la solicitud o devolución antes de cambiar de estado. Otros eventos mantienen la trazabilidad habitual.
- Los correos NO incluyen datos de S3 ni actas como adjuntos: el enlace exige iniciar sesión en Odoo y la revisión documental permanece dentro de la aplicación.

Los botones de los formularios ya no tienen numeración; se diferencian por su acción y estado visible.


## Trazabilidad en el chatter (19.0.1.3.14)

Cada solicitud mantiene su historial **en el chatter estándar de Odoo**, sin registros paralelos. Incluye usuario y hora de creación, envío, rechazo con motivo, traslados y referencias de Inventario, firmas y testigos, colaborador custodio, actas S3 (identificadas con huella SHA-256) y devolución.

Los correos generados usan `mail.template` y la cola `mail.mail`. Al generarse quedan anotados como **en cola** con destinatarios y referencia técnica. Solo cuando Odoo modifica el estado a `sent` se registra **enviado al servidor de correo** (no equivale a leído); con `exception` se indica **error de envío**. No se deben interpretar mensajes antiguos ni estados `outgoing` como entregas confirmadas.

La trazabilidad opera a partir de esta versión: no reescribe retrospectivamente el historial de expedientes ya cerrados. Compruebe que la cola SMTP y cron estén habilitados para verificar cambios de estado.


### Solicitud de asignación desde el Panel de activos (19.0.1.4.2)
La ficha **Consultar → Crear solicitud** completa automáticamente producto, número de serie único, sede y ubicación física, más el solicitante actual y un motivo editable. El usuario elige al colaborador que recibirá el bien. Desde **Solicitudes → Crear solicitud** también se puede buscar por sede, ubicación, variante y número de serie, con catálogos filtrados a existencias serializadas libres. La selección del inventario y la identidad de serie se revalidan antes del envío y al preparar el traslado. No se crean seriales ni movimientos artificiales. La asignación, firmas, actas S3 y depreciación continúan con sus flujos anteriores.

## Firma externa y entrega de actas (19.0.1.4.3)
La firma del colaborador también puede efectuarse sin usuario de Odoo, incluso con la ficha de empleado archivada. La invitación por correo ofrece un PDF integrado y un lienzo de firma, con enlace único de siete días. La copia oficial se almacena en S3 y las copias se envían por correo laboral/personal al completar las firmas de CUN y colaborador. Ver `docs/FIRMA_PORTAL_EXTERNA.md` para seguridad, condiciones HTTPS, configuración y pruebas.


### Nota de actualización 19.0.1.4.4 — Recuperación de Odoo

Se retiró el campo personalizado `ir.attachment.cun_asset_mail_copy` que causaba errores HTTP 500 cuando el archivo Python se cargaba antes de actualizar la base de datos. Las copias técnicas para SMTP se distinguen ahora por un marcador en el **campo estándar** `ir.attachment.description`; el PDF oficial permanece en S3. No crear ni alterar columnas por SQL.

Si Odoo no permite entrar a Aplicaciones, detener el servidor y ejecutar una actualización de módulo desde consola con el mismo archivo de configuración de la instancia, la base `entrepite19_pruebas`, `-u cun_erp_asset_assignment` y `--stop-after-init`. Luego iniciar el servidor normalmente. Conservar respaldo de base y filestore.

### Destinatarios automáticos de firma (19.0.1.4.5)

La invitación va **al colaborador**, no al solicitante. Para empleados activos se consultan los correos de su ficha y también de su usuario vinculado (`res.users.email` / contacto / login con formato válido). Para empleados archivados se utilizan personal y alternativo; no se reutiliza la cuenta laboral. La cola nativa de Odoo controla el envío; requiere SMTP y tareas programadas activas. Más detalles en `docs/FIRMA_PORTAL_EXTERNA.md`.


### Panel operativo 19.0.1.4.6

El primer acceso abre **Panel de activos** con tres indicadores semánticos. La compañía activa se selecciona automáticamente. Desde **Consultar** un bien, `Crear solicitud` sigue disponible cuando está libre; cuando está asignado y existe un expediente accesible se ofrece `Ver asignación`.

Dentro de cada solicitud, **Actas e historial** reúne entrega, devolución y todas las actas firmadas vinculadas al mismo número de serie, con visualización dentro de Odoo. El botón superior **Traslados de Inventario** abre el movimiento nativo de Odoo.

## Panel de activos — versión 19.0.1.4.8

La gráfica presenta **Bienes asignados frente al total por sede**: barra naranja para asignados y fondo gris para el total registrado. El título, texto explicativo, sedes y cifras se presentan en negro. Las etiquetas de firma y devolución del formulario están en español. La gráfica respeta los filtros activos y considera las custodias históricas en el denominador para evitar porcentajes superiores al 100 %.


## Selección de series y navegación (19.0.1.4.9)

- En nuevas solicitudes se muestran únicamente productos almacenables con seguimiento **Por número de serie único** y existencias disponibles en la sede/ubicación elegida.
- Al agregar o cambiar la variante, se selecciona automáticamente una serie libre del producto, sin repetir una ya elegida en otra línea de la solicitud.
- La serie preseleccionada desde el panel se conserva. Al enviar a Almacén se valida nuevamente contra Inventario; no se crean series ficticias.
- El campo de producto permite la apertura nativa y el botón **Ver producto** abre la ficha de `product.product` (sujeto a los permisos de Odoo). El panel también ofrece **Ver producto** en la ficha del bien.
- Los expedientes históricos no se alteran.

## Cambios de la versión 19.0.1.5.0
- Búsqueda de custodios por nombre, bloqueo de solicitudes duplicadas por serie desde borrador y explicación del estado «En revisión».
- Reintento de traslados de Inventario cancelados, sin afectar el movimiento nativo anterior ni actas S3.
- Ubicación de origen exacta e inmutable en traslados CUN.
- Destinatarios configurables por sede para gestores y administrador; correos y trazabilidad en chatter.
- Más detalles: `docs/AJUSTES_GESTION_150.md`.

## Actualización 19.0.1.5.1 — Responsables de almacén por sede (03/12/2026)

- **Ruta:** Asignación de Activos CUN → Configuración → Responsables de almacén. Exclusiva del Administrador de activos CUN; no se requiere un nuevo rol.
- Seleccionar o crear la configuración de la compañía y sede/almacén, elegir uno o varios gestores o administradores CUN activos, internos y autorizados para esa compañía. Guardar. El campo **Correos de destino** muestra el nombre y el correo actual de cada responsable; se obtiene de `res.users` / `res.partner`, no se copia ni se escribe una dirección manual.
- Solo se notifica a responsables explícitos, sin copia automática al administrador y sin búsqueda de gestores de respaldo. Se elimina la duplicación por correo (sin distinguir mayúsculas). Las plantillas de Almacén no pueden añadir CC ni contactos de destino adicionales mediante sus campos de destinatarios.
- Sin un responsable válido (configuración ausente, archivada, vacía, o todos los responsables pierden elegibilidad), **Enviar a almacén** se bloquea y la solicitud permanece en Borrador; **Solicitar devolución** también se bloquea y el expediente permanece Bajo custodia. Con al menos uno válido se notifica a los elegibles. No se cambia el tratamiento de fallos SMTP: se usa cola y chatter, no confirmación de entrega.
- Se conservan los parámetros técnicos en una segunda pestaña; Solicitante y Gestor retienen lectura técnica interna, sin lectura de los campos de destinatarios ni permisos de modificación. La configuración automática de ubicaciones sigue funcionando, pero no reactiva una configuración archivada.
- Se conserva la relación Many2many existente `cun_asset_config_mail_user_rel`; no se cargan destinatarios por defecto. Revisar todas las sedes antes de habilitar el flujo tras actualizar. No se alteran actas, firmas, S3, inventario, compras ni depreciación.

Detalle técnico y validación: `docs/RESPONSABLES_ALMACEN_151.md`.

En 19.0.1.7.6 las ayudas de Solicitud y Recibir devolución utilizan símbolos de interrogación y tooltips de campos al estilo CUN.
