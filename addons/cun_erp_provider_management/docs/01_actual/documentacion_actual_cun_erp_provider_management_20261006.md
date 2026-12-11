# Documentación actual — CUN ERP Provider Management

## Control del documento

| Campo | Valor |
|---|---|
| Módulo | `cun_erp_provider_management` |
| Odoo | 19 Enterprise |
| Versión documentada | `19.0.8.20.126` |
| Fecha | 2026-11-26 |
| Estado | Vigente |
| Propósito | Fuente técnica y funcional principal del módulo |

> Este documento resume el comportamiento vigente. Los documentos por versión,
> hotfixes, pruebas antiguas y decisiones históricas se conservan en
> `docs/historico/`, pero no deben usarse como fuente principal para entender
> el funcionamiento actual.

---

### 19.0.8.20.126 — Validación integral de ubicaciones y descarga de diagnóstico CUN (2026-11-26)

- La ficha de migración agrega **Ubicaciones pendientes** (25 por página) con país/estado de origen, motivo geográfico y resultado real de la simulación. Esta clasificación es independiente de **Aptos** / **Con errores**: una línea puede tener ubicación pendiente y otros errores.
- Nuevas descargas XLSX: **Diagnóstico completo** para todas las líneas del lote y **Ubicaciones pendientes** para su análisis; se conservan las descargas previas de Aptos y Con errores. Exportaciones restringidas a aprobadores CUN; no incluyen credenciales, tokens ni claves S3.
- En datos verificados del Excel `Libro1_CUN_state_code_corregido.xlsx`: **4.233** proveedores, **96** sin `country_code`, **24** extranjeros con país pero sin `state_code`; 17 registros extranjeros fueron corregidos previamente solo cuando la región estaba verificada. Los 96 sin país no pueden importarse con la regla actual; los 24 sin región pueden importarse con advertencia solo si no presentan otros errores.
- Se entrega una copia de la plantilla con cuatro hojas originales inalteradas y `CUN_RESUMEN`, `CUN_PREVALIDACION`, `CUN_UBICACIONES_120`, `CUN_INSTRUCCIONES`. La prevalidación desconectada **no reemplaza** la simulación en Odoo 19, que comprueba catálogos del destino, permisos y duplicados de contactos.
- No se modifica el método de importación, la normativa de documentos/NIT, ni la creación controlada de ciudades o estados. El portal mantiene la regularización obligatoria de los históricos incompletos antes de operar.

**QA:** comprobar carga del Excel y 4 hojas originales, conteos de líneas, pestaña de ubicaciones, exportación de los cuatro grupos, que las líneas sin país sean errores y que la importación solo procese `valid` / `warning`. Ejecutar pruebas reales en `localhost:1869` antes de Odoo.sh.

---

### 19.0.8.20.118 — Unificación de indicadores e historial de evaluaciones del proveedor (2026-11-24)

- En el formulario nativo de **Proveedores**, las dos pestañas anteriores (**Historial evaluaciones CUN** e **Indicadores CUN**) se reemplazan por **una sola pestaña «Evaluaciones CUN»**.
- En la parte superior aparecen **Indicadores CUN — último semestre evaluado**: total de evaluación CUN, OC evaluadas, semestre y clasificación; conservan sus campos y fórmulas existentes. La explicación se mantiene en un icono informativo (sin recuadros de ayuda).
- Debajo se presenta **Historial de evaluaciones CUN**, con las encuestas reales, tabla limitada a 10 filas, **Ver todas** para paginar mediante la lista nativa y **Ciclos anulados** para auditoría.
- **Solo cambia la presentación XML del formulario**: no se modifican modelos, seguridad, cálculos del comparador, pagos, devoluciones, recepciones, contratos, actas ni S3.

**Validación de QA:** abrir un proveedor con `supplier_rank > 0` y verificar una única pestaña «Evaluaciones CUN» que contenga las cuatro métricas y el historial con sus botones; confirmar que desapareció «Indicadores CUN» como pestaña independiente. Validar con el proveedor que tenga 11 o más encuestas que el acceso «Ver todas» siga abriendo la lista paginada.

---

### 19.0.8.20.117 — Reposición por devolución y expediente paginado (2026-11-24)

**1. Devolución con nueva recepción en la misma OC.** Si una OC CUN confirmada y enviada tiene una devolución nativa `stock.picking` ya validada a proveedor (`return_id`, `state=done`, destino `supplier`), la devolución actualiza las cantidades pendientes cuando su movimiento usa `to_refund`. Si hay demanda neta y ninguna recepción abierta, aparece el botón **Recibir nuevamente**, tanto en la OC como en la devolución. También se conserva para recepciones canceladas. El botón llama a `purchase.order._create_picking()` de `purchase_stock`, que resta las devoluciones del cálculo `_get_qty_procurement` y crea movimientos nuevos ligados a las mismas líneas de OC. **No** reabre o modifica la recepción, devolución, seriales ni existencias antiguas. Tampoco modifica precios o cantidades pactadas ni genera el documento automáticamente: se requiere un clic autorizado de Inventario. Las devoluciones realizadas sin actualizar la cantidad recibida de la OC (`to_refund=False`) no habilitan este mecanismo por no existir demanda neta pendiente; deben revisarse funcionalmente, no alterar stock por SQL.

**Compatibilidad con devoluciones ya hechas antes del upgrade:** en `P00091` u otra OC con devolución completada en una versión previa, el primer clic en **Recibir nuevamente** reconcilia las evaluaciones de la devolución total antes de crear la nueva recepción; no es necesario repetir la devolución.

**2. Restablecimiento de evaluaciones después de devolución total.** Al validar una devolución CUN que deja todas las líneas de bienes con `qty_received=0` y no hay servicios aceptados, se marca una nueva referencia de ciclo en la OC. Se anulan todas las encuestas vigentes de esa OC y se crea una copia inmutable de su nota anterior, evaluador, respuestas, observaciones, fecha y motivo en `cun.supplier.evaluation.audit`. La evaluación inicial de Compras vuelve a pendiente, y las de recepción/factura quedan anuladas hasta que se produzcan **nuevas evidencias**. Las recepciones y facturas anteriores a la devolución total no pueden reactivar su resultado. Los resultados anulados dejan de aportar al total del proveedor y al comparador. **No** borra encuestas de otras OC ni genera duplicados por fase, y tampoco cancela facturas, notas crédito, contratos ni actas firmadas. Una devolución parcial conserva el ciclo activo y las cantidades netas pendientes, sin reiniciar toda la OC.

**3. Registro del proveedor, separado del cálculo.** La pestaña **Historial evaluaciones CUN** lista encuestas reales (OC, fase, evaluador, estado, nota y fecha), con `limit=10` y acceso **Ver todas**, que abre una vista nativa de Odoo con filtros y paginador. **Ciclos anulados** abre el registro inmutable de encuestas previas (incluyendo respuestas y motivo). La pestaña **Indicadores CUN** muestra únicamente el consolidado de las OC completas del último semestre; ya no aparece el recuadro azul de ayuda. Los detalles de interpretación están en iconos `fa-info-circle` con `title`, sin saturar el formulario. Permisos y reglas de evaluaciones originales se conservan; el nuevo historial de anulación es de solo lectura y aplica la misma regla de acceso por evaluador, comprador o solicitante.

**4. Alcance y cautela contractual.** Las actas y contratos firmados no se reescriben ni desfirman por una devolución. Si se había firmado el Acta Final antes de devolver la totalidad, Compras debe verificar documentalmente si la nueva entrega exige otra acta según su política; el módulo no elimina documentos jurídicos. Si una factura previa está contabilizada, la devolución no la cancela automáticamente: Contabilidad deberá gestionar la nota crédito o el ajuste que corresponda bajo su flujo nativo.

#### Pruebas prioritarias de regresión — base local de QA

