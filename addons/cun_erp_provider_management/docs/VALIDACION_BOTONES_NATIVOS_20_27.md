# 19.0.8.20.27 - Ubicacion de botones estadisticos CUN

## Problema corregido
La version 20.26 insertaba `div[name="button_box"]` **dentro de `sheet`**,
por lo que el renderer de formulario de Odoo 19 no lo situaba como una
barra de smart buttons en el area de control superior.

## Correccion
Se usa el `button_box` como hijo directo de `form` y hermano anterior a `sheet`:

`<xpath expr="//form/sheet" position="before">`

Se elimina el CSS de posicionamiento forzado del contenedor para dejar a
Odoo responsable del montaje en `o-form-buttonbox`.

## Contrato funcional intacto
- Ordenes de compra: abre las OC vinculadas y mantiene enviados / activas.
- Facturas de proveedores: abre las facturas y mantiene conteo de recibidas.
- Estado de pagos: abre facturas pagadas y mantiene conteo de pagadas.
- No modifica modelos, estados de flujo ni funciones de navegacion.

## Validacion manual en Odoo 19
1. Reiniciar el servidor y actualizar `cun_erp_provider_management`.
2. Abrir CPE00077 (approval.request/84) con al menos una OC.
3. Comprobar que los tres botones aparecen en **la zona blanca de cabecera**, junto a la ruta/breadcrumb, **por encima** del statusbar.
4. Pulsar cada boton y comprobar la apertura de OC, facturas y pagadas.
5. Confirmar que **Ver OC** y **Actualizar flujo contable** siguen accesibles, y que el statusbar no se mueve.
6. Verificar que el resto de requisiciones sin OC no muestren estos botones.
7. Si los botones no aparecen, abrir el formulario en `?debug=assets` y revisar en DevTools `.o_control_panel_actions .o-form-buttonbox` y la vista heredada aplicada.

**Pendiente:** validacion en el navegador y servidor local del usuario.
