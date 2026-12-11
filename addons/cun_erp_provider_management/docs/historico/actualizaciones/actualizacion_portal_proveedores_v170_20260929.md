# Actualización Portal de Proveedores CUN v170

## Versión

`19.0.8.19.30`

## Cambio funcional visual

Se elimina el breadcrumb superior del Perfil de Proveedor CUN:

`Inicio / Perfil de proveedor CUN`

La navegación ya está completamente disponible en el sidebar lateral:

- Inicio
- Datos básicos
- Categorías
- Información tributaria
- Información bancaria
- Documentos
- Actas
- Solicitudes de cambio
- Facturación

Por esta razón el breadcrumb superior duplicaba una funcionalidad ya existente
y consumía espacio vertical innecesario.

## Implementación

En `portal_cun_provider_profile_v158` se establece:

```xml
<t t-set="no_breadcrumbs" t-value="1"/>
```

Odoo 19 usa esta variable dentro de `portal.portal_layout` para no renderizar
`portal.portal_breadcrumbs`.

También se elimina la herencia antigua
`portal_cun_provider_breadcrumb`, que agregaba explícitamente el texto
`Perfil de proveedor CUN`.

## Alcance

Este cambio aplica únicamente al Perfil de Proveedor CUN (`/my/proveedor`).

No modifica:

- navegación lateral;
- solicitudes de cambio;
- Actas;
- documentos;
- cotizaciones;
- facturas;
- órdenes;
- permisos Portal;
- rutas estándar de Odoo.
