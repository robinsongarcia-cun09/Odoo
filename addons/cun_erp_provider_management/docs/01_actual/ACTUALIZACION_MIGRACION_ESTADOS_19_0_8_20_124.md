# Migración CUN v19.0.8.20.124 — Departamentos/estados

Fecha: 2026-11-26. Basada en 19.0.8.20.123.

## Alcance

- `state_code` admite el formato ISO `CO-DC` o el código nativo `DC`, siempre que corresponda al país.
- Simular busca primero un estado existente por país/código/nombre, sin crear registros.
- Si no existe y el código se reconoce en el catálogo controlado `CUN_MIGRATION_STATE_NAMES`, la simulación muestra advertencia y difiere la creación a Importar.
- En Importar se vuelve a buscar el estado para evitar duplicaciones; si sigue sin existir, crea `res.country.state` con país, código y nombre oficial, y luego resuelve o crea la ciudad.
- Si `state_code` está vacío pero el país existe, se permite el registro histórico con estado pendiente, manteniendo la obligación de actualizarlo en Portal.
- Si falta `country_code` o un código no está reconocido, se mantiene el error para evitar inventar países/estados.
- No se crean usuarios Portal por este ajuste. Compras, inventario, contratos, S3 y evaluaciones no se modifican.

## Excel acompañado

Se revisaron 4.233 proveedores y 137 valores `state_code` vacíos. Todos corresponden a países extranjeros o país ausente; algunos datos de ciudad y dirección se contradicen. Solo se completan códigos respaldados por localizaciones claras; el resto requiere revisión en el reporte CSV adjunto. La plantilla conserva sus cuatro hojas.

## QA manual

1. Simular código nuevo reconocido: verificar que NO aparece en `res.country.state` todavía.
2. Importar el mismo proveedor: verificar creación exacta con `country_id`, `code`, `name`.
3. Repetir: reutiliza estado; nunca duplica.
4. Código existente `CO-DC`: reutiliza Bogotá sin crear otro.
5. Estado vacío con país: advertencia, expediente histórico restringido y actualización obligatoria.
6. País vacío/código incongruente/no reconocido: no inventar estado.
7. Estado nuevo + ciudad nueva: ambos creados únicamente al importar.
8. Confirmar seguridad de Portal, reglas de nuevos proveedores y flujos de compras.
