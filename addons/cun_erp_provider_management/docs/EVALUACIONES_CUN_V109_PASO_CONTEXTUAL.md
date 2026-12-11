# Evaluaciones CUN — corrección de apertura por paso (v19.0.8.20.109)

## Motivo
El servicio JS `cun_supplier_evaluation_popup` consultaba periódicamente las rutas del navegador. En P00087 mostraba «No fue posible abrir la evaluación automáticamente» aun existiendo una evaluación inicial pendiente para el usuario actual. Los avisos globales no eran un mecanismo fiable para controlar el paso de una OC.

## Nuevo flujo por acción
- No se carga el servicio JS de apertura periódica en el backend.
- La evaluación continúa vinculada solo a la OC de requisición CUN.
- Al invocar `action_cun_send_purchase_order`, si hay encuesta activada y pendiente para `send_order`, se devuelve directamente el asistente de respuesta a su evaluador asignado.
- El asistente responde y finaliza con una sola acción principal: `Guardar y finalizar`.
- Tras finalizar la evaluación de envío, se muestra **el asistente de envío de la OC**, sin ejecutar el envío de correo automáticamente.
- Si la encuesta se cierra con X, permanece pendiente y el mismo botón Enviar OC vuelve a abrirla. No se necesita impedir el cierre del modal: se impide el avance.
- `cun.purchase.order.send.wizard.action_send` comprueba nuevamente el requisito por servidor, incluso si se invoca el asistente directamente.
- Cuando la encuesta exigida por `create_bill` está pendiente, el botón Crear factura abre el mismo asistente. Tras finalizar, se regresa a la OC y se puede pulsar Crear factura. La factura no se crea automáticamente durante la transacción de evaluación, evitando que un error contable revierta el resultado recién guardado.
- Si el responsable asignado es distinto al usuario que intenta enviar o facturar, este último no puede responder en su nombre.
- El rol de Compras NO se exige para responder la encuesta; sí se conserva para las operaciones de envío de OC y facturación.
- La pestaña Evaluaciones CUN sigue disponible como acceso explícito a la encuesta pendiente.

## Interfaz
- Único aviso contextual en la OC mientras haya evaluaciones pendientes.
- Se eliminó el botón «Cerrar» de la vista de respuesta; cerrar mediante X no equivale a finalizar.
- La evaluación no se busca en otras apps; no se ejecuta `get_my_due_evaluation` desde un temporizador JS.

## No se modifican
- Preguntas, pesos 20/50/30, escala, categorías, comparador de ofertas.
- Firma de recibidos, inventario nativo, devoluciones, S3, contratos, actas.
- Órdenes sin requisición CUN.
- Correos/actividades: estas evaluaciones no los generan.

## Pruebas sugeridas
1. Abrir P00087 como el evaluador asignado y comprobar el aviso contextual de encuesta pendiente.
2. Pulsar Enviar OC CUN. Debe abrirse Diligenciar evaluación (no aviso global de JavaScript).
3. Cerrar con X. Verificar que sigue pendiente y el envío no ocurrió.
4. Pulsar otra vez Enviar OC CUN y contestar las tres preguntas. Pulsar Guardar y finalizar una sola vez.
5. Verificar que la evaluación pasa a Finalizada y aparece el asistente de envío. No se ha enviado ningún correo todavía.
6. Enviar OC desde ese asistente y comprobar las validaciones nativas y CUN.
7. Otro usuario distinto del evaluador pulsa Enviar OC. Debe indicar a quién corresponde terminarla, sin abrirle respuestas ajenas.
8. Repetir en OC con encuesta configurada para Create Bill: contestar y finalizar, luego crear factura desde OC.
9. OC nativa sin requisición: confirmar, recibir y facturar sin controles CUN adicionales.
10. Antes de probar: resolver otros errores de esquema de base de datos existentes en `entrepite19_pruebas`, si impiden operar Odoo.

## Instalación
Respalde base y addon. Reemplace la carpeta completa del módulo en el `addons_path` activo, reinicie Odoo, actualice solo `cun_erp_provider_management` e invalide assets (`Ctrl+F5`, si es necesario).

## Alcance de verificación
Compilación Python, parseo XML, estructura y rutas de código verificadas. Falta prueba de interfaz real en `localhost:1869` y con evaluadores distintos.
