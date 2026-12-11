# v159 - Navegación persistente del Portal proveedor

Versión: `19.0.8.19.19`

## Objetivo

Mantener el menú lateral del Portal visible cuando el proveedor entra a
listas y detalles estándar de Odoo, sin copiar ni reemplazar esas vistas.

Ejemplo:

Facturación
→ Nuestras facturas
→ FACTU/2026/09/0013

El detalle de la factura sigue siendo la vista estándar de Odoo. Únicamente se
presenta dentro del layout CUN con la navegación lateral a la izquierda.

## Alcance

La navegación persistente se aplica a rutas Portal `/my/...`, incluyendo:

- Facturas y detalle de factura.
- Órdenes y detalle de orden.
- Órdenes de compra del proveedor.
- Cotizaciones CUN.
- Firma/consulta de Actas.
- Direcciones, cuenta y seguridad.
- Otras opciones que Odoo muestre en el Portal.

## Excepción

`/my/proveedor` y todas sus subrutas NO usan este wrapper global.

El Perfil proveedor CUN conserva su navegación especializada:

- Perfil proveedor CUN.
- Categorías.
- Tributaria.
- Bancaria.
- Documentos.
- Actas.
- Solicitudes de cambio.

## Cómo funciona

La página `/my/home` continúa usando los cards estándar de Odoo y guarda sus
URLs reales. Las páginas internas reutilizan esas mismas URLs para construir
el menú lateral.

No se duplican controladores estándar ni plantillas de Facturación/Órdenes.
Esto evita mantener una segunda versión de las vistas de Odoo.

Si el usuario entra directamente a una página interna antes de visitar el
inicio, se muestran como mínimo los accesos CUN conocidos y el contenido
estándar continúa funcionando sin modificaciones.
