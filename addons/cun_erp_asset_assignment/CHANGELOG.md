## 19.0.1.8.2 — Ubicación de destino en ambos tipos

- Ubicación compartida seleccionable en Individual y Uso compartido. Conserva la custodia del empleado individual, usa destino físico registrado en Inventario y refleja el ambiente en el panel y acta. Ubicación del bien se muestra debajo de Sede de origen. Compatibilidad con históricos y cambios de custodia, carga inicial y validación de recepción. Pruebas ORM pendientes de instancia Enterprise.

## 19.0.1.8.1 — Ubicaciones internas de toda la sede

- Configuración de ubicaciones compartidas: seleccionar descendientes internos de `stock.warehouse.view_location_id`, incluso fuera de `lot_stock_id`. Excluir raíz virtual y ubicaciones de otras sedes/compañías; al cambiar sede limpiar selección incompatible. La validación de servidor utiliza la misma raíz. Origen de bienes disponibles, firmas y devoluciones sin cambios. Pruebas ORM pendientes de ejecución.

# 19.0.1.8.0

- Al cerrar una devolución parcial, la cabecera vuelve a Bajo custodia si permanecen bienes asignados. Las operaciones abiertas y el cierre total mantienen sus estados; el historial y las actas no cambian. Aplica a individual y compartido.

# 19.0.1.7.9

- Interfaz consolidada: devoluciones en Actas e historial, sin pestaña duplicada; se conservan acciones y datos técnicos.
- Paz y salvo usa el visor PDF modal existente, sin pestaña externa.
- Documentación vigente actualizada sin anexos por versión.

## 19.0.1.7.8 — Cierre de devolución y paz y salvo de Tecnología (07/12/2026)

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

- Ayudas de los asistentes mediante `help` nativo y símbolos de interrogación con tooltip. Visibilidad del botón Solicitud alineada con el solicitante original y roles operativos.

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

## 19.0.1.6.4 — Consulta de solicitudes desde la ficha del bien (07/12/2026)

- Mostrar «Ver solicitud» y su consecutivo en la ficha del bien cuando hay un expediente activo vinculado y legible, incluidos los borradores.
- Resolver los expedientes legibles por búsqueda ORM sin sudo, respetando reglas de acceso y compañías. Un tercero no recibe ID, nombre ni enlace de una solicitud ajena.
- Conservar compromiso de la serie, KPI de pendientes (sin borradores), permisos de Ver producto y flujo existente. Sin cambios de esquema ni migración de datos.
- Pruebas de navegación Node superadas; pruebas ORM de regresión incorporadas, pendientes en Odoo local.

## 19.0.1.6.3 — Destino compartido entre sedes (07/12/2026)

- Separar sede de origen y sede de destino en la solicitud compartida; selector de ubicaciones activas de la misma compañía, con sede visible.
- Conservar serie y ubicación de origen; registrar sede y ubicación de custodia al enviar.
- Usar transferencia interna nativa entre ubicaciones; avisar a responsables de ambas sedes y limitar firma/cambio de custodio a destino. Devolución al origen registrado.
- Mostrar origen/destino en actas nuevas y correo de solicitud. Sin cambios de menús, responsables existentes ni configuración de correo.
- Pruebas añadidas de traslado y devolución entre sedes; ejecución integral pendiente en Odoo.

## 19.0.1.6.2 — Custodia por Almacén y devoluciones por bien (04/12/2026)

- Navegación compacta; carga inicial dentro de Custodia. Visibilidad por roles.
- Ver producto restringido al administrador de Activos en el panel y líneas.
- Nuevas solicitudes compartidas sin empleado custodio; responsable por línea obtenido del firmante de Almacén; firma autenticada del solicitante.
- Solicitud, aprobación y rechazo de cambio por línea con trazabilidad y actividades.
- Devoluciones parciales o totales en expedientes vinculados, sin alterar la entrega original. Condición física del bien actualizada.
- Migración conserva las asignaciones compartidas anteriores ya enviadas.

## [19.0.1.6.1] — 2026-12-03

- Una sola opción adicional: Configuración → Ubicaciones compartidas.
- Responsable único autoseleccionado; misma solicitud y custodia por colaborador para ambos tipos.
- Sin eliminación de datos ni cambios de lógica de inventario, firmas, S3 o correo.
- Ver `docs/USO_COMPARTIDO_161.md` (la documentación anterior conserva el historial).

