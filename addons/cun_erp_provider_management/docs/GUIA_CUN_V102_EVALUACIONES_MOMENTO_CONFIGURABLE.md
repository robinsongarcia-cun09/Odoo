# CUN Provider Management — v19.0.8.20.102
## Encuestas de proveedores: momentos configurables y evaluadores independientes

**Base:** v19.0.8.20.101. **Entorno previsto:** Odoo 19 Enterprise local y, tras pruebas, Odoo.sh.

### Qué cambia

1. Cada plantilla conserva su **fase** (Inicial Compras, Final Área Solicitante, Final Compras), su peso y sus preguntas, pero permite configurar **Momento de activación**.
2. Se ofrecen los momentos: al confirmar OC, al firmar recibido, al contabilizar factura del proveedor, al completar OC o activación manual desde la OC. La opción *Según la etapa* reproduce los momentos anteriores.
3. Se dispone de **Evaluador predeterminado** en cada plantilla y de tres responsables configurables por OC: Inicial, Área Solicitante y Cierre. Se permite que sean personas distintas de quien confirma, recibe o contabiliza. Se exige una cuenta de usuario **interno activo**, pero no pertenencia al rol de Compras para responder.
4. Al ocurrir el momento, se crea la evaluación *pendiente* con copia de las preguntas y pesos. La interfaz interna revisa periódicamente las evaluaciones de la persona conectada y abre automáticamente un **modal de respuesta**. Si el evaluador no está conectado, se abre cuando vuelva a usar Odoo. Si cierra el modal sin finalizar, reaparece; la encuesta no se marca finalizada ni entra al historial hasta responderla.
5. **No se generan correos ni actividades por estas evaluaciones**, ni mensajes automáticos en chatter. La auditoría está en `responsible_id`, `triggered_at`, `submitted_at`, `submitted_by`, respuestas y puntaje.
6. Cambiar preguntas, pesos o momento no altera evaluaciones ya creadas ni los momentos congelados de OC anteriores.
7. Si falta una plantilla válida, un evaluador activo o pesos correctamente sumados, la OC mostrará un aviso de activación en su pestaña **Evaluaciones CUN**, sin bloquear Inventario nativo ni contabilidad.

### Ruta de configuración

**Compras → Configuración → Configuraciones CUN → Encuestas de evaluación CUN**. Abra cada plantilla y configure *Momento de activación* y *Evaluador predeterminado*.

**Compras → Órdenes de compra → OC CUN → Evaluaciones CUN**. Configure, si es necesario, evaluadores específicos de esa OC. Puede reasignar encuestas pendientes; no se permite reasignar una finalizada.

**Compras → Reportes → Evaluaciones** conserva los tres submenús existentes.

### Momentos y acciones

| Momento configurable | Evento verificado | Evaluación que se activa |
|---|---|---|
| Confirmar OC | OC CUN pasa a compra | La(s) plantilla(s) con este momento |
| Recibido firmado | Recepción nativa CUN firmada o servicio recibido firmado | La(s) plantilla(s) con este momento (una sola evaluación por fase y OC) |
| Contabilizar factura | Factura de proveedor publicada, vinculada a líneas de esa OC | La(s) plantilla(s) con este momento |
| Completar OC | OC CUN pasa a estado Completado | La(s) plantilla(s) con este momento |
| Manual | Botón Abrir evaluaciones en una OC CUN | La(s) plantilla(s) con este momento |

Los **tres pesos de consolidación (20/50/30)** y el cálculo de *No aplica* permanecen intactos. La pregunta de cruce de precios con factura contabilizada requiere disponer de esa factura. Si se adelanta el momento de esa encuesta, la pregunta no podrá finalizarse hasta existir la evidencia contable; recomendamos activarla tras contabilización.

### Comportamiento cuando quien ejecuta ≠ quien evalúa

Ejemplo con tres usuarios: A confirma la OC, B firma la recepción, C es evaluador asignado. La operación ejecutada por A/B sigue su curso. Al evento definido se activa la evaluación a nombre de C. Si C tiene Odoo abierto, el modal aparece durante su sesión; si no, aparece al volver a ingresar. A y B no pueden responder haciéndose pasar por C. Este es un control **por identidad**, no por rol de Compras.

### Alcance y limitación importante

- El modal se vuelve a mostrar a su evaluador mientras esté pendiente, y **Finalizar evaluación** exige todas las respuestas válidas.
- **No se detienen transaccionalmente las acciones nativas de un tercero** (por ejemplo, el almacén no queda bloqueado cuando la evaluación le corresponde al área solicitante). Si se requiere bloquear un *paso administrativo posterior*, debe definirse cuál: no se puede obligar a un usuario desconectado a firmar en el instante del evento sin bloquear a la persona equivocada.
- No se implementa un portal público para evaluar; el responsable debe tener una cuenta interna de Odoo. No necesita rol de Compras.
- No se generan tareas programadas, actividades o correos automáticos para invitar al evaluador.

### Pruebas funcionales recomendadas

1. Haga respaldo de base y addon. Actualice en `entrepite19_pruebas` y reinicie Odoo. Cargue assets nuevos (`Ctrl + F5`).
2. Configure tres evaluadores internos **distintos** en una OC CUN nueva, incluyendo uno que no pertenezca al grupo de Compras.
3. Mantenga etapa Inicial en **Confirmar OC**. Confirme como otro usuario. En la sesión del evaluador inicial debe abrirse el modal.
4. Responda parcialmente y cierre el modal: la evaluación debe seguir pendiente y presentarse de nuevo. Finalícela con todas sus respuestas válidas y compruebe `submitted_by`.
5. Active la evaluación del Área al **Recibido firmado**. Registre una recepción de bienes firmada y luego otra parcial; confirme que se creó **una sola encuesta** del área, no una por cada recepción.
6. Repita con un recibido firmado de servicio y verifique que no cambió ni la firma ni las cantidades de servicio.
7. Cambie en una **OC nueva** la encuesta de cierre a **Factura contabilizada**, contabilice una factura CUN como usuario diferente y compruebe el modal del evaluador asignado.
8. Cambie una plantilla después de haber activado evaluaciones; las anteriores deben conservar su momento/preguntas.
9. Verifique que las operaciones de Inventario, actas, facturación CUN y S3 siguen funcionando; y que no se generó ningún correo/actividad por esta evaluación.
10. Si un evaluador está desconectado, debe encontrar la evaluación al volver a usar el cliente interno de Odoo. Compruebe que una cuenta sin rol de Compras pueda responder si es el usuario asignado.

### Validación técnica disponible

Se verificaron sintaxis Python/XML/JavaScript, existencia de archivos referidos por manifiesto, nombres de vistas y estructura del ZIP. **No se ha ejecutado una actualización funcional contra la instancia del usuario ni una prueba de sesiones multiusuario en el servidor**; esta guía especifica esos controles pendientes.