| Escenario | Resultado esperado |
|---|---|
| `P00091`: recepción hecha + devolución hecha a proveedor; Recibido = 0 | Botón **Recibir nuevamente** en OC y devolución, siempre que no haya recepción abierta y `to_refund=True` |
| Pulsar **Recibir nuevamente** | Abre **una** nueva `WH/IN` con demanda neta de la OC; conserva movimientos previos |
| Pulsar de nuevo con la recepción abierta | No crea duplicados; el botón desaparece hasta cerrar/cancelar la operación existente |
| Devolución parcial | Se mantienen cantidades recibidas netas y evaluaciones; no se reinicia el ciclo completo |
| Devolución total | Encuestas anteriores dejan de puntuar; copias inmutables en **Ciclos anulados**; inicial pendiente |
| Recibir nuevamente con serial y firma CUN | Se reactiva fase de recepción solo con la nueva firma/recepción aceptada |
| Factura antigua tras devolución total | No reactiva la evaluación final; se requiere factura nueva válida posterior al nuevo recibido |
| Proveedor con 25 encuestas | Vista limitada a 10, navegación nativa con **Ver todas**; el resumen está en **Indicadores CUN** |
| Proveedor con 2 encuestas del mismo ciclo reactivadas y anuladas | Historial inmutable distingue intentos anteriores y no añade sus puntuaciones al comparador |
| OC con contrato y Acta Inicial pendiente | Se conserva bloqueo previo de recepción |
| OC con Acta Final firmada y retorno total | Contrato/actas intactos; verificar política de nuevo Acta Final antes de cerrar ciclo |
| Servicios, otras OC, devoluciones nativas sin requisición CUN | Sin cambios |

**Validación local pendiente:** Odoo 19 Enterprise y la base local CUN no están disponibles dentro del empaquetador. Los tests de negocio, migración de vistas, permisos, enlaces contractuales, firma, factura y devolución real requieren actualización del addon en una copia de base y pruebas UI. Las evaluaciones anuladas antes de esta versión conservan su evidencia previa en el chatter y campos `cun_previous_*`; la tabla inmutable empieza a registrar nuevos ciclos tras instalar esta versión.

---

### 19.0.8.20.116 — Serial real, cancelaciones y expediente de evaluación de proveedores (2026-11-23)

**1. Inventario: columna de Números de serie.** La recepción CUN muestra los seriales efectivamente diligenciados mediante el detalle nativo (`stock.move.line.lot_id`/`lot_name`), separados por coma si hay varios. Si falta alguno para la cantidad recibida, muestra `REQUERIDO` en rojo dentro de la celda, y conserva el bloqueo al validar. No se presenta `OK` como sustituto del número real. No se añade `Serial CUN` ni se modifica la captura estándar de inventario. Las operaciones no-CUN conservan su comportamiento anterior.

**2. Recepción cancelada.** Se habilita `Generar nueva recepción` desde la recepción CUN cancelada y desde su OC cuando no existe otra recepción de entrada abierta y queda demanda de bienes. Se verifica que la OC esté confirmada y enviada, y que el Acta Inicial contractual esté firmada cuando aplique. El método invoca `purchase.order._create_picking()` nativo de Odoo 19, que utiliza las líneas de compra y los movimientos ya existentes para proponer cantidades pendientes. La recepción cancelada **no** se reactiva, borra ni vuelve a estado listo. La creación se realiza bajo petición del usuario autorizado de Inventario; no se generan recepciones automáticas en una cancelación.

**3. Evaluaciones vinculadas a eventos.** Solo las encuestas CUN cuya activación depende de una recepción firmada o factura vigente pueden anularse cuando desaparece su hito. Al cancelar un recibido, se comprueba si todavía hay **algún** recibido CUN firmado y hecho para la OC (incluidos servicios); si lo hay, no se anula por esa cancelación. Al cancelar una factura, las evaluaciones activadas por la creación de la factura (y también contabilización, cuando era contabilizada) quedan `Anulada por cancelación` aunque haya otras facturas, pues cambió su evidencia. Al devolver una factura contabilizada a borrador se anulan solo encuestas activadas por `invoice_posted` cuando ya no hay otra factura contabilizada. Eliminar borradores relacionados también recalcula el estado. Las encuestas de la etapa inicial no se modifican por cancelaciones de recepción/factura.

**4. Trazabilidad sin duplicación de encuestas.** No se cambia la unicidad `order_id, phase` ni se eliminan encuestas. La anulación conserva la nota previa, finalización anterior y causa, y registra en el chatter de la encuesta su estado, respuestas y observaciones anteriores. La evaluación anulada no puntúa en la OC ni en el comparador. Cuando vuelve a ocurrir el evento configurado en la misma OC, la encuesta existente se reactiva como pendiente y deja las respuestas limpias para una nueva calificación; el registro anterior permanece auditado. Se conservan las plantillas/pesos congelados por OC y la identidad del evaluador.

**5. Proveedores (`res.partner`).** Pestaña **Evaluaciones CUN** para usuarios internos de Compras con resumen del semestre evaluado más reciente (promedio `/100`, número de OC completas, semestre, clasificación) y relación de encuestas individuales a las que el usuario tiene permiso. En la vista lista de Proveedores se añaden columnas **Total evaluación CUN** y **OC evaluadas CUN**. No se amplían ACL ni reglas de acceso por este cambio; las personas no autorizadas siguen sin poder leer encuestas ajenas. El cálculo consolidado es por proveedor comercial y compañía; solo cuenta OC CUN con todas sus encuestas obligatorias finalizadas y vigentes.

**Conservación de alcance:** No hay cambios de firmas, estados legales de contratos/actas, almacenamiento S3, impuestos, pagos, factura nativa, devoluciones, rutas generales, cotizaciones, presupuesto, adjudicación ni permisos existentes. Odoo sigue definiendo cantidades recibidas y facturables.

#### QA manual imprescindible en Odoo 19 (`localhost:1869`)

| Caso | Resultado esperado |
|---|---|
| 1 serial requerido, no diligenciado | `REQUERIDO` rojo en la celda; `Validar` no permite terminar |
| 1 serial real guardado en Detalles | La celda muestra el valor exacto; sin rojo |
| 2 unidades y solo 1 serial | `REQUERIDO · SERIAL` rojo; no permite validar |
| Recepción pendiente cancelada (sin entregar) | Mantiene picking cancelado; botón de recuperación crea nueva `WH/IN` con movimientos faltantes |
| Intentar recuperar dos veces | La segunda no crea duplicados si ya hay una recepción abierta |
| OC con contrato, Acta Inicial sin firmar | Se bloquea la recuperación por la misma regla contractual vigente |
| Recibo de bienes firmado y válido, factura cancelada | Se conserva evaluación del recibido; evaluación de factura queda anulada y no puntúa |
| Crear nueva factura tras cancelar anterior | La encuesta de factura se reabre pendiente, sin respuestas anteriores; evaluación inicial no se toca |
| Cancelar una de varias facturas | Solo se anulan encuestas dependientes de factura de esa OC; las otras OC no se afectan |
| Anulación de última recepción firmada de la OC | La encuesta vinculada a ese hito se anula (si la operación es legalmente cancelable en Odoo) |
| Proveedor con evaluaciones completas de varias OC | Total = promedio de OC completas del semestre más reciente; lista y pestaña lo muestran |
| Proveedor con encuestas anuladas o pendientes | No aporta sus notas anuladas al consolidado histórico |
| Proveedor sin encuestas | `Sin evaluación CUN`, total `—`, 0 OC |
| Operación ajena a requisiciones CUN | Recibos/facturas/compras tradicionales sin cambios |

**Nota de pruebas:** Se validó sintaxis y estructura del addon, pero el entorno de empaquetado no dispone de una instancia Odoo 19 ni base de datos empresarial. Debe validarse instalación/upgrade e integración transaccional en una copia de base local antes de QA/producción.

---

### 19.0.8.20.115 — Presentación y explicación de histórico en comparador (2026-11-23)

- La columna **Historial /10** del ranking de ofertas cambia a **Total historial CUN**. Cuando hay evaluaciones formales completas, presenta **Evaluación total: N/100** (promedio de OC evaluadas del último semestre con resultados completos), en lugar de mostrar únicamente su contribución ponderada N/10.
- **Evaluación CUN** conserva la nota formal consolidada y el semestre/cantidad de OC evaluadas. Ambas columnas pueden mostrar el mismo número sobre 100 cuando se alimentan del mismo consolidado; esto es intencional y se explica en la ayuda.
- Si no existen evaluaciones CUN completas, **Total historial CUN** muestra **Historial de compras: N/100**, equivalente visual al indicador de cantidad/recencia de órdenes, e indica que no es una evaluación formal. No se inventan encuestas ni se considera cero una pendiente.
- La ayuda desplegable distingue **Evaluación CUN** (desempeño formal), **Total historial CUN** (indicador histórico mostrado sobre 100) y **Puntaje comparativo** (oferta actual sobre 100: precio 35, entrega 15, pago 10, garantía 10, transporte 5, validez 5, completitud 10, historial 10).
- **No cambia la fórmula**: el historial sigue aportando un máximo de 10 de los 100 puntos comparativos. Por ejemplo, historial formal 77,5/100 aporta 7,75 puntos. No se cambian selección de ganador, adjudicación, encuestas, S3 ni compras/inventario/contabilidad.

