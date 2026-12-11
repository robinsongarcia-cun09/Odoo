# v160 - Navegación Portal + IVA digitado

Versión: `19.0.8.19.20`

## Navegación

Para proveedores CUN:

- El menú general del Website (Inicio, Tienda, Cursos, Servicios, etc.) se
  oculta dentro del Portal para no competir con el menú lateral.
- Se conservan logo y controles estándar de sesión.
- En una página interna, por ejemplo una cotización, pulsar:
  - Operación CUN
  - Facturación
  - Mi cuenta
  - Otras operaciones

  lleva a `/my/home` y abre directamente esa pestaña.

Ejemplo:

`/my/cotizaciones/78`
→ clic `Mi cuenta`
→ `/my/home?cun_tab=account`
→ muestra Direcciones y Conexión y seguridad.

## IVA digitado

El campo IVA de la propuesta deja de ser un desplegable y pasa a ser numérico.

Rango permitido:

`0 <= IVA <= 100`

Admite decimales, por ejemplo:

- 0
- 5
- 7.5
- 18.25
- 19

### Guardar borrador

Solo guarda el porcentaje digitado. No crea impuestos en `account.tax`.

### Enviar propuesta

Para cada porcentaje:

1. Reutiliza un IVA CUN habilitado si ya existe.
2. Si existe un impuesto porcentual compatible de Compras/Ninguno, lo reutiliza
   y lo habilita para cotizaciones CUN.
3. Si no existe, crea automáticamente un impuesto de Compras y lo marca
   `IVA proveedores CUN`.
4. Guarda el impuesto resultante en `provider_tax_id`.
5. Conserva el porcentaje original en `provider_tax_percent`.

La creación intenta copiar un IVA de Compras existente de la compañía para
conservar grupo tributario, líneas de reparto y metadatos de localización.