## [19.0.1.6.0] — 2026-12-03
- Custodia individual y compartida con trabajador responsable obligatorio, ambiente adicional, autorización vigente y trazabilidad.
- Entrega/devolución con traslado o verificación física cuando no cambia la ubicación. Catálogos y detección revisable.
- Se preserva el flujo anterior. Consultar `docs/USO_COMPARTIDO_160.md` para alcance, datos y validaciones pendientes.

## [19.0.1.5.2] — 2026-12-03
- Plantillas de correo institucionales con layout nativo, remitente de compañía, logo y colores dinámicos; migración de siete XML IDs históricos.
- Visor PDF diferido con ruta autenticada y verificación de expediente, estado e integridad; se mantiene revisión y firma en modal.
- Menor cálculo de opciones fuera de borrador; prefetch de series y caché local de resultados derivados del panel.
- Ficha de colaborador navegable según permisos nativos; nuevo KPI y menú Solicitudes pendientes con filtros coherentes.
- Se mantienen configuración de responsables por almacén, flujos de inventario, S3 y depreciación. Ver `docs/AJUSTES_INSTITUCIONALES_152.md`.

## [19.0.1.5.1] — 2026-12-03
- Configuración exclusiva del Administrador de activos CUN, con pestañas de correos y parámetros técnicos.
- Múltiples responsables por almacén, correo dinámico visible; sin envío global ni copia automática a administradores.
- Validación de rol, compañía, cuenta activa e interna y dirección de correo. Bloqueo de nueva solicitud o devolución si no hay responsable válido.
- Gestores conservan lectura técnica sin acceso a destinatarios; ACL y acciones de configuración restringidas.
- Conservación de destinatarios existentes, configuraciones archivadas no reactivadas automáticamente y pruebas de regresión actualizadas.
- Sin modificaciones a compras, S3, actas, depreciación ni traslados nativos.

## [19.0.1.5.0] — 2026-12-03
- Búsqueda de custodios por nombre, bloqueo de solicitudes duplicadas por serie desde borrador y explicación del estado «En revisión».
- Reintento de traslados de Inventario cancelados, sin afectar el movimiento nativo anterior ni actas S3.
- Ubicación de origen exacta e inmutable en traslados CUN.
- Destinatarios configurables por sede para gestores y administrador; correos y trazabilidad en chatter.
- Más detalles: `docs/AJUSTES_GESTION_150.md`.

# Historial de cambios

## 19.0.1.4.8 — Visualización asignados/total y etiquetas de actas (24/11/2026)

- Recuperación del paquete de descarga generado a partir de la versión 19.0.1.4.7.
- La gráfica del panel representa **bienes asignados frente al total por sede** (naranja/gris), con título, subtítulo, sedes y cantidades de color negro.
- La proporción considera las custodias históricas no conciliadas dentro del total y limita el porcentaje al intervalo 0–100 %, sin duplicar existencias ni generar movimientos.
- Las etiquetas de firmas y devoluciones se fijan explícitamente en español en la vista de la solicitud. Los nombres técnicos ORM no cambian.
- Pendiente: validación funcional dentro de Odoo 19 Enterprise local; se verificaron sintaxis y empaquetado únicamente.

## 19.0.1.4.6 — Panel más simple, actas históricas y traslados nativos (20/11/2026)

