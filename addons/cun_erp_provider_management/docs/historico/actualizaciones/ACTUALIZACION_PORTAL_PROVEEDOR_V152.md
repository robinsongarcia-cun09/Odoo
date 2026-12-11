# v152 - Portal proveedor, Actas y adjuntos de Orden de compra

Versión: `19.0.8.19.12`

## Correcciones

- El PDF del Acta Inicial usa una fuente compatible con caracteres españoles.
- `Enviar OC CUN` adjunta explícitamente:
  - PDF estándar de la Orden de compra.
  - PDF del Acta Inicial firmada por la CUN.
- `/my` conserva el Portal para usuarios Portal normales; no hay redirección.
- Se aíslan los placeholders editables de Website Builder en `/my` para evitar
  interacciones frontend obsoletas sobre el Portal.
- Perfil de proveedor CUN reorganizado en pestañas:
  Resumen, Categorías, Tributaria, Bancaria, Documentos, Actas y Solicitudes.
- Cada bloque del perfil tiene una acción directa para solicitar su cambio.
- La pestaña `Actas` permite Ver Orden, Visualizar, Descargar y Firmar.
- El Acta continúa visible también dentro del detalle Portal de la Orden.
