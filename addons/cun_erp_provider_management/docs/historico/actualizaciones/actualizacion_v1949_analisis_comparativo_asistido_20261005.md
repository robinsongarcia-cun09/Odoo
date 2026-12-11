# Actualización v19.0.8.19.49 — Análisis comparativo asistido

Fecha: 2026-10-05

## Objetivo

Mejorar el modal **Comparación de precios CUN** para que, además de mostrar precios, resumen comercial y contexto nativo de Odoo, produzca una lectura comparativa explicable de las propuestas recibidas.

La evaluación es exclusivamente informativa: no adjudica, no selecciona automáticamente un proveedor y no reemplaza la decisión del responsable de compras.

## Ponderación

- Precio total: 35 %.
- Plazo de entrega: 15 %.
- Forma de pago informada: 10 %.
- Garantía ofrecida: 10 %.
- Transporte, cargue y descargue incluidos: 5 %.
- Validez de la oferta: 5 %.
- Completitud de condiciones comerciales: 10 %.
- Historial de compras en Odoo: 10 %.

## Reglas principales

- Un valor no informado (`—`) no se interpreta como cero: simplemente no obtiene puntaje en ese criterio.
- El precio se compara únicamente cuando la propuesta tiene precio para todos los ítems requeridos.
- Una propuesta económicamente incompleta puede mostrar un puntaje de referencia, pero no participa en la recomendación final.
- Menor precio y menor plazo reciben la mejor valoración relativa de sus criterios.
- Mayor validez y mayor garantía reciben la mejor valoración relativa de sus criterios.
- El historial usa cantidad de órdenes previas y recencia de la última compra, con tope de 10 puntos.
- La forma de pago recibe puntaje por estar informada; el comparador no intenta interpretar automáticamente cuál término contractual es jurídicamente o financieramente superior.

## Resultado visual

Después de **Resultado de extracción**, el modal muestra:

1. ranking de propuestas económicamente evaluables;
2. puntaje total sobre 100;
3. total económico;
4. nivel de completitud comercial (0/5 a 5/5);
5. detalle del puntaje por criterio;
6. fortalezas identificadas por proveedor;
7. datos a tener en cuenta;
8. conclusión comparativa asistida;
9. advertencia explícita de que la recomendación no adjudica automáticamente.

## Casos especiales

- Si no existe ninguna propuesta económicamente completa, no se emite recomendación.
- Si solo existe una propuesta económicamente completa, se identifica como **Única evaluable**, sin declarar una mejor opción por comparación.
- Si dos propuestas obtienen el mismo puntaje, el comparador informa empate y no determina una recomendación única.