**QA:** con evaluación histórica 77,5/100 debe verse `Evaluación total: 77.5/100` en la nueva columna; el comparativo debe mantener el puntaje previo (p. ej. 42,8/100). Con proveedor sin encuesta cerrada, debe verse `Historial de compras` y nunca `Evaluación total`. Verificar adjudicación única y por producto.

### 19.0.8.20.114 — Estado de serial dentro de la columna nativa (2026-11-23)

- **Corrección de UX:** se elimina el aviso grande rojo superior: la obligatoriedad se muestra **en la fila del producto**, dentro de la columna **Números de serie**.
- **Sin serial:** se muestra la insignia **REQUERIDO** de color rojo.
- **Seriales suficientes:** se muestra **OK** en color neutro, sin alerta roja.
- La columna **Serial CUN** desaparece de la tabla (el campo auxiliar pasa a mostrarse únicamente como el estado en Números de serie).
- El botón **Detalles** sigue siendo el mecanismo nativo de captura de seriales (uno por unidad), sin inventar campos de inventario ni sustituir `stock.move.line`.
- Para traslados **no CUN**, se conserva la columna nativa `lot_ids` y su comportamiento anterior. Para recepciones CUN se presenta el estado visual en esa misma posición; los seriales reales se consultan/registran en **Detalles**.
- El bloqueo del servidor y el asistente de firma siguen sin cambios. En movimientos CUN terminados se conserva la indicación **OK** cuando los seriales efectivamente cubren lo recibido.

**QA en `WH/IN/00060`:** sin serial debe verse **REQUERIDO** rojo en la columna **Números de serie** (sin aviso superior ni columna extra); tras guardar un serial válido desde **Detalles** debe cambiar a **OK** neutro. Comprobar 2 unidades con solo 1 serial, otras operaciones no CUN, productos no serializados y validación/firma.

### 19.0.8.20.113 — Advertencia roja de seriales en la recepción CUN (2026-11-23)

- Se retiró la columna visual **Serial CUN** del listado de Operaciones en la recepción central de Inventario.
- Se mantienen los **Números de serie** y el botón **Detalles** de `stock.move`/`stock.move.line` nativos de Odoo; no se crean seriales paralelos CUN.
- Cuando una recepción de la Requisición CUN tiene cantidades positivas pendientes de serial, el formulario muestra un **aviso rojo** antes de las pestañas y el campo nativo `lot_ids` se resalta en rojo para la línea correspondiente.
- `cun_serial_status` permanece únicamente como dato técnico invisible para evaluar la decoración; `cun_missing_serials` controla el aviso contextual. Ninguno requiere entrada manual.
- Se conserva la validación **backend** de seriales antes de firmar (`button_validate`, `_action_done` y asistente de firma); no se cambian firmas, cantidades, existencias, devoluciones, actas, facturación ni S3.
- Fuera de las recepciones entrantes vinculadas a requisiciones CUN, no se muestra el aviso y no se añade una nueva restricción.

**QA local (`localhost:1869`):** abrir una recepción CUN con producto de seguimiento por número de serie y cantidad positiva; comprobar que aparece aviso rojo y no existe columna Serial CUN. Intentar Validar sin serial (debe bloquearse). En **Detalles** registrar un serial por unidad, guardar y comprobar que desaparece la alerta; validar y continuar con la firma. Repetir con un producto sin seguimiento de serie y una recepción no CUN para descartar falsos positivos. Para más de una unidad, validar la condición uno por unidad y recepciones parciales.

### 19.0.8.19.77 — Dominios CUN configurables y resolución automática de URLs

- Se incorporó en **Ajustes → Integraciones CUN → Dominios y URLs CUN** la configuración de dos bases URL independientes: **Portal Proveedores CUN** e **Interna / Administrativa CUN**.
- Los enlaces externos dirigidos a proveedores (registro, cotización, Portal, solicitudes de cambio y firma de Actas) usan la URL de Portal cuando está configurada.
- Los enlaces dirigidos a compradores, aprobadores y administradores usan la URL Interna cuando está configurada.
- Si una URL se deja vacía, el módulo conserva compatibilidad automática con cualquier entorno: primero toma el host de la petición HTTP actual (por ejemplo `http://localhost:1869` o el host de una rama Odoo.sh) y, cuando no hay petición HTTP, utiliza `web.base.url` como fallback.
- Las URLs se normalizan y validan al guardar: solo se aceptan bases `http://` o `https://`, sin rutas, parámetros ni fragmentos. Para comodidad, un dominio sin esquema se completa con `https://`; `localhost`/`127.0.0.1` se completan con `http://`.
- Se agregó **Comprobar resolución de URLs**, que muestra la URL efectiva y su origen sin modificar `web.base.url`.
- La configuración del módulo no sustituye el alta DNS/SSL del dominio en Odoo.sh; únicamente centraliza qué dominio debe utilizar el código CUN para generar enlaces.
- No se fuerza redirección por host ni se cambian permisos: Portal y backend siguen protegidos por los grupos y reglas estándar de Odoo.

### 19.0.8.19.75 — Justificación automática desde el comparador

- Al seleccionar un proveedor en **Comparación de precios**, el comparador muestra la **Conclusión / justificación sugerida** asociada al análisis asistido.
- Al pulsar **Usar proveedor seleccionado**, esa conclusión se copia automáticamente en `Justificación de selección` de la Requisición junto con la precarga del proveedor, precio unitario e IVA.
- Si el proveedor seleccionado coincide con la recomendación (o está empatado), se reutiliza exactamente la conclusión visible del comparador. Si el Cotizador selecciona una propuesta distinta de la mejor valorada, la justificación conserva la conclusión comparativa y deja explícita la selección manual.
- Al reabrir el comparador, si ya existe un proveedor propuesto, este se precarga en el selector y se muestra también la justificación actual almacenada en la Requisición.
- La justificación sigue siendo editable por el Cotizador antes de **Enviar a validación**; el comparador no adjudica ni aprueba automáticamente.

### 19.0.8.19.74 — Nomenclatura S3 aplicada sin ampliar el alcance

- Se retiró por completo la ampliación experimental de sincronización de imágenes nativas de Productos, Contactos y Empleados.
- No se heredan `product.template`, `product.product`, `res.partner` ni `hr.employee` para sincronizar imágenes; tampoco se intercepta `ir.attachment` ni el chatter.
- No existe `cun.s3.managed.object`, no hay menú de objetos administrados ni botón de sincronización masiva de imágenes.
- Los flujos S3 que ya existían (documentos de proveedor, cambios de proveedor, cotizaciones/propuestas, Actas CUN y firmas) conservan su funcionamiento y ahora construyen las claves de **nuevos objetos** con la jerarquía corporativa:
  `/{ID Entidad}/{Programa-Cargo}/{Módulo}/{ID Solicitud}/{Fecha UTC}/{Objeto}`.
- Los prefijos nuevos usan identificadores opacos; no se incluye NIT, cédula, nombre, correo ni cuenta bancaria en la clave S3.
- Los segmentos se normalizan a minúsculas ASCII con `a-z`, `0-9` y `_`; los objetos usan nombres estables en minúsculas.
- Los `storage_key` históricos ya persistidos no se renombran ni se migran automáticamente.

### 19.0.8.19.71 — Portal proveedor: carga y visualización PDF estable

- La carga de RUT, documento de identidad y referencia bancaria desde el Portal captura también errores de clave maestra/credenciales AWS como errores funcionales; ya no deben terminar en HTTP 500.
- La persistencia de metadatos del documento usa un savepoint: si la escritura en Odoo falla después de cargar el archivo a S3, el portal conserva una transacción válida y realiza limpieza best-effort del objeto recién cargado.
- La visualización de documentos oficiales y documentos pendientes del Portal ya no redirige al navegador a una URL prefirmada. Odoo descarga el PDF servidor-a-servidor desde S3 y lo entrega inline por una ruta autenticada.
- Los errores de S3 durante la visualización regresan a la pestaña Documentos con un mensaje controlado, manteniendo la sesión del proveedor.
- Se conserva AWS S3 como almacenamiento maestro; PostgreSQL guarda solo metadatos y no el binario PDF.