- Panel inicial: se retiró **Crear solicitud de asignación** de la cabecera, manteniendo **Crear solicitud** en la ficha de una unidad disponible y **Solicitudes** en el menú.
- El filtro de compañía comienza en la **compañía activa** del usuario, sin fijar IDs; «Limpiar filtros» devuelve a la misma.
- Solo tres indicadores: **Disponibles** (verde), **Asignados** (naranja) y **En revisión** (azul), con tipografía de contraste. Se retiraron Existencias físicas y Con novedades como tarjetas.
- Se retiró el filtro Condición física, las columnas Estado/condición y Motivos y la condición física de la ficha del panel. El modal solo tiene un botón **Cerrar**.
- Para una unidad **bajo custodia**, **Ver asignación** abre su expediente actual, respetando reglas de acceso.
- Las dos pestañas de actas se unificaron en **Actas e historial**: incluye entrega/devolución y una tabla de actas definitivas por fecha, empleado y tipo, con **Ver acta** en cada fila.
- El historial incluye ciclos anteriores del **mismo número de serie** (no mezcla productos solo por nombre) y lee las referencias S3 existentes sin duplicar documentos ni modificar la contabilidad.
- El botón superior de acta PDF se sustituyó por **Traslados de Inventario**, que abre `stock.picking` nativo (entrega y/o devolución). Solo es visible a gestores con derechos de Inventario.
- Las actas definitivas siguen disponibles en visor interno al pulsar **Ver acta** en la línea correspondiente; no se crean adjuntos permanentes ni copias de S3.
- Se agregó una vista SQL **de solo lectura** `cun.asset.acta.history` para mostrar los documentos ya firmados, incluidos históricos anteriores; no incorpora columnas en `ir.attachment` ni nuevas tablas de negocio.
- No se cambian roles, correo del colaborador, portal de firma, flujos S3 o cálculo contable de depreciación.
- Pendiente: pruebas reales en la base local `entrepite19_pruebas`; los chequeos realizados sin Odoo son estáticos.

## 19.0.1.4.5 — Contactos del colaborador y entrega de invitaciones (2026-11-20)

- La invitación a firmar busca ahora correo del usuario vinculado (`hr.employee.user_id.email`), su contacto de Odoo y, si es una dirección de correo válida, el login; además de correo laboral, personal y alternativo.
- Las copias definitivas se preparan para cada dirección válida y no duplicada del colaborador una vez completadas ambas firmas y conservado el PDF oficial en S3.
- Para empleados archivados se omiten los correos institucionales/usuarios potencialmente deshabilitados o reasignados; se utilizan el personal, contacto personal y el alternativo autorizado.
- El botón **Enviar enlace de firma al colaborador** ya no falla en silencio: avisa si no existe un correo válido, la URL pública no está configurada o no se pudo encolar la invitación.
- Se solicita a la cola nativa de Odoo procesar próximamente los mensajes (`ir.cron._trigger`), sin afirmar que fueron recibidos ni enviar antes de confirmar la transacción.
- Pruebas de regresión para correo del usuario, correo personal, colaborador archivado, deduplicación y falta de destinatario.
- No se crearon campos persistentes en `ir.attachment` ni se alteraron S3, inventario, firmas o depreciación.

## 19.0.1.4.4 — Corrección de arranque por columna de adjuntos ausente (2026-11-20)

- Se elimina la extensión persistente `ir.attachment.cun_asset_mail_copy` para que Odoo no intente leer una columna inexistente en **todas** las consultas de adjuntos antes de la actualización del módulo.
- La marca de las copias temporales de actas firmadas utiliza ahora el campo nativo `ir.attachment.description`, con identificador técnico específico y comprobaciones adicionales de modelo y registro.
- El envío al empleado y la limpieza de copias de correo se mantienen; el PDF oficial continúa en S3.
- Prueba de regresión para evitar nuevas columnas globales de adjuntos.
- **Despliegue:** detener Odoo, instalar el ZIP, actualizar el módulo con `-u cun_erp_asset_assignment --stop-after-init` usando la misma configuración, y reiniciar normalmente. Hacer respaldo antes. No crear la columna manualmente por SQL.
- **Verificación pendiente:** actualización y pruebas funcionales en Odoo 19 local. Esta entrega solo fue validada estáticamente.

## 19.0.1.4.3 — Firma externa con portal y copias definitivas
- Portal público de firma de entrega/devolución mediante token seguro, sin cuenta Odoo y con PDF integrado.
- Enlace de un solo uso, caducidad de 7 días, reenvío revocando el anterior y formulario CSRF.
- Copia del PDF definitivo almacenado en S3, adjunta a los correos laboral y personal después de ambas firmas.
- Soporte para colaborador dado de baja y correo alternativo gestionado por el responsable.
- Auditoría de invitaciones, firmas y correos en chatter; limpieza técnica de adjuntos al finalizar envíos.
- Documentación: `docs/FIRMA_PORTAL_EXTERNA.md`.

## 19.0.1.4.2 — Solicitud precargada desde inventario por sede y serie (2026-11-20)

