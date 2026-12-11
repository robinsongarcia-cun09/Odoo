# Flujo funcional vigente — Activos CUN

## Menús y roles

- **Panel:** indicadores, filtros, bienes individuales, resumen por producto/sede y ficha. Disponible para los roles CUN.
- **Solicitudes:** Crear solicitud, Mis solicitudes, Solicitudes pendientes; gestores y administradores disponen además de Todas las solicitudes, Registro patrimonial y Carga inicial / Importar activos existentes.
- **Configuración:** Responsables de almacén y Ubicaciones compartidas, solo administrador CUN. Los antiguos menús Almacén, Custodia, Contabilidad y Uso compartido se conservan técnicamente donde corresponde, pero no están activos como accesos principales.

| Operación | Solicitante RR. HH. | Gestor Almacén | Administrador CUN |
|---|---|---|---|
| Crear/enviar solicitudes | Propias | Sí | Sí |
| Ver expediente y actas | Propios o autorizados como receptor | Compañías autorizadas | Compañías autorizadas |
| Solicitar devolución o cambio | Propias, aunque el empleado sea otro | Sí | Sí |
| Preparar entrega, recibir retorno, registrar daños/no devolución | No | Sí | Sí |
| Firma CUN | No | Según autorización | Según autorización |
| Ver producto desde panel | No | No | Sí |
| Parametrización | No | No | Sí |
| Emitir paz y salvo | No | Sí | Sí |

La firma receptora corresponde a la identidad autorizada, no al rol administrativo. En individual firma el trabajador; Almacén puede capturar su firma presencial con declaración de presencia, o se usa enlace privado. En compartido firma el solicitante autenticado y otro usuario autorizado firma por CUN. El administrador no sustituye al receptor ni se concede acceso general de Inventario a RR. HH.

## Asignación y recepción

```mermaid
flowchart TD
 A[Borrador: sede origen y series] --> B[Enviar a almacén]
 B --> C[Pendiente de entrega]
 C --> D[En preparación: traslado o comprobación física]
 D --> E[Pendiente de acta: confirmar recepción]
 E --> F{Bienes aceptados}
 F -->|Todos| G[Revisar y firmar acta]
 F -->|Algunos| H[Regularizar bienes rechazados]
 H --> G
 F -->|Ninguno| I[Regularizar retorno y cancelar]
 G --> J[Ambas firmas y PDF S3]
 J --> K[Bajo custodia]
```

1. Seleccionar bien desde Panel o crear solicitud. Elegir compañía, sede de origen, motivo y series disponibles (una unidad por línea). Ubicación del bien aparece justo después de Sede de origen. Individual: colaborador obligatorio y ubicación compartida de destino seleccionable (opcional por compatibilidad). Compartido: ubicación compartida obligatoria, sin empleado custodio. El destino puede ser de otra sede de la misma compañía. La ubicación logística y almacén se derivan del catálogo y quedan registrados al enviar. Cambiar sede de origen en borrador retira las líneas anteriores y actualiza las opciones; el destino independiente se conserva si es válido. El panel muestra la ubicación física real y el nombre del ambiente cuando hay acceso a la solicitud; antes de la entrega lo identifica como destino previsto.
2. Enviar a Almacén. Se bloquea si faltan responsables válidos; en traslado entre sedes con destino configurado se consideran origen y destino. Almacén puede rechazar con motivo. Preparar y confirmar entrega usando movimientos nativos; si se ha seleccionado un destino que coincide con el origen exacto se admite comprobación física sin movimiento artificial, en ambos tipos.
3. Antes de firmar, confirmar por serie Recibido, No recibido o No recibido por daño. Registrar motivo si se rechaza algún bien. Los rechazados no se ofrecen hasta verificar retorno físico y regularización de Inventario. Si no acepta ninguno, cancelar después del retorno; no emitir acta de entrega firmada. Si acepta algunos, formalizar solo esos bienes y conservar evidencia de los rechazados. Los dañados quedan bloqueados. Si Almacén ya firmó una versión preliminar y cambia la recepción, conservar esa evidencia y exigir nueva firma; una entrega ya formalizada se corrige mediante devolución.
4. Revisar PDF en el modal y firmar por receptor y CUN. La firma y la revisión deben estar autorizadas y corresponder a la revisión actual del acta. Ambas firmas y archivo definitivo S3 permiten cerrar la custodia. Los bienes individuales se vinculan al empleado y a Mantenimiento según la lógica nativa integrada; los compartidos pertenecen a la ubicación y al custodio de Almacén, no al solicitante como activo personal.

## Responsables de almacén

Configuración por compañía y almacén, con varios usuarios internos activos, roles Gestor/Administrador CUN, compañía permitida y dirección válida. Todos los elegibles reciben el evento correspondiente, deduplicado por correo; el administrador recibe solo si está configurado. La firma de CUN en compartido requiere un responsable de la sede aplicable distinto del solicitante; quien firma la entrega queda como custodio. La configuración no reasigna custodias previas ni altera firmas históricas. El cambio de custodio se formaliza mediante Solicitud. Para devolución compartida, firma por CUN un autorizado de la sede receptora.

