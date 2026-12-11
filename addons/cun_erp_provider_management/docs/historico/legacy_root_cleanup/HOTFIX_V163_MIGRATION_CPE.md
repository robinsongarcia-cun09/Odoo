# v163 - Hotfix migración CPE-FO02

Versión: `19.0.8.19.23`

## Error corregido

La migración `19.0.8.19.21/post-migrate.py` intentaba ejecutar:

```sql
WHERE cun_is_cpe_request = TRUE
```

sobre `approval_request`.

`cun_is_cpe_request` existe en Python, pero es un campo `compute` no almacenado,
por lo que PostgreSQL no tiene una columna con ese nombre.

## Corrección

La migración ahora obtiene el `res_id` real de:

`cun_erp_provider_management.approval_category_cun_goods_services`

desde `ir_model_data` y actualiza únicamente:

```sql
WHERE category_id = <categoría CPE-FO02>
```

Esto representa en SQL la misma condición que usa el campo calculado
`cun_is_cpe_request`.

No se modifica la lógica funcional de v161/v162:
Actas, cancelación/reapertura, comparador, firma Portal y flujo de OC se
conservan.