- El botón **Crear solicitud** de una ficha individual conserva el producto, la serie única, la sede y la ubicación exacta del bien, sin grabar datos de inventario ficticios.
- Al iniciar una solicitud desde el menú, los combos de ubicación, producto y serie muestran las opciones que tengan existencias serializadas disponibles en la sede elegida.
- El solicitante y la compañía se completan con el usuario activo y el contexto de Odoo; la solicitud desde la ficha trae un motivo genérico editable. Solo debe escogerse el colaborador destinatario.
- Validación en servidor de ubicación de origen, compañía, serial físico y disponibilidad antes de enviar. Evita asignar una serie comprometida en otra solicitud.
- La preparación de entrega conserva la ubicación física elegida y utiliza `stock.move.lot_ids` nativo de Odoo 19 para orientar la reserva hacia la serie exacta, con verificación posterior.
- ACL de solo lectura para catálogos de sedes, ubicaciones y series a usuarios CUN; ningún permiso nuevo para crear/mover stock.
- No se modifica la depreciación nativa, actas, firmas, correos ni S3.
- Verificación estática completada; se requiere prueba de instalación e inventario local en `localhost:1869`.

## 19.0.1.4.1 — Corrección de carga Owl y pantalla inicial (2026-11-19)

- Corregido `OwlError: ctx.String is not a function` en el filtro Compañía del panel. El ID se convierte a texto en JavaScript (`companyOptions`) y Owl consume propiedades ya preparadas, sin constructores globales en la plantilla.
- La acción cliente `Panel de activos` queda asociada directamente al menú raíz **Asignación de Activos CUN**, para que sea la pantalla de entrada de la aplicación. Se conserva el submenú Panel de activos.
- Ante errores de consulta al servidor, el panel presenta aviso claro y opción Reintentar, sin mostrar indicadores en cero como si fueran resultados reales.
- Pruebas de regresión para expresiones Owl y apertura inicial añadidas. No se cambia Inventario, lotes, firmas, S3, roles ni contabilidad.
- Verificaciones estáticas: sintaxis de Python/XML/JS, referencias de recursos y ZIP. Pendiente la prueba en Odoo 19 local con recarga de recursos web.

## 19.0.1.4.0 — Panel de activos y trazabilidad individual (2026-11-19)

- Nuevo panel responsive «Panel de activos»: búsqueda, filtros, indicadores reales, disponibilidad por sede, bienes individuales y resumen por producto/sede.
- Botón principal «Crear solicitud de asignación» desde el panel, sin crear un circuito adicional.
- Backend de lectura limitado a compañías permitidas y roles CUN; no expone precios ni facturas y oculta custodios a perfiles solicitantes.
- Identificación obligatoria por serie única para **solicitudes nuevas** al enviarlas; Almacén obtiene el serial de la reserva real y no lo inventa.
- Los expedientes históricos mantienen su tratamiento anterior sin cambios destructivos.
- Vista de detalles integrada dentro del panel, sin abrir nuevas pestañas ni modificar inventario.
- No se crean productos, lotes, existencias, sedes ni datos de demostración dentro del módulo.
- Se amplían las pruebas y los documentos de continuidad.

## 19.0.1.3.14 — Trazabilidad completa en chatter (2026-11-18)

- Notas internas estructuradas en `mail.thread` para creación, envío, rechazo y motivo,
  preparación y verificación de transferencias, solicitud de devolución, firmas,
  finalización de entrega/devolución y documentos S3 con huella SHA-256.
- Cada firma indica el actor real; cuando Almacén capta la firma presencial,
  se diferencia entre el colaborador que firma y el usuario testigo autenticado.
- Correos en cola: se registra el evento, destinatarios y referencia `mail.mail`.
  Los cambios posteriores de estado (`sent`, `exception`, `cancel`, reintentos)
  se anotan desde `mail.mail.write`, sin prometer recepción real del mensaje.
- Los errores de SMTP no deben revertir inventario o firmas; los fallos del registro
  de estado se anotan en el log del servidor y no bloquean el procesamiento del correo.
- Sin modelo de bitácora paralelo, sin adjuntos PDF nuevos, sin credenciales S3 en el chatter,
  sin modificación de roles, movimientos, depreciación ni datos de negocio preexistentes.
- Nuevas pruebas de regresión de sanitización, cola nativa y rechazo trazado.