### 19.0.8.19.69 — UX de OC y cierre de selección de Actas

- La cabecera operativa de la OC conserva el flujo CUN, pero el bloque de Actas se compactó para reducir carga visual.
- Se muestra una sola guía contextual por etapa: Enviar OC, Actas, Recepción o Facturación.
- La selección `Acta Inicial` / `Acta Final` queda congelada al completar las firmas requeridas y también si ya existe recepción o factura.
- El bloqueo es doble: solo lectura en la vista y validación backend en `purchase.order.write`; no puede omitirse mediante RPC/importación.
- El cierre de Actas no altera los flujos nativos posteriores: bienes siguen usando `stock.picking` / Recibir y servicios pasan directamente a facturación cuando corresponde.


## 1. Objetivo

El módulo implementa el proceso CUN de proveedores y compras sobre modelos
estándar de Odoo 19, evitando modificar el core y evitando duplicar procesos
que ya existen en Odoo.

Principio:

```text
Odoo estándar = base operacional
cun_erp_provider_management = reglas, controles y experiencia CUN
```

---

## 2. Componentes principales

El módulo integra principalmente:

- `res.partner`: proveedor operativo estándar.
- solicitudes CUN de proveedor: expediente, documentos y aprobación.
- `approval.request`: Requisición de compras CUN.
- cotizaciones CUN y propuestas de proveedores.
- Comparador Cotizador.
- `purchase.order`: RFQ / Orden de compra estándar.
- `purchase.requisition`: soporte técnico legado de Contrato de compra, actualmente oculto del flujo operativo.
- Acta Inicial y Acta Final.
- Portal de Proveedores CUN.
- AWS S3 para documentos, propuestas, actas y firmas.
- facturación, recepción y pagos estándar de Odoo condicionados por reglas CUN.

---

## 3. Flujo general

```text
Proveedor CUN
→ Registro / actualización de información
→ Aprobación

Requisición CUN
→ Aprobaciones
→ Cotizador
→ Invitación a cotizar
→ Propuestas
→ Comparador Cotizador
→ Adjudicación
→ Validación
→ Onboarding del ganador externo si aplica
→ RFQ / Orden de compra
→ Confirmación técnica de la OC
→ 1. Enviar OC CUN
→ 2. Firmar Acta Inicial y/o Acta Final
→ 3. Recepción
→ 4. Facturación
→ Pago
```

---

## 4. Proveedores CUN

El proveedor aprobado se representa operativamente en `res.partner`.

La solicitud de proveedor mantiene la información de gobierno:

- identificación;
- persona natural/jurídica;
- sector económico;
- categorías/subcategorías;
- información tributaria;
- información bancaria;
- documentos;
- aprobaciones;
- motivo de rechazo;
- trazabilidad.

Los cambios sensibles usan solicitudes de cambio independientes por tipo:

- categorías;
- tributaria;
- bancaria;
- documentos.

Puede existir una solicitud activa por cada tipo.

---

## 5. Portal de Proveedores CUN

El Portal conserva las rutas y permisos estándar de Odoo cuando corresponde,
pero usa navegación lateral CUN.

Estructura vigente:

```text
Inicio

Mi cuenta
├─ Datos básicos
├─ Categorías
├─ Información tributaria
├─ Información bancaria
├─ Documentos
├─ Actas
└─ Solicitudes de cambio

Cotizaciones
└─ Cotizaciones CUN

Facturación
├─ Sus órdenes
├─ Nuestras órdenes
├─ Sus facturas
└─ Nuestras facturas
```

El dashboard muestra:

- estado del proveedor;
- identificación;
- sector económico;
- correo;
- métricas de facturación/pago;
- ficha resumida del proveedor;
- accesos rápidos.

Las vistas estándar de facturas y órdenes siguen siendo las de Odoo, presentadas
dentro de la navegación CUN.

---

## 6. Requisición de compras CUN

La Requisición usa `approval.request`.

Consecutivo:

```text
CPE00001
```

Incluye, entre otros:

- solicitante;
- jerarquía organizacional;
- ubicación de trabajo;
- centro de costo;
- presupuesto;
- productos/servicios;
- aprobadores;
- validación técnica cuando aplica;
- estado de compras CUN.

El botón estándar `Adjuntar documento` no forma parte del flujo visible de la
Requisición CUN.

En líneas de Requisición CUN solo pueden utilizarse productos/servicios con
`purchase_ok = True`. La regla se aplica tanto en el dominio visual como en
validaciones backend.

Para cancelar una Requisición CUN se utiliza únicamente **Cancelar requisición**
con el flujo y trazabilidad CUN. Las acciones nativas equivalentes de Approval
se ocultan en las CPE para evitar caminos paralelos; las solicitudes estándar de
Odoo conservan su comportamiento nativo.

---

## 7. Cotización

El Cotizador CUN administra:

- proveedores CUN aprobados;
- candidatos externos;
- fecha límite;
- invitaciones;
- correo y WhatsApp cuando corresponda;
- recepción de propuestas;
- PDFs oficiales;
- datos económicos y comerciales.

La propuesta permite registrar:

- precio unitario;
- IVA;
- validez de oferta;
- término de pago;
- plazo de entrega;
- transporte/cargue/descargue;
- garantía;
- cobertura;
- centro de servicio;
- mantenimiento preventivo;
- distribuidor autorizado;
- tipo de garantía.

El valor total en letras se calcula automáticamente.

---

## 8. Comparador Cotizador y adjudicación

El Comparador Cotizador presenta por proveedor:

- producto;
- cantidad;
- precio unitario;
- IVA;
- total;
- condiciones comerciales;
- total de propuesta;
- ganador cuando ya existe adjudicación.

La pestaña se hace visible al enviar a Validación de adjudicación. Si la
adjudicación es devuelta, se oculta hasta un nuevo envío. Después de aprobación
permanece visible como trazabilidad.

Al aprobar definitivamente se notifican resultados:

- ganador registrado: correo de propuesta seleccionada;
- no seleccionados con propuesta: correo de resultado;
- ganador externo: el correo de onboarding informa que fue seleccionado y evita
  duplicar mensajes.

El comparador incorpora un **análisis comparativo asistido** de carácter
informativo. Evalúa precio, plazo de entrega, forma de pago informada, garantía,
transporte, validez, completitud comercial e historial de compras en Odoo.

La recomendación no adjudica automáticamente. Diferencia entre mejor precio,
propuesta mejor valorada y decisión final del responsable de adjudicación. Los
valores `—` se interpretan como no informados, no como cero.

El proveedor propuesto puede elegirse desde el comparador o directamente en la
Requisición. Ambas rutas usan la misma lógica de precarga de precio e impuestos
de la propuesta recibida.

---

## 9. Orden de compra y Actas CUN

La compra usa `purchase.order` estándar, pero la Orden originada en una
Requisición CUN queda controlada por las reglas del proceso CUN.

El Contrato de compra se conserva técnicamente en backend, pero está oculto del
flujo operativo vigente hasta que la CUN confirme si será utilizado. El Acta
Inicial ya no depende de un Contrato de compra.

Secuencia vigente:

```text
Confirmar OC
→ 1. Enviar OC CUN
→ 2. Acta Inicial y/o Acta Final
→ 3. Recepción
→ 4. Facturación
```

Reglas principales:

- en nuevas OC CUN, Acta Final queda seleccionada por defecto;
- el comprador puede seleccionar Acta Inicial, Acta Final o ambas;
- al menos una Acta es obligatoria para continuar;
- ninguna Acta puede firmarse antes de enviar la OC al proveedor;
- la recepción permanece bloqueada hasta que la OC esté enviada y las Actas
  requeridas estén completamente firmadas por ambas partes;
- la facturación se habilita después de la recepción;
- las líneas de una OC creada desde Requisición CUN son protegidas: no se deben
  agregar, eliminar o alterar productos/precios/impuestos por fuera de la
  adjudicación aprobada;
- `Reenviar OC CUN` queda disponible después del primer envío sin reiniciar el
  flujo.

El correo de envío de OC renderiza texto enriquecido correctamente y adjunta
únicamente las Actas que ya estén completamente firmadas cuando corresponda.

