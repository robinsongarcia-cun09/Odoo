# Evaluación de proveedores CUN por orden de compra — v19.0.8.20.99

Basado en la propuesta de Planeación y Gestión del 12/11/2026, versión 01. Esta funcionalidad complementa la adjudicación; no reemplaza la comparación comercial.

## Flujo

1. **OC confirmada:** se crea en borrador la Evaluación Inicial – Compras (comprador `purchase.order.user_id`).
2. **Recibido firmado** de bienes mediante Inventario CUN o de servicios mediante documento CUN: se crea la Evaluación Final – Área Solicitante (por defecto, solicitante `approval.request.request_owner_id`; Compras puede designar al ejecutor del gasto antes de que exista la evaluación).
3. **OC marcada Completada (`state=done`):** se crea la Evaluación Final – Compras.
4. Cada evaluador diligencia sus respuestas, opcionalmente observaciones, y confirma **Finalizar evaluación**. El cierre conserva un snapshot de preguntas, pesos y respuestas; no permite edición posterior.
5. Cuando todas las encuestas que aplicaban al crear la OC están finalizadas, aparece el resultado consolidado sobre 100.

Estos disparadores no bloquean recepción, firma, cancelación, facturación ni adjudicación. Los errores de preparación de evaluación se registran en el log; la pantalla **Evaluaciones CUN** permite revisar y completar la preparación, con mensaje de error si los pesos no suman 100.

## Edición dinámica

**Compras → Configuración → Configuraciones CUN → Encuestas de evaluación CUN**. Solo responsables de Compras pueden editar plantillas:
- Añadir, reordenar, quitar o desactivar preguntas; especificar peso y si admite No aplica.
- Desactivar una encuesta completa mediante `Activo`. Las órdenes que ya iniciaron su proceso mantienen las fases originalmente habilitadas; desactivar afecta solo a las nuevas órdenes.
- Cambiar el porcentaje de peso entre etapas para nuevas evaluaciones. Los tres pesos originales son 20, 50 y 30.
- Antes de utilizar una plantilla, sus preguntas activas deben sumar 100 %. El botón **Validar pesos (100 %)** permite comprobarlo.
- Las evaluaciones existentes mantienen la redacción y pesos que tenían cuando se crearon, incluso si se cambian o eliminan preguntas de la plantilla.

## Cálculos

Por encuesta: `puntaje = 100 × [sum(peso_i × calificación_i/5) / sum(peso_i de preguntas aplicables)]`.

Una respuesta No aplica elimina la pregunta del numerador y del denominador. Si todas son No aplica, no se puede cerrar. `No aplica` solo está permitido en preguntas configuradas para ello; por defecto: pruebas de funcionamiento y SST.

Consolidado por OC: `sum(puntaje_etapa × peso_etapa)/sum(pesos de etapas aplicables)`, siempre que las encuestas correspondientes estén completas. La lista histórica agrupa por proveedor y semestre (S1/S2 de la fecha de la OC); el promedio por grupo usa agregación `avg`.

**Escala 1–5:** 5 total, 4 novedades menores, 3 novedades importantes corregidas, 2 menos de la mitad o novedades sin corregir, 1 no cumplió.

## Evaluación Final Compras: precios factura vs OC

**Comprobar precios OC / factura** revisa únicamente facturas de proveedor *contabilizadas* y líneas vinculadas a la OC. Si todos los precios unitarios coinciden, el formulario precalifica 5/5 y registra la evidencia. Si hay diferencia, moneda distinta, descuento o relación ambigua, no inventa una nota: Compras debe calificar con la escala 1–4 y justificar el resultado. En tanto no haya factura contabilizada no puede finalizar esta evaluación. No se altera ningún documento contable.

## Indicadores propuestos — aún sin aprobación

- **≥85:** Confiable.
- **70 hasta <85:** Aceptable.
- **<70:** Plan de mejora.
- **Dos evaluaciones completas consecutivas <60:** alerta de posible suspensión para revisión, **nunca bloqueo automático de invitaciones**.

Estos umbrales se muestran como indicadores de gestión hasta ser aprobados institucionalmente. No se altera el derecho de un proveedor a participar en cotizaciones.

## Relación con adjudicación

El comparador mantiene su peso de **Historial** del 10 %. Si existe historial formal finalizado, lo alimenta con la puntuación media del semestre más reciente del proveedor, en lugar de usar solo cantidad/recencia de órdenes previas. Si no existe historial formal, conserva la lógica anterior. El comparador continúa siendo consultivo: el responsable decide la adjudicación, y el proveedor no se bloquea automáticamente.

## Seguridad

Las plantillas son modificables por Gerencia de Compras. Las evaluaciones las crea el módulo; el evaluador asignado o Gerencia de Compras pueden responder. Solo es posible finalizar con preguntas aplicables respondidas. Las encuestas cerradas y sus pesos no pueden eliminarse ni editarse. Las actividades y documentos anteriores del módulo CUN continúan intactos.

## Advertencias para QA

- No se ejecutaron migraciones sobre una base de datos real ni pruebas de UI dentro de Odoo 19 en este entorno; validar primero en copia local.
- Confirmar que el solicitante tenga acceso a **Mis evaluaciones CUN**. Si su rol no permite ver el menú Compras, se deberá habilitar una entrada de menú apropiada sin darle permisos de administración de OC.
- Configuración sembrada para `base.main_company`. En instalaciones multiempresa, crear sus plantillas por compañía antes de confirmar OC de la nueva empresa.
- La etiqueta *ejecutor del gasto* es configurable antes de la recepción; si se necesita reasignar una encuesta ya creada, se requiere procedimiento administrativo controlado, no cambiar silenciosamente la asignación.
