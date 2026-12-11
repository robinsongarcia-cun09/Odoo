# Recepción parcial CUN — 19.0.1.7.2

## Operación
1. Solicitar, preparar y validar traslado como antes. En Almacén, pulsar **Continuar a recepción**.
2. El receptor (empleado individual o solicitante compartido) pulsa **Confirmar recepción**. Marcar decisión por cada serie. Para recepción presencial o no comparecencia, el gestor registra la decisión real con confirmación de testigo. El enlace externo individual presenta el mismo selector antes de firmar.
3. Si se recibe todo, firmar ambas partes como antes. Si no se recibe algo, indicar motivo y confirmar. Si se rechaza todo, la cancelación queda pendiente de regularización física.
4. Almacén pulsa **Preparar / ver retorno de no recibidos**, valida el picking nativo con las series exactas (origen físico de custodia, destino ubicación de origen de la entrega), y pulsa **Confirmar retorno de no recibidos**. Si no hubo traslado original, solo se exige verificación física en la ubicación original. No se genera un movimiento sin desplazamiento.
5. La asignación queda cancelada si no hay aceptados. Si hay aceptados, se habilitan ambas firmas; acta distingue recibidos y rechazados. Los rechazados regularizados en buen estado quedan disponibles. Los dañados permanecen bloqueados para revisión. El botón Solicitud posterior solo permite seleccionar bienes recibidos que sigan en custodia.

## Trazabilidad y seguridad
- Conservación de todas las líneas y de los movimientos originales. `receipt_status` en la línea: `accepted`, `reject_pending`, `rejected`. Las líneas pendientes siguen comprometiendo la serie; las regularizadas no.
- `receipt_decided`, `receipt_decided_at`, `receipt_decided_by`, `receipt_reason`, `receipt_revision` y picking de retorno en expediente. Firma de Almacén preliminar sustituida se conserva por separado con identidad y fecha. Los asistentes verifican identidad, acceso al expediente, estado, composición exacta, motivo y revisión bajo bloqueo de fila; los datos de recepción no se modifican por RPC directo. El token privado existente se valida al registrar la decisión y al firmar. Una firma de revisión antigua no se reutiliza. No se modifica evidencia definitiva en S3.
- Las decisiones no cambian stock. La regularización utiliza el mecanismo de transferencia interna existente para un subconjunto, verificando serie, cantidad, destino, reservas y propiedad antes de liberar. El panel y la selección de series comparten el mismo criterio. Se mantienen correo inmediato poscommit, reglas de compañía y ACL de Inventario.
- Compatibilidad: registros existentes conservan todas sus líneas como aceptadas por defecto. Si ya firmó el receptor, no se altera esa aceptación; tramitar devolución formal después del cierre. Si solo había firma preliminar de Almacén, una recepción parcial exige firma nueva. No se admite rechazo parcial de líneas históricas sin serie única por unidad. El cambio de custodia anterior sigue por devolución y entrega vinculada, no acta única directa.

## Casos para validar en Odoo
| Caso | Resultado esperado |
|---|---|
| 3 bienes, aceptar B y C y rechazar A | A sigue comprometido hasta el retorno, luego disponible; acta y custodia B/C solamente. |
| Rechazar todo tras validar traslado | Almacén valida retorno de todos; expediente Cancelado, sin acta de entrega firmada, series sanas disponibles. |
| Compartido en misma ubicación sin traslado | Confirmar retorno físico sin movimiento artificial; cancelar o continuar con aceptados. |
| Compartido con cambio de sede | Traslado de rechazo desde sede destino a origen; no se alteran otras series. |
| Rechazar por daño | Serie se muestra Reparación/daño, no disponible. |
| Almacén ya firmó acta preliminar | Al rechazar, conservar firma anterior, exigir nueva firma de los aceptados. |
| Firma externa individual | Selección por token; no firma mientras haya retorno pendiente; revisión actualizada. |
| Intentar regularizar sin validar picking o con serie distinta | Bloqueo, no liberar series. |
| Intentar devolver un rechazado | No aparece en selector; servidor rechaza inclusión manual. |
| Solicitante ajeno o sin permisos | Sin acceso a la decisión ni traslado. |
| Entrega anterior firmada | Sin cambios en PDF, firma ni registro. |

## Validación de entrega
Se comprobó sintaxis Python, XML bien formado, CSV y referencias de manifiesto; se ejecutaron pruebas JS independientes del panel. Se agregaron pruebas ORM con movimientos de prueba y mocks S3 para recepción parcial individual, total compartida sin traslado, daño y conservación de firma anterior; no se ejecutaron por falta de servidor Odoo 19 Enterprise. Probar en una copia de la base antes de producción. Los documentos Word anteriores se conservan; este anexo Markdown describe la versión actual.