## Devolución desde la misma asignación

1. Desde Bajo custodia, botón **Solicitud**: seleccionar uno, varios o todos los bienes; motivo y observaciones. Motivos: cambio de equipo, retiro/salida, daño/falla, reposición, cambio de custodia u otro. Los no seleccionados conservan custodia. El solicitante original puede iniciar la operación aunque el trabajador sea otro.
2. Gestor/administrador pulsa **Recibir devolución** en la asignación original. En un modal, elegir sede donde se recibe, verificar las series, indicar estado individual (Bueno, Regular, Dañado), novedad obligatoria para Regular/Dañado y confirmar recepción física. El sistema localiza la serie real y prepara/valida el retorno a la sede receptora. Si ya está en el destino exacto, registra comprobación sin otro movimiento. La sede original conserva la ubicación de salida si es válida; para otra sede se usa su origen configurado o raíz de existencias.
3. Se habilitan **Firmar recibido (CUN)** y la firma de receptor según identidad y etapa. Consultar acta desde la asignación original. Cuando hay varias operaciones pendientes, elegir la correspondiente en Actas e historial → Devoluciones. Tras ambas firmas y almacenamiento S3, cerrar custodia de los bienes devueltos y actualizar panel, historial y Mantenimiento. Bien bueno disponible; regular conserva novedad y condición; dañado bloqueado. La novedad queda en la operación, el acta y la trazabilidad del trabajador.

El estado técnico de la asignación permanece `assigned` mientras existan bienes bajo custodia. `return_flow_stage` muestra la fase activa: Devolución solicitada, Pendiente de firmas, Pendiente firma CUN, Pendiente firma receptor, Devoluciones en proceso o Equipo no devuelto. Al cerrar todas las devoluciones abiertas, la cabecera vuelve a Bajo custodia si quedan bienes asignados; muestra Devuelto si se devolvieron todos los bienes aceptados. Las devoluciones parciales finalizadas se consultan en Actas e historial y en el estado de cada línea. Aplica a individual y uso compartido. Los expedientes técnicos hijo conservan sus propias firmas, series y traslados. No se debe alterar una entrega original firmada.

## Cambio de custodia

Usar **Solicitud → Cambio de custodia** y seleccionar los bienes, motivo y tipo de nuevo destino: Individual (nuevo colaborador) o Uso compartido (otra ubicación, responsable de almacén opcional; si se mantiene el mismo ambiente, responsable distinto). Se admiten las cuatro combinaciones de tipo. Tras devolución firmada, el sistema prepara una nueva asignación vinculada en borrador con las mismas series y registro patrimonial. Enviar y formalizar nueva entrega; si se indicó un nuevo responsable autorizado, debe firmar por Almacén. Los otros bienes y actas anteriores no se modifican. Si falla la creación del borrador, queda trazabilidad y opción de reintento.

**Límite:** se generan acta de devolución y de nueva entrega; no existe traspaso directo con una sola acta. No simularlo ni crear movimientos retroactivos.

## Equipo no devuelto y paz y salvo

Si el trabajador no entrega, Almacén registra **Registrar no devolución** con motivo real en una operación pendiente sin traslado. El bien sigue bajo custodia y no disponible. El sistema deja constancia en Chatter de la operación y original, con fecha/usuario, y actividad para el solicitante interno activo de RR. HH. Puede retomarse la devolución cuando el bien llegue. La novedad cubre la operación seleccionada; para incidentes separados se requieren devoluciones separadas. No hay vencimiento automático, cobro, descuento de nómina ni baja de stock automática.

Desde una asignación individual totalmente devuelta, gestor/administrador puede pulsar **Generar paz y salvo**. Se exigen actas definitivas y ausencia de registros patrimoniales asignados y expedientes individuales abiertos del empleado en toda la compañía (incluye custodias compartidas históricas ligadas al empleado). El PDF institucional registra emisor, colaborador, fecha y referencia; S3 y SHA-256 preservan evidencia. Si ya existe, se abre el mismo PDF en el modal interno. Los documentos definitivos, incluyendo paz y salvo, se consultan en Actas e historial. No hay pestaña separada de Devoluciones: la sección de ese nombre contiene estado, motivo y acciones pendientes; las firmas y datos históricos permanecen en esa misma pestaña. Tanto individual como compartido usan la misma vista y conservan sus reglas de receptor y custodio. Es una constancia a fecha de emisión de custodias individuales, no certifica otras obligaciones, daños ni liquidación laboral. El compartido bajo Almacén no crea deuda personal del solicitante. No se emite automáticamente ni incorpora firma manuscrita independiente.
