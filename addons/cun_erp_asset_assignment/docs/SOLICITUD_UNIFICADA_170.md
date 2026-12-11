## 19.0.1.7.0 — Solicitud unificada (07/12/2026)

- Botón de cabecera y confirmación «Solicitud»; elimina botones de cambio por fila. Motivo «Cambio de custodia» disponible en ambos tipos, con observaciones obligatorias y selección de uno o varios bienes.
- Ruta provisional explícita: devolución documentada y nueva asignación con acta de entrega. No hay todavía expediente directo con acta única de cambio de custodia. No se modifica automáticamente el custodio ni se simulan movimientos. La nueva asignación debe tramitarse tras cerrar la devolución.
- Se deshabilitan las operaciones antiguas de cambio directo sin acta, incluyendo RPC. Las propuestas anteriores permanecen; Almacén autorizado puede cancelarlas desde la cabecera si existen. Las custodias y actas históricas no se modifican.
- Conserva mejoras 1.6.9 de selectores y carga inicial. La recepción parcial/rechazo antes de firmar continúa pendiente. Sin cambios de ACL ni nuevos menús.
- Prueba local: abrir expediente asignado, comprobar botón único, elegir Cambio de custodia, seleccionar bienes y observaciones; verificar motivo en expediente de devolución y acta, custodia original hasta finalizar y demás líneas intactas. Pruebas ORM añadidas/no ejecutadas fuera de Odoo.