---

## 10. Cancelación y reapertura

Si una Orden de compra CUN se cancela:

- las firmas existentes no se eliminan;
- Actas firmadas quedan como evidencia histórica;
- enlaces pendientes dejan de ser válidos;
- la Requisición puede pasar a `OC cancelada - Requiere nueva adjudicación`;
- puede reabrirse la adjudicación sobre la misma CPE cuando no existan
  movimientos contables/logísticos incompatibles.

---

## 11. Facturas en Portal

Odoo diferencia:

```text
/my/invoices?filterby=invoices
/my/invoices?filterby=bills
```

El Portal CUN marca cada opción de forma independiente.

La tabla explica:

- `Saldo por pagar`: saldo total pendiente de la factura.
- `Estado`: estado estándar de la factura.
- `Cuota pendiente`: próxima cuota determinada por Odoo.
- `Cuota vencida`: esa cuota ya superó su fecha de pago.
- `Acción`: acción de pago disponible.

Los cálculos contables continúan siendo estándar de Odoo.

---

## 12. AWS S3

AWS S3 es parte crítica de la arquitectura.

Se usa para:

- documentos de proveedor;
- propuestas;
- Actas;
- firmas;
- evidencias documentales relacionadas.

Las credenciales pueden gestionarse cifradas desde Odoo y la master key debe
permanecer fuera de PostgreSQL.

La documentación AWS NO se resume ni sustituye aquí. La fuente detallada es:

```text
docs/02_aws_s3/
```

Especialmente:

- `documentacion_tecnica_aws_s3_cun_erp_provider_management_20260929.docx`
- `documentacion_tecnica_aws_s3_cun_erp_provider_management_20260929.md`
- `CONFIGURACION_SEGURA_AWS_S3_DESDE_ODOO.md`
- `CONFIGURACION_CREDENCIALES_AWS_S3.md`
- `INTEGRACION_AWS_S3_DIRECTA.md`

---

## 13. Seguridad y roles

Roles relevantes:

- Aprobador de proveedores.
- Cotizador CUN.
- Validador de adjudicación CUN.
- Firmante de Actas CUN.
- Gestor integral CUN.
- Administrador AWS S3 CUN.
- roles estándar de Compras/Contabilidad según la operación.

El Portal no recibe permisos generales sobre modelos internos como
`approval.request`. Las operaciones Portal sensibles validan pertenencia,
proveedor y documento desde servidor.

---

## 14. Despliegue y actualización

Ruta local habitual:

```text
D:\ODOOENTREPITE19\server\cun_addons\cun_erp_provider_management
```

Para una actualización con cambios Python/XML/assets:

```text
1. Detener Odoo.
2. Reemplazar el addon completo.
3. Iniciar Odoo.
4. Actualizar cun_erp_provider_management.
5. Limpiar/recargar assets del navegador si hubo cambios Portal.
6. Ejecutar validación manual del flujo afectado.
```

No modificar Odoo core.

---

## 15. Organización de la documentación

```text
docs/
├─ README.md
├─ 01_actual/
├─ 02_aws_s3/
├─ 03_estandares/
├─ 04_operacion/
├─ evidencias/
└─ historico/
```

Regla:

- `01_actual`: lo vigente.
- `02_aws_s3`: documentación crítica AWS.
- `03_estandares`: nomenclatura y estándar documental.
- `04_operacion`: migración, SQL y scripts operativos.
- `evidencias`: capturas y pruebas.
- `historico`: información útil para auditoría, no fuente principal vigente.


---

## 16. Criterio de entrega Odoo.sh

Desde v176, el criterio principal es instalación limpia en Odoo.sh.

Cada entrega debe evitar depender de XMLID históricos, vistas antiguas o addons
opcionales no declarados. El auditor estático se ejecuta con:

```text
D:\ODOOENTREPITE19\python\python.exe D:\ODOOENTREPITE19\server\cun_addons\cun_erp_provider_management\tools\validate_docs_structure.py
```


---

## 17. Ajustes funcionales v177

- Se retira el catálogo de Código presupuestal CUN: Vicerrectorías, Áreas,
  Proyectos, Grupos y Códigos presupuestales.
- En las líneas CPE se eliminan Fondo, Función, Rubro, Secuencia y Código
  presupuestal. Se conservan Presupuesto aprobado incluido IVA y Centro de costo.
- Sectores económicos pueden crearse y editarse desde Configuración.
- Categorías de proveedor distinguen claramente Categoría y Subcategoría.
- IVA de propuestas CUN usa un grupo/etiqueta independiente por porcentaje para
  que los totales de la OC presenten cada impuesto correctamente.
- El Contrato de compra permanece técnicamente disponible, pero está oculto del flujo operativo vigente.
- Acta Inicial puede seleccionarse directamente y ya no requiere Contrato confirmado.
- Crear factura exige: OC confirmada, OC enviada al proveedor y Actas seleccionadas
  completamente firmadas. Si la Orden contiene **bienes**, primero debe completar
  la recepción nativa de Inventario; si contiene solo **servicios**, no se exige
  `stock.picking` y se respeta la política estándar de facturación de Odoo.
- La Justificación de la Requisición muestra una alerta visible en borrador.


---

## 18. Fuente de proveedores en cotización — v178

El maestro operativo de proveedores es el estándar de Odoo (`res.partner`).

```text
Proveedor existente
→ se selecciona directamente del maestro nativo de Odoo
→ res.partner con supplier_rank > 0

Proveedor nuevo
→ se utiliza solo cuando todavía no existe como proveedor en Odoo
→ participa como candidato externo
→ si resulta ganador, pasa por registro/aprobación CUN
→ al aprobarse queda creado/vinculado como proveedor nativo de Odoo
```

El Gestor de Proveedores CUN no constituye un catálogo paralelo para seleccionar
proveedores existentes. Su función es gestionar altas, documentación,
aprobación y cambios de proveedores nuevos.

Si un NIT ingresado como Proveedor nuevo ya existe como proveedor nativo, el
sistema exige utilizarlo como Proveedor existente para evitar duplicados.


---

## 19. Portal y proveedor nativo — v179

Se separan dos conceptos:

```text
Proveedor operativo
= res.partner activo con supplier_rank > 0

Proveedor CUN aprobado
= proveedor operativo que además tiene expediente CUN aprobado
```

El primero es suficiente para participar en compras, cotizaciones, adjudicación
y RFQ/OC.

Si ese proveedor nativo tiene un usuario del grupo Portal, se presenta el
Portal de Proveedores CUN en lugar del Portal genérico.

No se crea automáticamente un usuario Portal a todos los proveedores nativos.
El acceso Portal sigue siendo una credencial separada:

- proveedor sin usuario Portal: puede ser usado en compras y recibir enlaces
  seguros de cotización;
- proveedor con usuario Portal: accede al Portal de Proveedores CUN;
- proveedor nuevo aprobado por el Gestor CUN: se crea/vincula como proveedor
  nativo y se mantiene el aprovisionamiento de acceso Portal existente.

Para proveedores nativos que no tienen un expediente CUN histórico, el Portal
permite operación (cotizaciones, órdenes, Actas, facturas y datos básicos), pero
las Solicitudes de cambio de categorías/tributaria/bancaria/documentos quedan
deshabilitadas hasta existir un expediente CUN aprobado.


---

## 20. Cotización asistida por PDF del proveedor — v180

El formulario de cotización se mantiene como fuente estructurada y oficial.

El proveedor puede adjuntar opcionalmente su propio PDF comercial para:

- conservar el documento original como evidencia;
- visualizarlo posteriormente;
- intentar precargar precio unitario, IVA y algunas condiciones identificables;
- reducir digitación manual.

Separación obligatoria:

```text
PDF original del proveedor
→ soporte / evidencia / ayuda de precarga
→ NO entra al Comparador Cotizador
→ NO usa proposal_storage_key
→ NO sustituye el PDF oficial CUN

Formulario estructurado revisado y enviado
→ fuente oficial
→ genera PDF oficial CUN
→ alimenta Comparador Cotizador / adjudicación
```

La precarga es de mejor esfuerzo y siempre requiere revisión del proveedor.

También se reorganizó visualmente el formulario en cinco pasos:

1. Condiciones solicitadas por la CUN.
2. PDF original opcional.
3. Detalle económico.
4. Condiciones comerciales.
5. Revisión y envío.


---

