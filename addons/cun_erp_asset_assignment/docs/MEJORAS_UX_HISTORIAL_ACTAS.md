> **Actualización 19.0.1.5.2:** La vista PDF de 19.0.1.5.2 utiliza `preview_url` y `cun_asset_pdf` en lugar de leer el binario Base64 al abrir el modal. Los PDF no se cachean ni persisten de forma adicional. Detalle: [AJUSTES_INSTITUCIONALES_152.md](AJUSTES_INSTITUCIONALES_152.md). Las secciones anteriores se conservan como historial cuando corresponda.

# UX y trazabilidad de activos CUN — 19.0.1.4.6

## Objetivo de usuario final

El panel de activos es la primera pantalla. Los indicadores Disponibles, Asignados y En revisión son verde, naranja y azul respectivamente, con contraste legible. Se eliminan campos que no tenían un flujo funcional completo (Condición física, Motivos) y tarjetas redundantes (Existencias físicas, Con novedades).

## Flujo desde inventario patrimonial

1. El usuario entra al panel: la compañía inicial es su compañía activa.
2. Busca un bien y pulsa `Consultar`.
3. Si está disponible, `Crear solicitud` precarga serie, producto, sede y ubicación.
4. Si está bajo custodia y tiene permiso, `Ver asignación` abre el expediente actual.
5. El modal tiene una única salida `Cerrar`.

## Asignaciones, transferencias y actas

- El botón superior `Traslados de Inventario` abre el picking nativo de entrega o devolución (si existen). No sustituye la necesidad de validar el traslado antes de firmar.
- La pestaña `Actas e historial` reúne en una sola sección las firmas y el motivo de devolución, cuando corresponda.
- Cada acta cerrada aparece como una fila con fecha, fase, empleado, solicitud y un botón `Ver acta` que abre el visor interno, leyendo el PDF definitivo de S3.
- El historial incluye otras solicitudes vinculadas por **la misma serie**; cada entrega y devolución son eventos históricos distintos, sin sobreescribir PDF anteriores.
- En solicitudes sin acta definitiva todavía, el historial puede aparecer vacío. La firma, correos y generación de acta permanecen en el flujo actual.
- Solicitantes ven documentos de sus propias solicitudes; el Gestor y Administrador pueden consultar los expedientes de compañías autorizadas. La apertura del picking exige sus derechos nativos.

## Arquitectura

`cun.asset.acta.history` es una vista SQL sin almacenamiento adicional: usa los campos de `cun.asset.assignment` y el vínculo por `cun.asset.assignment.line.lot_id`. Cada acta aparece una vez por solicitud y fase, incluso si incluye varios bienes.

## Criterio de pruebas

Verificar una unidad libre, una asignada, devolución firmada y reasignación del mismo serial. Validar que ambos PDF históricos se abran dentro de Odoo y el botón de Inventario dirija a `stock.picking` sin crear otro traslado. El color no debe ser el único indicador: todos los estados conservan su texto.
