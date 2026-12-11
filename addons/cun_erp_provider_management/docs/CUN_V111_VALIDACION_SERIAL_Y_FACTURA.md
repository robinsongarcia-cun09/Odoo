# CUN – v19.0.8.20.111: Serial obligatorio y contabilización de factura

**Base:** 19.0.8.20.110, Odoo 19 Enterprise.

## Alcance

1. La evaluación CUN que se activa al contabilizar una factura de proveedor ya no consulta el campo inexistente `account.move.line.purchase_line_ids` en este entorno. Se utiliza `purchase_line_id` (singular), conservando `in_invoice`, `state == posted` y el filtro de órdenes vinculadas a requisiciones CUN.
2. En **recepciones de Inventario vinculadas a una requisición CUN**, si un producto tiene `tracking == 'serial'` y se intenta recibir cantidad positiva, debe registrarse un serial **por cada unidad realmente procesada**.
3. El aviso aparece arriba de las pestañas en el propio traslado y la validación de servidor indica el producto que requiere serial. La comprobación se ejecuta antes de solicitar la firma CUN y vuelve a verificarse antes de completar el traslado. El formulario de firma no se ha modificado.

## Qué no cambia

- Odoo nativo mantiene la creación de seriales/lotes, cantidades, movimientos, devoluciones y remanentes.
- No se exige serial a servicios, productos sin seguimiento o con seguimiento por lote, órdenes sin requisición CUN ni operaciones de devolución al proveedor.
- No se cambia la factura ni sus valores, el método `action_post` existente, las reglas de Acta Inicial/Final, S3 ni los controles de evaluación.

## Pruebas recomendadas (base de pruebas)

### A. WH/IN/00060, portátil de P00087

1. Respaldar base de datos y addon.
2. Actualizar `cun_erp_provider_management` y reiniciar Odoo; recargar el navegador.
3. Abrir `WH/IN/00060` con cantidad 1 y sin serial: debe mostrarse aviso rojo de **Número de serie obligatorio**.
4. Pulsar **Validar**: debe aparecer un error específico antes de abrir el asistente de firma. No debería cambiar el estado a Hecho.
5. Desde **Operaciones → Detalles**, ingresar el serial real del portátil. Guardar.
6. Verificar que ya no aparece la advertencia y que se permite continuar al asistente de firma y luego al proceso nativo de validación.
7. Probar con 2 unidades y 1 serial: debe mantenerse el bloqueo hasta identificar la segunda unidad.

**Importante:** no inventar seriales, no validar la recepción si el producto no se ha entregado físicamente.

### B. Factura de proveedor de P00086

1. Abrir el borrador de factura vinculado a la OC y verificar sus líneas e importes.
2. Comprobar las condiciones CUN previas de actas/recepción.
3. Pulsar **Confirmar** (contabilizar) y verificar que no vuelva a aparecer `KeyError: purchase_line_ids`.
4. Comprobar que el asiento esté contabilizado, y que la encuesta que tenga momento `Al contabilizar una factura` se active únicamente para la OC CUN correspondiente.
5. Repetir con una factura nativa sin requisición CUN: no debe activarse ninguna encuesta CUN.

## Verificaciones estáticas

- Compilación sintáctica de Python y parseo XML en todo el addon.
- Pruebas aisladas de diez escenarios de seriales.
- Comprobación del campo relacional de factura.
- Integridad del ZIP.

No se dispone de la base local ni del servidor de Odoo dentro del entorno de generación: la actualización y pruebas de extremo a extremo están pendientes.
