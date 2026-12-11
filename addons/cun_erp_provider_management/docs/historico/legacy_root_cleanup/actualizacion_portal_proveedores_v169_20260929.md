# Actualización Portal de Proveedores CUN v169

## Versión

`19.0.8.19.29`

## Incidencia corregida

En `/my/home` el proveedor aparecía dos veces:

1. La tarjeta de proveedor creada por `cun_erp_provider_management`.
2. El panel estándar `portal.side_content` que Odoo agrega cuando
   `portal.portal_my_home` usa `my_details=True`.

El mismo comportamiento limitaba el contenido CUN a `col-lg-8`, generando una
tarjeta principal demasiado estrecha.

## Corrección

El template heredado `portal_cun_provider_home_v168` reemplaza:

```xml
<t t-set="my_details" t-value="True"/>
```

por:

```xml
<t t-set="my_details" t-value="False"/>
```

para proveedores en el dashboard CUN.

Resultado:

- Odoo no genera el segundo panel de contacto.
- El dashboard CUN utiliza todo el ancho disponible del contenedor.
- Se conserva una única tarjeta de proveedor.
- La tarjeta central y la información del proveedor tienen tamaños equilibrados.
- No se modifican controladores, rutas, permisos ni lógica del Portal.

Se mantiene el diseño v168 y únicamente se corrige la composición visual.