## 19.0.1.3.13 — Correos operativos y botones sin numeración (2026-11-18)

- Botones de entrega/devolución sin prefijos numéricos: se mantiene el estado y orden funcional visible.
- Odoo genera correos mediante seis plantillas editables en `data/cun_asset_mail_templates.xml`:
  solicitud enviada → Gestor/Administrador CUN; rechazo → solicitante con motivo;
  entrega lista para firma → solicitante; entrega firmada → solicitante;
  devolución solicitada → Gestor/Administrador CUN; devolución firmada → solicitante.
- No se ha creado rol adicional de Almacén ni direcciones fijas: destinatarios tomados de los usuarios activos, con correo y compañía autorizada.
- Correos sin PDF adjunto; enlace a la solicitud autenticada en Odoo. Los documentos siguen en S3 y se consultan dentro de la aplicación.
- Envío por cola nativa (`force_send=False`); requiere servidor de correo saliente y proceso de cola activos. Un fallo de correo no revierte traslados ni firmas.
- Si no existen destinatarios válidos, se registra una advertencia en el historial de la solicitud, sin bloquear la operación.
- Pruebas de regresión para botones, existencia de plantillas y selección de destinatarios; pendientes de ejecución en `entrepite19_pruebas`.

## 19.0.1.3.12 — Corrección de campo de menú en Odoo 19 (2026-11-18)

- Corrige el `RPC_ERROR` durante la actualización: `ir.ui.menu` ya no tiene el campo `groups_id`; en Odoo 19 se llama `group_ids`.
- La asignación de `group_ids` con comando de reemplazo mantiene el menú raíz limitado al rol Solicitante y a sus roles superiores por herencia; el acceso nativo de Contabilidad no habilita por sí solo el menú CUN.
- Actualiza la prueba de seguridad que también utilizaba el atributo obsoleto y añade una regresión específica sobre el XML del menú.
- Sin cambios en los datos de negocio, existencias, movimientos, documentos S3 ni permisos financieros nativos.
- Verificación estática efectuada; la prueba de actualización de la base `entrepite19_pruebas` sigue pendiente.

## 19.0.1.3.11 — Sin acceso efectivo cuando no se asigna un rol

- Cambia el texto del selector de roles Odoo 19 de «No» a «Sin acceso».
- Se restringe el menú raíz a los usuarios con rol CUN real.
- Se elimina el acceso indirecto mediante solo el grupo nativo de Contabilidad.
- Se desactivan ACL históricas de Aprobador, Almacén y Contabilidad sin alterar sus registros ni membresías en la BD.
- Gestor implica Solicitante y las capacidades técnicas necesarias de Inventario; Administrador implica Gestor.
- Reglas de lectura amplia solo para Gestor/Administrador; los solicitantes conservan la regla de solicitudes propias.
- Acciones contables CUN requieren tanto Gestor CUN como permisos de Contabilidad nativa.
- El resto del flujo de entregas, firmas S3, devoluciones y depreciación nativa permanece igual.

## 19.0.1.3.10 — Restauración del Administrador de activos CUN (2026-11-18)
- El grupo técnico existente `group_cun_asset_admin` recupera su nombre visible «Administrador de activos CUN» y su asociación al privilegio operativo CUN.
- El selector de permisos de Usuarios muestra tres niveles: Solicitante, Gestor y Administrador.
- Administrador hereda los permisos operativos del Gestor. No se le conceden permisos financieros ni se modifica la configuración nativa de Contabilidad.
- Se preserva el XML ID, las membresías existentes y las ACL del grupo; no se alteran asignaciones, inventario ni documentos.
- Los grupos históricos de aprobación, almacén y contabilidad continúan ocultos para compatibilidad.

## 19.0.1.3.9 — Simplificación de roles y contabilidad nativa

- Dos perfiles operativos visibles: **Solicitante de activos CUN** y **Gestor de activos CUN**.
- Los grupos anteriores de aprobación, almacén, administrador y contabilidad se mantienen solo por compatibilidad, fuera del selector.
- Consulta, vinculación y creación de activos contables requieren únicamente permisos nativos de Contabilidad Odoo.
- Menú contable, ACL y reglas de consulta integrados con `account.group_account_user`.
- La depreciación continúa exclusivamente bajo los procedimientos nativos de Odoo; no se conceden derechos contables a roles operativos.
- Actualizados pruebas, documentación técnica y guía de roles.

