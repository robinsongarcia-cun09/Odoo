# Validación visual 19.0.8.20.28 — Botones superiores CUN

## Cambio de alcance exclusivamente visual
- Conservar una sola instancia de los tres botones en la franja superior, próxima a la referencia de la requisición.
- Ocultar solo la copia del `cun-cpe-buttonbox` que Odoo dibuja dentro de `o_form_renderer` / `o_form_sheet_bg`, sin afectar botones nativos ni otras requisiciones.
- Dar mayor altura y ancho, con tres líneas legibles: nombre, contador y estado.
- Conservar las tres acciones Python y los campos originales: OC enviadas, facturas recibidas y facturas pagadas.

## Pruebas
1. Actualice y reinicie Odoo 19; recargue con Ctrl+Shift+R.
2. Abra CPE00077; debe haber exactamente un grupo de tres botones arriba, y ninguno entre el statusbar y el título CPE00077.
3. Compruebe que los textos, contadores y estados no se superponen.
4. Pulse cada botón y verifique que abre las OC, facturas y facturas pagadas correspondientes.
5. Abra una aprobación NO CPE y una OC normal y confirme que el diseño nativo no se alteró.
