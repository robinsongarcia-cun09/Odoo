# Comparador de ofertas CUN — evaluaciones de desempeño (v19.0.8.20.104)

## Propósito
Mostrar de forma trazable en los dos modos del comparador (adjudicación a proveedor único y adjudicación por producto a varios proveedores) las evaluaciones de desempeño CUN que ya participan en el cálculo del historial del proveedor.

## Regla de puntuación existente (sin cambios)
El comparador produce una recomendación informativa sobre 100 puntos:

- Precio: 35.
- Plazo de entrega: 15.
- Forma de pago: 10.
- Garantía: 10.
- Transporte: 5.
- Validez: 5.
- Completitud comercial: 10.
- Historial del proveedor: 10.

**No se agregan otros puntos** por evaluación. Si hay evaluación formal CUN consolidada y completa, el valor sobre 100 se convierte a 0–10 para el criterio historial. Si no la hay, se conserva la regla anterior de frecuencia/recencia de OC. Las encuestas pendientes no se interpretan como calificación 0.

## Fuente formal y alcance
Se usan exclusivamente órdenes previas confirmadas o finalizadas (`purchase`, `done`) del mismo proveedor y compañía con `cun_supplier_eval_complete=True`; este indicador exige que estén finalizadas todas las etapas requeridas de la evaluación por OC. Se promedian los resultados consolidados de las OC del **semestre más reciente con evaluaciones completas**.

Para explicar el dato se muestran: puntuación formal `/100`, semestre, número de OC evaluadas, media por etapa inicial/área/final y contribución efectiva al comparador `/10`. No se exponen observaciones particulares, respuestas individuales ni identidad de evaluadores.

## Visualización

1. **Cabecera de matriz**: evaluación formal `/100` o «sin encuestas completas» junto al nombre de cada proveedor.
2. **Condiciones y antecedentes**: resumen de la evaluación consolidada por proveedor.
3. **Ranking comparativo**: columnas «Evaluación CUN» y «Historial /10» separadas de «Puntaje comparativo» y «Total ofertado».
4. **Desglose y justificaciones**: explicación por proveedor y puntajes medios por etapa (cuando hay datos).
5. **Ayuda desplegable**: explica las fuentes, los pesos y la diferencia entre un historial formal y el historial de compras.

Los cinco puntos aplican en las dos modalidades porque comparten el wizard `cun.requisition.price.comparison.wizard`.

## Compatibilidad
No se modifican las evaluaciones, sus plantillas, los pesos configurables, el comparador de importes, los registros de adjudicación ni las operaciones de compras, inventario o contabilidad. No se bloquean proveedores ni se automatiza la elección del ganador.

## Pruebas sugeridas en Odoo 19

1. Proveedor con 2 OC de evaluación completa en el semestre más reciente: comprobar promedio, aporte `/10` y puntajes por etapa.
2. Proveedor con evaluaciones pendientes pero sin consolidadas: verificar «Sin evaluación CUN cerrada» y fuente de compras previas (sin nota formal 0).
3. Proveedor sin compras anteriores: comprobar que no se inventa evaluación formal.
4. Requisición con adjudicación por producto y 2 proveedores: verificar que ambos tienen su propio historial y no se mezcla con el total adjudicado por ítem.
5. Adjudicación de proveedor único: verificar mismo cálculo y ayuda.
6. Confirmar que la elección/aplicación de ganadores, pesos y facturación siguen siendo las existentes.

## Archivos modificados
- `wizard/cun_requisition_price_comparison_wizard.py`
- `static/src/css/provider_backend_tables.css`
- `__manifest__.py`
- Este documento de continuidad (`docs/COMPARADOR_EVALUACIONES_CUN_V104.md`).
