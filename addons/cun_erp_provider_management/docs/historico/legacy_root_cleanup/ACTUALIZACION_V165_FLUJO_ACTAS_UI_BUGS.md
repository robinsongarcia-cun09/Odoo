# v165 - Flujo de Actas, firma interna y limpieza de UI

Versión: `19.0.8.19.25`

## Correcciones

- Corrige `NameError: secure_order is not defined` al firmar un Acta desde Odoo.
- Acta Final queda seleccionada por defecto en nuevas OC generadas desde CPE.
- Si no hay Actas seleccionadas, se ocultan la pestaña Actas y los mensajes de estado; el flujo estándar continúa.
- La selección de Actas y sus botones de acción se mueven arriba de las pestañas de la OC.
- Cada Acta seleccionada tiene flujo explícito: `Firmar CUN` -> `Enviar proveedor` -> `Firma proveedor`.
- Smart buttons `Conciliación de factura` y `Recepción` se ocultan en las OC CUN. El botón principal `Recibir` sigue protegido por las firmas requeridas.
- El wizard `Enviar OC CUN` ya no menciona siempre Acta Inicial; explica dinámicamente qué Actas se adjuntan y cuáles aún esperan firma CUN.
- El correo de OC solo muestra acceso a Actas cuando existe alguna Acta lista para el proveedor.
- Se agrega correo individual para enviar un Acta ya firmada por CUN al proveedor.
- `Adjuntar documento` se endurece con herencia final y respaldo JS específico de Requisiciones CUN.

## Regla final de envío de Actas

Para evitar ambigüedad entre la emisión de la Orden y el cierre contractual:

- `Enviar OC CUN` siempre envía el PDF estándar de la Orden.
- Si se seleccionó **Acta Inicial**, debe estar firmada por CUN y puede viajar junto con la Orden.
- **Acta Final nunca se adjunta mediante `Enviar OC CUN`**.
- El flujo de Acta Final es explícito dentro de la Orden:
  1. `Firmar Acta Final`.
  2. `Enviar Acta Final al proveedor`.
  3. Firma del proveedor en Portal.
  4. Se habilitan Recepción y Facturación cuando todas las Actas seleccionadas estén completas.
- El asistente de envío y el correo explican dinámicamente este comportamiento según las Actas seleccionadas.
