# CUN — Evaluaciones en el flujo y desempeño de proveedores (v19.0.8.20.106)

## Alcance
Solo órdenes de compra de requisiciones CUN (`purchase.order.cun_requisition_id`). No se modifican OC nativas independientes, recepciones, facturas, documentos, actas, ni S3. No se envían correos ni se crean actividades.

## 1. Evaluación pendiente después de crear la OC
- Al confirmar la OC CUN, la evaluación se activa conforme a la plantilla de la compañía.
- Al abrir de nuevo esa OC o su requisición, se vuelve a consultar el momento cumplido **para ese documento** y se recupera una encuesta omitida si corresponde.
- Cuando la misma persona asignada abre esa OC, el servicio del backend prepara el modal.
- Si un paso tiene bloqueo configurado, `Enviar OC CUN`/`Crear factura` de **esa OC** lo respeta; otra compra no se bloquea.
- Si el responsable es otra persona, el operador ve una advertencia con el responsable; no se responde en su nombre.
- Las órdenes históricas anteriores a la instalación de las encuestas no se convierten retroactivamente en obligatorias si no tenían un plan de evaluación.

## 2. Configuración de escala 1 a 5
En la configuración de Compras CUN se pueden editar las descripciones de cada valor 1, 2, 3, 4 y 5. Los valores numéricos se conservan para no alterar el cálculo ni evaluaciones previas.

## 3. Categorías de desempeño
En **Configuración CUN → Categorías de desempeño**, Compras configura nombre, mínimo sobre 100, color y ayuda.
Por defecto:
- Confiable: desde 85.
- Aceptable: desde 70.
- Plan de mejora: desde 0.
Los umbrales pueden ajustarse o ampliarse con nuevas bandas, sin alterar el puntaje numérico ni suspender automáticamente al proveedor.

## 4. Proveedores existentes
La columna **Desempeño CUN** se muestra en el listado de proveedores de Odoo y en **Cotización → Proveedores/candidatos** para `provider_type='existing'`.
- Calcula el promedio de las OC con las tres evaluaciones requeridas finalizadas en el semestre más reciente, para la compañía activa.
- El campo auxiliar muestra puntuación, semestre y número de OC.
- Proveedor sin evaluación completa: `Sin evaluación CUN` (no 0).
- Candidato/proveedor nuevo: no recibe esta clasificación ni se le adjudica historial ajeno.
- Las etiquetas son informativas; la adjudicación mantiene el peso de historial de máximo 10 puntos, definido por el comparador existente.

## 5. Pruebas sugeridas
1. Actualizar el módulo en una copia de la base y abrir la OC **P00087**, vinculada a **RQ00102**, con el usuario evaluador asignado.
2. Confirmar que la evaluación inicial pendiente se muestre en la pestaña y abra el modal al estar en ese documento.
3. Cerrar el modal sin finalizar, actualizar el navegador: la evaluación debe permanecer pendiente, y el paso protegido de esta OC no debe permitir avanzar.
4. Terminar la evaluación. Reintentar el paso protegido. Otra OC CUN y OC nativa deben permanecer independientes.
5. En Configuración, modificar una descripción de escala y un mínimo; recargar y comprobar etiquetas sin modificar los puntajes guardados.
6. En RQ00102, seleccionar un proveedor existente con evaluaciones completas, otro existente sin evaluaciones y un proveedor nuevo. Confirmar etiqueta solo donde corresponde.
7. Verificar la vista de lista de proveedores; comprobar también que los contactos no proveedores no muestran nota.

## Limitaciones de verificación
Se validaron sintaxis Python, XML, permisos CSV, dependencias del manifiesto e integridad del ZIP. La actualización de `ir.ui.view`, la ejecución de los modales en sesiones reales y la consulta a PostgreSQL requieren pruebas dentro de Odoo 19.