## 19.0.1.3.7 — Firma clara y accesible (2026-11-18)
- Se reorganiza el asistente en **1. Lea el acta → 2. Firme aquí → 3. Confirme la revisión**; PDF y firma permanecen en la misma ventana.
- La casilla de conformidad ahora presenta una **etiqueta explícita y clicable** junto al control, en lugar de aparecer sola y sin instrucciones.
- La casilla adicional de testigo solo se muestra cuando el operador registra presencialmente la firma de un colaborador distinto del usuario autenticado.
- Metadatos compactos y diseño adaptable para escritorio, portátil y móvil; sin cajas decorativas ni cambios a S3, documentos oficiales, Inventario o Contabilidad.
- Prueba de regresión para etiquetas visibles y condición de testigo. Requiere validación visual en Odoo 19 local.


## 19.0.1.3.6 — Actas en la misma pantalla (2026-11-13)

- Vista previa QWeb directamente dentro del asistente de firma con el widget **pdf_viewer** nativo de Odoo 19. El usuario puede leer el acta de entrega/devolución y firmar sin salir del modal.
- Los botones «Ver acta PDF», «Acta de entrega» y «Acta de devolución» abren ahora un **visor interno Odoo** (`target=new` para modal, no pestaña del navegador).
- Los PDF oficiales se recuperan bajo permiso del registro mediante `CunS3Service.download_bytes`, verificando el hash SHA-256 existente y sin crear nuevos adjuntos ni duplicar credenciales.
- Los PDF preliminares se renderizan desde los reportes QWeb sin subir borradores a S3.
- Se crean los asistentes transitorios antes de abrir las ventanas para que el visor tenga ID disponible; se separó la comprobación de permisos de la creación del asistente.
- Reglas de UX: no pedir aceptación de un documento invisible; no abrir pestañas externas para documentos de Custodia; no persistir PDFs preliminares en PostgreSQL.
- Actualizadas pruebas estáticas y guía de pruebas manuales. **Pendiente validación funcional en Odoo 19 local.**

## 19.0.1.3.5 — Acta visible antes de firmar y orden del traslado (2026-11-13)
- Se muestra enlace **Abrir acta en PDF** directamente en el asistente de firma, antes del panel de firma y de la aceptación. Abre en otra pestaña la plantilla QWeb vigente.
- Nuevos botones de **vista previa del acta PDF** en el encabezado de la solicitud y devolución pendientes de firma.
- El PDF preliminar muestra «DOCUMENTO PARA REVISIÓN — pendiente de firmas»; el PDF definitivo solo se genera en S3 tras ambas firmas.
- Secuencia destacada en Almacén: **1. Validar traslado en Inventario** → cuando el picking esté `done`, **2. Continuar al acta** → **3. Ver acta PDF** → Firmar.
- Idéntico orden en la devolución, con estado de traslado validado calculado mediante `stock.picking.state` (sin SQL ni configuración extra).
- Ajustes de etiquetas en español y CSS acotado al asistente; no se cambian movimientos, existencias ni contratos S3.
- Pruebas de regresión añadidas en `tests/test_asset_assignment.py`; pendiente ejecutarlas en Odoo 19 local.

## 19.0.1.3.4 — Compatibilidad stock.move Odoo 19 (2026-11-13)
- Corrige el RPC_ERROR en **Preparar entrega**: `stock.move` de Odoo 19 no tiene el campo `name`.
- El movimiento conserva `product_id`, `product_uom_qty`, `product_uom`, ubicaciones, compañía y `picking_id`; la descripción se obtiene del producto y el origen se guarda en el albarán (`stock.picking.origin`).
- La misma creación de traslado se utiliza para devoluciones y queda corregida sin alterar S3, firmas, reservas ni depreciación.
- Añade prueba de regresión del movimiento de entrega con los campos nativos de Odoo 19.
- Validación local pendiente: no es posible ejecutar el servidor Odoo del usuario desde este entorno.