## 21. Condiciones comerciales opcionales — v181

Las condiciones comerciales del formulario del proveedor son opcionales por
defecto porque no todas las compras requieren garantía, centro de servicio,
transporte, mantenimiento u otras condiciones adicionales.

Reglas vigentes:

- Precio unitario por ítem: obligatorio.
- IVA: admite 0 a 100.
- Validez de oferta: opcional, excepto cuando la CUN define una validez mínima.
- Garantía: opcional, excepto cuando la CUN define una garantía mínima.
- Forma de pago: opcional.
- Plazo de entrega: opcional.
- Transporte/cargue/descargue: opcional.
- Tipo y cobertura de garantía: opcionales.
- Centro de servicio: opcional.
- Mantenimiento preventivo: opcional.
- Distribuidor autorizado: opcional.
- Si se selecciona Tipo de garantía = Otra, debe indicarse cuál.

Se retiró del Portal la explicación técnica sobre el uso interno del PDF del
proveedor. El documento continúa almacenándose de forma separada y no cambia la
arquitectura del Comparador Cotizador.


---

## 22. Condiciones comerciales y UX — v182

Todas las condiciones comerciales ofrecidas por el proveedor son opcionales.
Los valores de validez y garantía configurados por Compras son referencias CUN
y no bloquean el envío.

Solo existe una dependencia:

```text
Tipo de garantía = Otra
→ se abre un modal
→ el proveedor describe cuál es
```

Los cinco bloques principales de la cotización pueden contraerse y expandirse.


---

## 23. PDF modal, facturas y comparador — v183

- PDF oficial CUN y PDF original del proveedor se visualizan en modal para
  mantener al usuario dentro del flujo.
- En Portal/external quotation los PDF se abren en un visor modal embebido.
- En backend ambos PDF usan el visor interno CUN en modal.
- Portal de facturas diferencia visualmente `Pago parcial` cuando Odoo reporta
  `payment_state = partial`.
- La columna opcional de account_payment se rotula `Próxima cuota`; si está
  vencida se indica `Vencida`. Las columnas opcionales sin contenido se ocultan.
- El Comparador incorpora plazo de entrega, validez, forma de pago, garantía y
  transporte, además de datos nativos del proveedor en Odoo: tipo de proveedor,
  NIT, ubicación, número de OC previas y fecha de última OC.
- Para propuestas estructuradas no se presenta la confianza como extracción PDF;
  se identifica como `Dato estructurado`. Para propuestas históricas se conserva
  la confianza real de extracción.


---

## 24. Hotfix comparador — v184

El resumen comercial y el contexto nativo de Odoo ya no utilizan un modelo
Transient auxiliar.

Motivo: la v183 añadió ACL para
`cun.requisition.price.comparison.provider.line` y una instalación/upgrade podía
fallar si ese modelo temporal no estaba sincronizado todavía en `ir.model`.

El comparador conserva la misma información directamente dentro de
`comparison_html`:

- entrega;
- validez;
- forma de pago;
- transporte;
- garantía;
- tipo de proveedor;
- NIT/documento;
- ubicación Odoo;
- número de OC previas;
- fecha de última OC.

No cambia la adjudicación ni la selección del ganador.


---

## 25. Ajustes visuales v185

### Portal de facturas

`Estado` y `Próxima cuota` son columnas independientes. Cuando Odoo genera
celdas de cuotas sin encabezado, el frontend crea el encabezado visual faltante.

Ejemplo:

```text
Saldo por pagar | Estado          | Próxima cuota
$ 41.073,73     | En espera pago  | $ 10.268,43
                                  | Vencida
```

### Comparador Cotizador

Se corrige una mezcla de `str` y `markupsafe.Markup` que escapaba literalmente
una fila HTML de `Contexto nativo de Odoo`.

### Lista de Requisiciones

El estado `Requiere mi acción` ya no pinta toda la fila de rojo. Los colores se
usan únicamente en badges de estado para mantener legibilidad.


---

## 26. Tabla de facturas estable — v186

La estructura de la tabla ya no se deduce con JavaScript.

QWeb define explícitamente:

1. Factura #
2. Fecha de factura
3. Fecha de vencimiento
4. Saldo por pagar
5. Estado
6. Próxima cuota
7. Acción, únicamente cuando corresponda al flujo nativo de pago.

`Pago parcial` se obtiene de `invoice.payment_state == 'partial'`.

`Próxima cuota` usa `invoice_data` de Odoo. El módulo no recalcula cuotas ni
modifica pagos.


---

## 27. Gestión de proveedor nativo, Actas y reapertura selectiva — v187

- El snapshot JSON técnico del contacto se presenta formateado y legible.
- Un proveedor nativo sin expediente CUN puede crear/vincular un expediente base de gestión sin crear otro `res.partner`.
- Desde Portal, el expediente base se crea de forma diferida al iniciar la primera solicitud de cambio.
- La pestaña Actas funciona también con cero registros y no depende de un expediente de proveedor.
- El visor PDF suspende visualmente el modal anterior y lo restaura al cerrar el PDF.
- Reabrir recepción/adjudicación exige seleccionar explícitamente qué proveedores pueden volver a cotizar.
- Los proveedores no seleccionados conservan su propuesta y quedan cerrados para nuevas versiones durante esa reapertura.

---

## 28. Reapertura selectiva de cotizaciones

La reapertura de recepción permite escoger explícitamente qué invitaciones de
proveedor vuelven a quedar habilitadas. El `Many2many` usa una tabla de relación
técnica corta (`cun_req_reopen_vendor_rel`) para respetar el límite de nombres
de PostgreSQL.

Los proveedores no seleccionados conservan su propuesta y permanecen cerrados
durante la reapertura.

---

## 29. Preparación de adjudicación

La sección de preparación de adjudicación usa estas reglas finales:

- la Justificación de selección muestra una advertencia visual cuando está vacía;
- la advertencia no sustituye la validación funcional existente;
- al seleccionar manualmente el Proveedor propuesto se precargan los datos
  económicos de su propuesta igual que desde Comparación de precios;
- los `onchange` resuelven la Requisición y sus líneas mediante `_origin` cuando
  Odoo trabaja con registros virtuales `NewId`, evitando falsos mensajes de
  “El proveedor propuesto no pertenece a esta Requisición”;
- si una propuesta no tiene un valor económico utilizable, no se inventa el
  dato: queda pendiente de completar.

---

## 30. PDF de Actas y codificación

Los reportes de Actas CUN fuerzan UTF-8 al invocar `wkhtmltopdf` mediante contexto
específico del reporte CUN. Esto evita errores de mojibake como:

```text
IdentificaciÃ³n
VersiÃ³n
CORPORACIÃ“N
$Â 625.000,00
```

y debe producir correctamente:

```text
Identificación
Versión
CORPORACIÓN
$ 625.000,00
```

La corrección se limita a los reportes CUN y no modifica el core de Odoo ni los
reportes estándar. Los documentos ya cerrados con todas sus firmas no se
sobrescriben silenciosamente.

---

## 31. Política documental vigente

La carpeta activa debe permanecer limpia:

```text
docs/
├─ README.md
├─ 01_actual/
├─ 02_aws_s3/
├─ 03_estandares/
├─ 04_operacion/
├─ evidencias/
└─ historico/
```

Reglas obligatorias para nuevas versiones:

1. No crear `ACTUALIZACION_Vxxx.md`, `HOTFIX_Vxxx.md`, Word legacy, SQL, scripts
   ni ejemplos directamente en la raíz de `docs/`.
2. `01_actual/` contiene **un solo documento vigente** y se reemplaza al
   consolidar una nueva entrega.
3. AWS permanece en `02_aws_s3/`; estándares en `03_estandares/`; operación en
   `04_operacion/`.
4. El histórico se conserva únicamente dentro de `historico/` por trazabilidad,
   nunca mezclado con la documentación vigente.
5. Git conserva el historial de cambios; no se requieren copias repetidas del
   mismo documento en la raíz.
6. `tools/validate_docs_structure.py` valida también esta estructura y debe fallar
   si reaparece documentación antigua o duplicada en la raíz.


### Limpieza de residuos documentales al reemplazar una versión

Si el addon se actualiza extrayendo un ZIP sobre la carpeta existente, los archivos obsoletos no presentes en el ZIP pueden permanecer físicamente en Windows. Antes de validar, ejecutar:

