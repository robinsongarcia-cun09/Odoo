# Validación funcional y visual v19.0.8.20.18

1. En CPE00077 verificar tarjetas OC enviadas/activas, facturas contabilizadas/activas y facturas pagadas/activas.
2. Abrir "Ver órdenes" con cuatro OC y confirmar estados OC, envío CUN y facturación en badges de colores.
3. Probar con 4 OC y 2 enviadas: estado Parcialmente enviadas (2/4).
4. Probar 3 facturas: 1 pagada, 1 parcial, 1 sin pagar: el estado agregado nunca puede ser Pagada.
5. Probar con una factura en borrador y otra contabilizada: estado coherente con facturación parcial.
6. Probar una requisición sin factura: indicadores a cero y estado Sin facturas.
7. Probar requisición con un único proveedor/OC: debe continuar abriendo la vista formulario.
8. Verificar usuarios Compras sin permisos contables: no deben tener acceso a documentos contables por estas tarjetas.
9. Confirmar que facturas canceladas y OC canceladas se excluyan del avance.
10. Verificar que el comparador, sus scrolls, adjudicación, firma de recepción y flujo de OC sigan intactos.

**Criterio de aprobación:** estados y contadores deben coincidir con documentos reales; pruebas funcionales en Odoo 19 local necesarias.
