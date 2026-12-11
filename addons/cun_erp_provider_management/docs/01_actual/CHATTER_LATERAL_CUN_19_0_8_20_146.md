# CUN Compras — Chatter nativo a la derecha (19.0.8.20.146)

## Caso reportado

En `RQ00107` (`approval.request/114`), la previsualización lateral de un PNG adjunto ocupa el espacio habitual del chatter. El historial queda debajo del formulario, aun en escritorio.

## Cambio mínimo

En la vista heredada `approval_request_view_form_cun_cpefo02`, se oculta el elemento nativo `o_attachment_preview` cuando `cun_is_cpe_request` es verdadero. El modificador `invisible` respeta las condiciones que ya existan en la vista. No se mueve ni se recrea el componente chatter; Odoo conserva su funcionamiento, responsive y permisos nativos. Otras categorías de aprobaciones conservan la previsualización.

**No se borran adjuntos**: permanecen en el chatter y en los documentos que correspondan. No cambia la lógica de firmas, PDF CUN, permisos, evaluaciones ni compras.

## Validación en localhost:1869

1. Respaldar y actualizar este addon, reiniciar Odoo y recargar la página.
2. Abrir `Compras > Requisiciones de compras > RQ00107` en un navegador a pantalla completa, zoom 100 %.
3. Comprobar chatter a la **derecha** del formulario. La imagen `Oscar Maestro.png` no debe sustituirlo en el lateral; el archivo debe conservarse como adjunto.
4. Abrir otra categoría de Aprobaciones: su previsualización nativa debe continuar funcionando.
5. Abrir una OC y verificar el chatter habitual; abrir una requisición en una pantalla pequeña y verificar el comportamiento responsive nativo.
6. Confirmar filtro `Requiere mi acción`, aprobaciones y roles sin cambios.

> La verificación automática confirma sintaxis y estructura de la extensión, no el render real en Odoo 19. Si el chatter continúa debajo, revisar la vista heredada final en modo desarrollador y la resolución/zoom, antes de forzar CSS global.