```powershell
D:\ODOOENTREPITE19\python\python.exe D:\ODOOENTREPITE19\server\cun_addons\cun_erp_provider_management\tools\cleanup_docs_structure.py
```

El limpiador mueve residuos de la raíz de `docs/` a `docs/historico/legacy_root_cleanup/`; no elimina documentación.

## Control documental de actualización sobre Windows

Desde `19.0.8.19.60`, `tools/cleanup_docs_structure.py` consolida tanto la raíz de
`docs/` como `docs/01_actual/`. Esto cubre el caso en que una extracción de ZIP
sobre una instalación existente deja documentos vigentes de versiones anteriores.
El proceso no elimina documentación: mueve los sobrantes a `docs/historico/` y
conserva exactamente un documento vigente en `01_actual/`.

---

## 32. Flujo operativo OC CUN — revisión 19.0.8.19.61

El flujo posterior a la adjudicación queda explícitamente separado en cinco hitos:

```text
Confirmar OC -> 1. Enviar OC -> 2. Actas -> 3. Recepción -> 4. Facturación
```

Reglas vigentes:

1. En la lista **Compras -> Requisiciones de compras** se muestra la columna
   **Etapa OC**, independiente del estado general de Compras, para distinguir
   `Confirmar OC`, `1. Enviar OC`, `2. Actas`, `3. Recepción`, `4. Facturación`,
   `Completado` o `Cancelada`.
2. En una OC CUN, el botón de confirmación se presenta como
   **Confirmar OC y revisar envío**. Al confirmar correctamente, Odoo abre de
   inmediato el mismo asistente protegido de revisión utilizado por
   **Enviar OC CUN**. La confirmación no envía correo por sí sola: el usuario
   revisa destinatario, mensaje, productos, IVA/impuestos y totales y finalmente
   pulsa **Enviar Orden de compra**.
3. El asistente distingue visualmente **IVA / Impuestos** y muestra un resumen
   del tributo efectivo aplicado. El PDF estándar de la OC CUN deja de depender
   de un `tax_label` histórico y presenta el porcentaje efectivo configurado en
   `account.tax`; por ejemplo, un impuesto con monto 20 % se imprime como
   **IVA 20%** aunque un `invoice_label` antiguo aún diga 19 %.
4. La página de firma CUN precarga nombre, documento y cargo desde el usuario
   autenticado y su empleado relacionado. Si la ficha principal no pertenece a
   la misma compañía, se usa como respaldo otra ficha del mismo usuario y,
   finalmente, los datos disponibles en `res.partner`.
5. Al completar la firma CUN de un Acta, el sistema intenta enviarla
   automáticamente al proveedor para firma Portal. Si el correo falla, la firma
   CUN se conserva y los botones manuales de envío quedan disponibles como
   reintento; no se obliga a firmar nuevamente.
6. Las actividades CUN se crean y cierran automáticamente para los hitos de
   envío de OC, firma CUN, espera de firma del proveedor, recepción y
   facturación. Se identifican con `mail.activity.cun_flow_code` para no cerrar
   actividades manuales ajenas al flujo.
7. El botón nativo de **Recepción** de Odoo se conserva. Para una OC CUN solo se
   habilita cuando la OC ya fue enviada y todas las Actas requeridas están
   firmadas por ambas partes. Si Odoo no generó un picking de entrada para el
   producto/servicio, la visibilidad sigue respetando la regla estándar de Odoo
   `incoming_picking_count`.



---

## 33. Recepción y facturación según tipo de producto — revisión 19.0.8.19.67

La regla vigente es conservar la semántica estándar de Odoo y limitar la
personalización CUN a ordenar las compuertas del proceso.

### Bienes

```text
Confirmar OC -> Enviar OC -> Actas -> Recepción nativa -> Facturación
```

- Odoo `purchase_stock` crea y administra el `stock.picking`.
- El botón nativo **Recibir** aparece únicamente cuando Odoo realmente tiene una
  recepción (`incoming_picking_count > 0`).
- CUN no crea pickings faltantes ni fuerza Inventario sobre líneas que no lo usan.
- Las recepciones parciales, backorders y validaciones siguen siendo 100 % nativas.
- La facturación CUN se habilita después de completar la recepción de los bienes.

### Servicios

```text
Confirmar OC -> Enviar OC -> Actas -> Facturación
```

- Un servicio no debe generar una Recepción de Inventario.
- En Odoo 19, al seleccionar tipo **Servicio**, la política de compra estándar se
  calcula como **Sobre cantidades pedidas** (`purchase_method = 'purchase'`), por
  lo que la Orden puede quedar `to invoice` sin pasar por `stock.picking`.
- El módulo CUN ya no exige `qty_received` para facturar una Orden compuesta solo
  por servicios.
- Si un producto fue configurado manualmente con una política distinta, Odoo
  conserva su propio cálculo de `invoice_status`; CUN no cambia esa configuración.

### Protección de la Orden de compra

La recepción/facturación nativa es independiente del bloqueo comercial de la OC.
En Órdenes provenientes de Requisición CUN siguen protegidos, en vista y backend:

- producto;
- descripción;
- cantidad adjudicada;
- unidad de medida;
- precio unitario;
- impuestos/IVA;
- descuento;
- creación y eliminación de líneas.

Los movimientos de Inventario y las facturas estándar de Odoo no se bloquean por
esta protección.

La regla de diseño queda así: **CUN controla cuándo puede continuar el proceso;
Odoo decide cómo se recibe y cuándo existen cantidades facturables según el tipo
de producto y su política estándar.**


## Ajustes v19.0.8.19.67 — comparador, impuestos, firma Portal y servicios

- El **PDF oficial** y el **PDF del proveedor** se abren desde el comparador en una pestaña/ventana independiente; el modal de Comparación de precios permanece abierto y no pierde la selección ni las correcciones en curso.
- El asistente **Enviar Orden de compra CUN** muestra el total tributario como **IVA / Impuestos aplicados**, incluyendo el valor y las etiquetas efectivas de los impuestos (por ejemplo `IVA 19%`).
- La firma Portal del proveedor se endurece para que fallos no críticos de chatter/actividades no conviertan una firma válida en un error HTTP 500. El portal obtiene las Actas mediante un helper seguro que revalida que la Orden pertenece al proveedor autenticado.
- Para **servicios**, las Actas firmadas por ambas partes constituyen la aceptación CUN. Si el servicio está configurado en Odoo para facturar sobre cantidades recibidas y su recepción es manual, se actualiza la cantidad recibida de la línea de servicio hasta la cantidad pedida. Esto habilita la **facturación estándar de Odoo** sin crear `stock.picking` ni modificar el maestro del producto.
- Para **bienes**, no cambia el flujo: se mantiene **Recepción nativa de Inventario (`stock.picking`) → Facturación**.
- Las líneas comerciales de la OC CUN continúan protegidas frente a altas, bajas o cambios de producto, cantidad adjudicada, precio, unidad, IVA/impuestos y descuento.

## Corrección portal firma proveedor v19.0.8.19.69

- La firma del proveedor redirige a **Mi proveedor > Actas** después de completarse.
- Se retiró la herencia CUN sobre `purchase.portal_my_purchase_order`; el detalle `/my/purchase/<id>` vuelve a ser completamente nativo de Odoo.
- Las Actas continúan disponibles en la pestaña **Actas** del Portal proveedor, con acciones de visualizar, descargar y firmar.
- Objetivo: desacoplar la firma legal de la renderización de la página nativa de la OC y eliminar el HTTP 500 posterior a la firma.



### Validación documental de onboarding (19.0.8.19.82)

