# v148 - Corrección visual de IVA en cotizaciones

Versión Odoo del addon: `19.0.8.19.8`

## Objetivo

Corregir el formulario visual de cotización cuando Compras activa uno o más
impuestos estándar de Odoo mediante el campo **IVA para proveedores CUN**.

## Cambio aplicado

El selector de IVA sigue recibiendo exclusivamente los impuestos estándar
habilitados por Compras, pero la etiqueta visible ya no se construye con una
expresión de formato `%`.

Antes:

```xml
<t t-out="'%g%%' % tax_option.amount"/>
```

Ahora:

```xml
<t t-out="tax_option.name"/>
```

De esta forma el proveedor ve directamente el nombre configurado en
`account.tax`, por ejemplo `19%`, `5%` o `0%`.

## Protección frente a la vista QWeb antigua

Se crean nuevos XML IDs v148 para las tres vistas involucradas en el formulario
de propuesta. Esto evita que una versión/traducción antigua almacenada de la
vista anterior vuelva a ejecutar la expresión defectuosa.

No se modifica la lógica contable, no se crean impuestos y no se alteran
cotizaciones existentes.

## Validación manual

1. Actualizar `cun_erp_provider_management`.
2. Confirmar versión `19.0.8.19.8`.
3. En Contabilidad > Impuestos, activar `IVA para proveedores CUN` en 19%.
4. Abrir `/my/cotizaciones/62`.
5. Debe abrir sin HTTP 500.
6. El selector IVA debe mostrar `19%`.
7. Cambiar precio unitario y comprobar que Subtotal, Impuestos y Total se
   recalculen visualmente.