## 19.0.1.3.3 — Formularios de usuario final (2026-11-13)
- Se elimina la alerta amarilla y el diseño de columnas rotas del asistente de rechazo.
- Se muestra el motivo obligatorio en un área de escritura amplia y los botones Confirmar rechazo / Cancelar.
- Se simplifican las ayudas de solicitudes, entrega, devolución, firmas, carga inicial y configuración: sin recuadros decorativos.
- Estilos CSS limitados al módulo y sin cambios de lógica de inventario o S3.
- Se mantienen permisos, validaciones y trazabilidad anteriores.


## 19.0.1.3.2 — Rechazo con motivo visible
- Corrige el error de rechazo: el botón abre un asistente modal con motivo obligatorio.
- Valida permisos, estado y ausencia de movimientos antes de rechazar.
- Guarda el motivo en la solicitud y en el chatter (HTML escapado).
- El rechazo ya no requiere buscar un campo oculto; se conserva la solicitud histórica.
- Incorpora regresiones de motivo obligatorio y rechazo fuera de estado.

# Historial de cambios

## 19.0.1.3.0 — Simplificación del proceso para RR. HH. (2026-11-13)

- RR. HH. selecciona el empleado destinatario, independiente del usuario solicitante.
- Selección de sede / almacén; ubicaciones técnicas resueltas en segundo plano por almacén, sin pedirlas al usuario final.
- Enviar solicitud pasa directamente a la cola de entrega (sin aprobación extra). El estado `submitted` permanece para compatibilidad con datos previos.
- Productos existentes almacenables disponibles para solicitud sin marcar previamente `cun_custody_eligible`.
- Firma presencial por colaborador sin cuenta Odoo, con operador de almacén como testigo identificado.
- Devolución con causa (cambio/retiro/daño/otro), detalle y estado físico; acta PDF S3.
- Históricos devueltos sin inventar movimiento retroactivo, pero requiriendo conciliación de Inventario para disponer de stock nuevo.
- Nuevo menú por procesos de RR. HH., Almacén, Activos asignados, Carga inicial y Administración técnica.
- Se conservan la depreciación `account.asset`, la carga inicial sin ajustes de stock, y las referencias S3.
- La asignación parcial desde cargas iniciales agrupadas reparte cantidades patrimoniales sin duplicarlas, y conserva el registro de origen.
- Se actualizan README, pruebas, diagramas, continuidad y manual técnico.

## Versiones previas

- `19.0.1.2.1`: campos faltantes de validación de carga inicial.
- `19.0.1.2.0`: importación patrimonial y configuraciones por almacén; se evitó modificación automática de quants.
- `19.0.1.0.5`: eliminación controlada de borradores.

## 19.0.1.3.1 — Selección automática de lotes y series
- Almacén ya no tiene que seleccionar manualmente el lote o serial en solicitudes.
- La reserva nativa de Odoo determina las unidades disponibles y el módulo vincula los lotes reservados con la solicitud y el acta.
- Si una cantidad de un mismo producto se reserva en varios lotes, el módulo divide internamente las líneas para conservar la trazabilidad.
- Los bienes con series físicas inexistentes en Inventario siguen bloqueados: no se fabrican identificadores ni se alteran los quants automáticamente.
- Las devoluciones preservan el mismo lote/serie del equipo entregado.


## Versión 19.0.1.3.8 — solicitudes y vínculo contable

- Nuevo acceso **Solicitudes → Crear solicitud** sin etiqueta exclusiva de RR. HH.
- Roles operativos con nombres sencillos y rol contable independiente.
- Opción **Contabilidad → Activos y depreciación** para vincular o crear el activo en la aplicación nativa y consultar su calendario.
- La contabilidad sigue a cargo de Odoo; no se alteran asientos ni se crean datos financieros automáticamente.


## 19.0.1.4.9 — Autocompletado de serie por producto

- Reparado el formulario de solicitudes: `onchange` al crear/cambiar `product_id` actualiza automáticamente el número de serie único disponible.
- Respaldo ORM para altas y cambios RPC de líneas guardadas, respetando series explícitas y sin duplicaciones dentro de la solicitud.
- Solo productos almacenables con `tracking = serial` en el selector de nuevas solicitudes; selección sujeta a inventario real por sede/ubicación.
- Acceso nativo a ficha de `product.product` desde las líneas y el panel de activos.
- Pruebas de cambios de variante, series múltiples y vínculos al producto.
- Actualizada documentación técnica, pruebas y continuidad; sin cambios en S3, depreciación, actas ni roles.