- El paso **Documentos** deja de considerar suficiente que un archivo tenga extensión/cabecera PDF. Cada archivo debe superar una validación documental automática antes de permitir la finalización del registro.
- Se incorpora `CunProviderDocumentValidator`, reutilizado tanto por el registro público como por la carga interna de documentos.
- La extracción de contenido intenta primero `PyPDF2/pypdf` para PDF digitales. Si el archivo es un escaneo de una sola página y no contiene texto suficiente, se intenta OCR con **Amazon Textract `DetectDocumentText`** usando la misma identidad AWS configurada para S3. Para ese fallback, IAM debe permitir `textract:DetectDocumentText`.
- **RUT / documento tributario:** se reconocen señales DIAN, se verifica que el NIT/DV corresponda a la solicitud, se contrasta la razón social y se diferencia un RUT actual de uno antiguo/observado. El servicio también contempla documentos tributarios extranjeros cuando el país de la solicitud sea distinto de Colombia.
- **Documento de identidad:** se comprueba que el PDF tenga señales de un documento oficial. Para persona natural se compara además número y nombre con la solicitud. Para persona jurídica, el formulario actual no captura todavía la identidad del representante legal, por lo que esa correspondencia permanece como control humano de CUN.
- **Referencia/certificación bancaria:** se contrasta entidad bancaria, cuenta (o terminación visible), titular, tipo de cuenta y fecha de expedición contra los datos del registro. Se conserva la regla de máximo 30 días.
- Los resultados posibles son **Validado documentalmente**, **Observado** o **Rechazado**. Solo `valid` habilita el botón de continuar/finalizar. Un documento observado puede conservarse temporalmente para que el usuario vea el motivo y lo reemplace; un documento rechazado no se carga como sustituto válido.
- La validación automática es de **forma y coherencia**. No se presenta como autenticidad legal absoluta cuando no existe consulta directa al emisor/autoridad. Para el RUT actual, la verificación QR/MUISCA continúa siendo una revisión externa/humana hasta implementar una integración oficial específica.
- En PostgreSQL solo se guardan señales derivadas de validación (estado, clase, motor, resumen y métricas); no se persiste el texto OCR completo.

## Registro público de proveedores — ajustes v19.0.8.19.77

- Bancos Portal Financiero se administran sobre `res.bank`, con creación, edición y activación/desactivación.
- Los bancos históricos 1–9 se vinculan/mantienen activos sin duplicar bancos estándar de Odoo.
- El selector de sector económico muestra las actividades del sector.
- Los botones Siguiente permanecen deshabilitados hasta completar los campos obligatorios.
- La información tributaria no se precarga; el proveedor debe seleccionar cada respuesta.
- Los PDF públicos se validan técnicamente (cabecera, tamaño, cierre EOF y SHA-256) antes de S3.
- La Razón social se muestra antes del envío y en la confirmación final.

### Ajuste visual selector Sector económico (19.0.8.19.79)

El selector público de Sector económico muestra únicamente el nombre del sector (primario, secundario, terciario o cuaternario). La descripción/actividades del sector se presentan como tooltip al pasar el cursor, sin concatenarlas dentro de la opción ni dejar texto fijo debajo del campo.


### Confirmación final con razón social integrada (19.0.8.19.82)

- La pantalla pública de **Proceso en validación** deja de mostrar la razón social en un bloque visual independiente.
- La razón social se incorpora directamente al texto de confirmación junto con el consecutivo `CUN-PROV`, para que el mensaje sea más natural y compacto.
- No se modifica la lógica de registro, aprobación ni creación de proveedor.


### Agente IA Documental obligatorio (19.0.8.19.82)

La validación de RUT/documento tributario, identidad y certificación bancaria incorpora una etapa obligatoria de Agente IA. El pipeline es: extracción de texto/OCR -> reglas determinísticas CUN -> Agente IA con salida JSON estructurada -> combinación conservadora de resultados. Un documento solo puede quedar `valid` cuando el agente se ejecutó correctamente y tanto las reglas duras como la decisión IA permiten continuar. Un rechazo de regla dura nunca puede ser relajado por la IA.

La configuración se administra en Proveedores CUN > Configuración > Agente IA Documental CUN. La API key se cifra con `CUN_CREDENTIALS_MASTER_KEY`, no se almacena en texto plano y el request al proveedor IA se envía con `store=false`. Se registra para auditoría proveedor, modelo, decisión, confianza y response ID, pero no se persiste el texto OCR completo.

Si el agente no está configurado o no está disponible, el documento queda `observed` (o mantiene `rejected` si una regla dura ya lo rechazó) y el registro no puede finalizar hasta completar la validación IA.


### Proveedores IA Gemini/OpenAI (19.0.8.19.83)

El Agente IA Documental CUN soporta dos transportes independientes: **Google Gemini** y **OpenAI**. Gemini es el proveedor predeterminado para nuevas instalaciones (`gemini-2.5-flash`, `https://generativelanguage.googleapis.com/v1beta`) y usa el endpoint nativo `models/{modelo}:generateContent`; OpenAI conserva el endpoint `responses`. Cambiar el proveedor desde la interfaz ajusta URL/modelo sugeridos y cada transporte construye su propio payload.

La configuración funcional del agente permanece dentro de `cun_erp_provider_management`; no existe dependencia obligatoria con `cun_erp_documentation`. Para reutilizar una credencial Gemini en Odoo.sh se resuelven, en orden, `CUN_PROVIDER_GEMINI_API_KEY`, `CUN_DOC_GEMINI_API_KEY`, `GEMINI_API_KEY`, `GOOGLE_API_KEY` y finalmente la credencial cifrada propia del módulo. Para OpenAI se usan `CUN_PROVIDER_OPENAI_API_KEY`, `OPENAI_API_KEY` y la credencial cifrada.

Durante el upgrade, si una configuración v182 quedó marcada como OpenAI pero contiene una URL/modelo Gemini, la migración v183 cambia únicamente el protocolo a Gemini y conserva la credencial configurada. La trazabilidad documental registra el proveedor real (`gemini`/`openai`) junto con modelo, decisión y confianza.


## Simplificación de roles operativos CUN — 19.0.8.20.137

### Roles visibles objetivo

| Selector visible | Función | Alcance |
| --- | --- | --- |
| Gestión operativa de compras CUN → Responsable de compras CUN | Cotizar, validar adjudicaciones y firmar actas CUN | Después de la aprobación de requisición, con responsables y controles de fase existentes |
| Gestión de proveedores CUN → Aprobador de proveedores | Aprobar altas y actualizaciones | Proveedores; no implica el rol operativo |
| Contabilidad CUN → Responsable contable | Facturación y controles contables | Separado del circuito operativo |
| Integraciones AWS CUN → Administrador AWS S3 | Credenciales, S3 y ajustes de integración | Restringido; no incluido en compras |
| Operación integral CUN → Gestor integral CUN | Excepción supervisora explícita | Nunca por ser administrador de Odoo |

Los roles antiguos «Cotizador CUN», «Validador de adjudicación CUN» y «Firmante de Actas CUN» permanecen como **grupos técnicos** porque sus referencias están utilizadas por ACL, reglas de registro, dominios de usuarios asignables, firmas y actividades. Se les retira `privilege_id` para no ofrecer tres selectores separados. El nuevo rol los hereda con `implied_ids`.

**Odoo 19:** `res.users.group_ids` representa asignaciones explícitas; `res.users.all_group_ids` representa también grupos heredados. Se adaptaron la asignación automática de cotizadores, la selección y comprobación de validadores y el reparto de actividades a esta segunda propiedad. De otro modo, un usuario con el nuevo rol no aparecería como cotizador/validador elegible.

**No se cambian los aprobadores de requisición** (jefe inmediato, vicerrector y aprobadores técnicos). Los campos `cun_quoting_user_id` y `cun_adjudication_validator_user_id` conservan su función para delimitar quién puede ejecutar cada acción. La firma CUN conserva sus validaciones existentes. La recepción física requiere permisos nativos de Inventario; la contabilización requiere permisos nativos de Contabilidad y roles CUN correspondientes.

### Implantación / QA

1. Actualizar en copia local de la base y verificar que el nuevo selector sea visible.
2. Dar **solo** a usuarios de compras designados el rol `Responsable de compras CUN`; comprobar que el administrador sin rol integral y el solicitante normal siguen sin poder actuar como Gestor integral.
3. No promover automáticamente usuarios que tenían solamente Cotizador, Validador o Firmante. Las asignaciones anteriores conservan sus permisos hasta que un administrador las revise; migrarlas por usuario después de verificar funciones.
4. Validar un recorrido real: requisición con aprobadores → asignación Round-Robin → cotizaciones → adjudicación validada por usuario asignado → OC → firma de acta con autorización → facturación por Contabilidad.
5. Verificar con un usuario nuevo sin rol operativo: no aparece en selecciones de cotizador ni validador.
6. Verificar que los controles de S3, proveedores, inventario y contabilidad siguen separados.

No hay migración de `res.users` automática ni eliminación de grupos históricos; la asignación final se hace explícitamente desde Usuarios. Los tests estáticos no sustituyen el QA sobre Odoo.sh o localhost.
