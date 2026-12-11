# CUN Provider Management 19.0.8.20.112 — Seriales en tabla y evaluación al crear factura

**Base:** 19.0.8.20.111  
**Alcance:** exclusivamente requisiciones CUN (`cun_requisition_id`) y recepciones nativas vinculadas a ellas.

## 1. Control de número de serie dentro de Operaciones

- Se elimina la franja roja superior que solicitaba números de serie.
- En **Inventario → recepción → Operaciones** se añade la columna **Serial CUN**, junto a los números de serie nativos y el enlace **Detalles**.
- Cuando hay unidades a recibir de un producto con seguimiento **por número de serie**, el estado de su fila es **Serial obligatorio** (marcado en rojo) si aún faltan números individuales.
- Si están identificadas todas las unidades a recibir, la misma fila muestra **Completo** (verde).
- Para productos sin seguimiento por serie, la columna no exige dato (—). Para OCs ajenas a requisiciones CUN se oculta.
- No se sustituye la captura nativa de seriales. Se sigue utilizando **Detalles**.
- La validación del lado servidor se mantiene **antes de pedir firma**, también si se intenta validar desde otra ruta.

**Prueba:** en `WH/IN/00060`, registrar 1 unidad del portátil sin número de serie: debe verse **Serial obligatorio**, y no debe permitirse validar. Abrir Detalles y asignar el serial, volver a Operaciones: debe cambiar a **Completo**. Validar para continuar con la firma CUN y la recepción normal.

## 2. Orden de las tres evaluaciones predeterminadas

| Fase | Momento | Evaluador | Peso consolidado |
|---|---|---|---|
| Evaluación Inicial – Compras | Al confirmar Orden de Compra | Evaluador inicial asignado | 20 % |
| Evaluación Final – Área Solicitante | Al firmar el primer recibido de bienes **o** servicios | Ejecutor del gasto / evaluador de área asignado | 50 % |
| Evaluación Final – Compras | **Al crear el borrador de factura de proveedor** | Evaluador final de Compras asignado | 30 % |

El momento de activación sigue siendo editable en Configuración CUN. Si una plantilla se configura expresamente para otro evento válido, se respeta. Las evaluaciones ya finalizadas nunca se reabren ni cambian de fase.

La evaluación del área se activa con el primer recibido firmado. Recepciones parciales posteriores no generan evaluaciones duplicadas para la misma fase y OC.

## 3. Detección de factura creada

- Al crear una `account.move` de tipo **factura de proveedor** con líneas relacionadas a una OC CUN, se comprueba si debe activarse la evaluación final de Compras.
- También se comprueba después de crear una factura desde la OC usando el botón nativo, y si una factura existente adquiere después líneas relacionadas mediante actualización.
- Se conserva la activación por contabilización (`invoice_posted`) para las plantillas configuradas expresamente para ese momento, sin modificar Contabilidad nativa.
- Para poder finalizar la nueva encuesta desde la factura **en borrador**, la pregunta sobre precios compara los importes del borrador con la OC. La evidencia identifica claramente que es una comparación previa a la contabilización. Si el borrador cambia después de evaluarse, Compras debe revisar la diferencia; la encuesta cerrada queda como registro histórico.
- No se crean correos ni actividades, y no se aplican bloqueos globales sobre facturas de compras ajenas a requisición CUN.

## 4. Migración controlada de plantillas y OC abiertas

Se incluye `migrations/19.0.8.20.112/post-01-invoice-created.py` para actualización del addon:

- Cambia a **creación de factura** los valores de cierre que todavía usaban el momento predeterminado antiguo (`legacy` u `order_completed`).
- Para OC CUN abiertas en estado `purchase`, con plan congelado de cierre `order_completed` y sin evaluación final ya creada, cambia solo ese momento a `invoice_created`.
- Si una de esas OC ya tiene un borrador de factura vinculado, se intenta activar la evaluación correspondiente.
- No toca OC completadas históricas, encuestas existentes/finalizadas ni otros eventos elegidos expresamente (por ejemplo, contabilización o activación manual).

## 5. Archivos principales modificados

- `models/cun_central_receipt_signature.py` — estado de serial por línea y validación existente.
- `views/cun_central_receipt_signature_views.xml` — estado visual dentro de la tabla; eliminación del aviso rojo superior.
- `models/cun_supplier_evaluation.py` — nuevo evento y detección de creación de factura; comparación preliminar de precios.
- `data/cun_supplier_evaluation_templates.xml` — nuevo momento en instalaciones nuevas.
- `migrations/19.0.8.20.112/post-01-invoice-created.py` — migración dirigida para instalaciones existentes.
- `__manifest__.py` — versión.

## 6. Pruebas antes de desplegar

1. Respaldar base y carpeta del addon activo en `D:\ODOOENTREPITE19\server\cun_addons-1`.
2. Actualizar la versión del módulo y reiniciar el servicio; recargar el cliente.
3. Probar un producto con serial incompleto y otro completo en la misma recepción; verificar indicadores por fila y bloqueo de validación solo donde falte serial.
4. Probar producto sin seguimiento y OC sin requisición CUN; no debe aparecer una obligación nueva.
5. Generar una OC nueva desde requisición CUN; comprobar evaluación inicial tras confirmar la OC.
6. Firmar una recepción parcial de un bien o servicio; comprobar evaluación del área una sola vez.
7. Crear un borrador de factura desde la OC; comprobar activación de Evaluación Final – Compras sin necesidad de contabilizar, respetando al evaluador asignado.
8. Completar una encuesta con pregunta de precio mientras la factura está en borrador; comprobar que la evidencia indica comparación preliminar.
9. Probar una factura ajena a CUN; no debe activarse ninguna encuesta.
10. Confirmar que la propia OC conserva sus reglas de actas y facturación contractual anteriores.

### Validación disponible en este paquete

- Sintaxis y parseo de **103 archivos Python** y **94 XML**.
- **11 pruebas aisladas** de estados del serial (faltante, existente, nuevo, parcial, no CUN y sin seguimiento).
- Revisión estática del evento de creación de factura y migración.

**Pendiente:** pruebas de integración reales con Odoo 19 y PostgreSQL; en especial, la ejecución del `post-migrate` y la transición de P00087/P00086 según su estado actual.
