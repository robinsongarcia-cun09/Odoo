# Actualización comparador PDF v133

Versión: `19.0.8.18.3`

## Objetivo

Eliminar cualquier dependencia funcional entre las propuestas comerciales de proveedores y los códigos internos de producto de Odoo.

## Regla de negocio

`product.product.default_code` es una referencia interna de la base Odoo. No es un código global y no se exige al proveedor.

Ejemplo interno:

```text
[DESK0005] Escritorio principal
```

Texto destinado al proveedor:

```text
Escritorio principal
```

## Comportamiento

- Correos e invitaciones usan la descripción comercial sin prefijo `[default_code]`.
- El portal de cotización muestra la descripción comercial.
- Las líneas snapshot de la invitación conservan una descripción externa limpia.
- El comparador busca productos por descripción normalizada y similitud de términos significativos.
- `default_code` no participa como requisito de extracción.
- Se extraen precio unitario, IVA y total cuando el PDF contiene texto suficiente.
- Si no se identifica un ítem con suficiente confianza, queda `No detectado` y requiere revisión manual.
- La selección del comparador solo precarga la adjudicación; el Cotizador conserva la decisión y puede corregir los datos.

## PDFs demo

Los seis PDFs de prueba v133 no incluyen códigos internos Odoo y usan variaciones de descripción para representar documentos reales de proveedores.
