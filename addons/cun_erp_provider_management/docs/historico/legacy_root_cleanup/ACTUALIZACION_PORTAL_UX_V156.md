# v156 - UX Portal proveedor CUN

Versión: `19.0.8.19.16`

## Perfil proveedor

La navegación de secciones deja de usar paginación horizontal.

Ahora utiliza una barra lateral:

- Perfil proveedor CUN (siempre primero).
- Categorías.
- Tributaria.
- Bancaria.
- Documentos.
- Actas.
- Solicitudes de cambio.

La barra tiene:

- Buscador instantáneo de secciones.
- Scroll propio cuando crezca el número de secciones.
- Posición sticky en escritorio.

Los buscadores de Actas y Solicitudes siguen siendo independientes y solo
buscan registros dentro de esas secciones.

## Inicio /my

Para proveedores CUN aprobados, los cards estándar de Odoo se reorganizan
visualmente sin cambiar sus URLs ni permisos originales:

- Operación CUN.
- Facturación.
- Mi cuenta.
- Otras operaciones.

Se agrega un buscador instantáneo de opciones del Portal.

La reorganización se hace sobre los cards que Odoo ya renderiza, por lo que
las rutas estándar siguen siendo las originales.

Si JavaScript no puede reconocer el markup de Odoo, el menú estándar permanece
visible como mecanismo de seguridad.

## Cotizaciones

Se reemplaza el icono roto de Cotizaciones CUN por un SVG propio del módulo.
