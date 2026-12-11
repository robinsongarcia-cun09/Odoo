# v184 — Hotfix ACL del comparador

Versión: `19.0.8.19.44`

## Error

La carga de `security/ir.model.access.csv` fallaba con:

`model_cun_requisition_price_comparison_provider_line`

## Corrección

Se elimina el modelo Transient auxiliar
`cun.requisition.price.comparison.provider.line` y sus tres ACL.

El resumen comercial y los datos nativos Odoo se renderizan directamente en
`comparison_html`, evitando una dependencia innecesaria de `ir.model`.

Se conserva:

- comparador económico;
- condiciones comerciales;
- contexto nativo Odoo;
- correcciones manuales;
- selección inicial del ganador;
- visualización de PDF oficial/proveedor.
