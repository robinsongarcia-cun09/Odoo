# CUN – Flujo nativo de recepciones, devoluciones y facturación parcial

**Odoo:** 19 Enterprise  
**Módulo:** `cun_erp_provider_management`  
**Versión:** `19.0.8.20.70`  
**Ámbito:** Órdenes de compra originadas en Requisiciones CUN. Las OC no CUN mantienen su comportamiento estándar.

## Objetivo

Permitir que un bien recibido se facture sin esperar el resto de la Orden; que una recepción validada se pueda devolver al proveedor; y que una devolución con reemplazo permita validar posteriormente una nueva recepción. El inventario y las facturas siguen siendo documentos estándar de Odoo, no registros paralelos CUN.

## Cambios de esta versión

1. El botón **Crear factura** se activa cuando existe al menos una línea aceptada con cantidad positiva pendiente de facturar (`qty_to_invoice > 0`), en lugar de exigir la recepción completa de todos los bienes.
2. En órdenes mixtas, los **bienes recibidos** se pueden facturar aunque el **recibido de servicios CUN** todavía no esté firmado. Un servicio no firmado queda excluido del nuevo borrador de factura.
3. Se añadió **Devolver / reemplazar** en la Orden para abrir recepciones ya validadas. Desde la recepción se usa el botón **Devolver** de Inventario y el asistente nativo de devolución/cambio de Odoo 19.
4. Las actividades de recepción y facturación de la requisición funcionan por separado: una factura parcial no cierra una entrega pendiente, y una nueva entrega puede volver a generar la tarea de facturación.
5. La sincronización de movimientos `stock.picking` considera recepciones de reemplazo y devoluciones vinculadas con los movimientos originales de la Orden.
6. No se crea un nuevo modelo de devoluciones, no se modifica el stock directamente ni se cambia la contabilidad nativa.

## Configuración necesaria antes de probar

- Confirme que el bien es un producto gestionado en Inventario y que su política **Control de facturas** sea **Sobre cantidades recibidas** (`purchase_method = receive`). Esa configuración nativa permite que una recepción parcial genere solo cantidades facturables equivalentes a lo realmente recibido.
- La Orden CUN debe estar confirmada, enviada por **Enviar OC CUN** y con las actas contractuales obligatorias firmadas, si aplican.
- Para servicios, el formulario de **Recibido de servicio CUN** conserva su aprobación y firma independientes.
- Trabaje con un proveedor y una orden de prueba en el ambiente local, sin contabilizar datos ficticios de producción.

## Validaciones manuales

### Caso 1. Factura de un bien parcialmente recibido

1. Cree o use una OC CUN de prueba con `3` unidades del mismo producto y política de facturación **Cantidades recibidas**.
2. En el botón de recepciones, abra la operación de entrada nativa.
3. Registre únicamente `1` unidad como recibida; valide. Si Odoo pregunta por cantidades no recibidas, cree la entrega pendiente (*backorder*).
4. Regrese a la OC y verifique **Recibido = 1** y **Facturado = 0**.
5. Pulse **Crear factura** y revise el borrador.

**Esperado:** se factura solo `1` unidad; las `2` pendientes conservan su recepción; la requisición no se marca como recepción completa. Si la factura se deja en borrador, `qty_to_invoice` ya considera la cantidad vinculada al borrador, evitando duplicados.

### Caso 2. Orden mixta: bien recibido, servicio sin aceptar

1. Use un caso como **P00074**: una silla de conferencias y un servicio de cableado.
2. Valide la recepción de la silla, pero no firme aún el recibido del servicio.
3. Cree la factura desde la OC CUN.

**Esperado:** el borrador contiene la silla recibida y **no** contiene el servicio de cableado. La recepción/aceptación del servicio queda pendiente y se podrá facturar cuando se firme su recibido CUN.

### Caso 3. Devolución con reemplazo nativo

1. Con una OC con recepción validada, pulse **Devolver / reemplazar**.
2. Abra la recepción original `Hecho` y pulse **Devolver**.
3. Seleccione la cantidad a devolver y la opción nativa **Devolver y reemplazar / Exchange** (la etiqueta exacta depende del idioma/edición).
4. Valide la transferencia de devolución al proveedor. Odoo crea una operación de recepción de reemplazo vinculada a ese flujo.
5. Abra la recepción de reemplazo y valídela cuando llegue el producto nuevo.
6. Regrese a la OC y compruebe las cantidades efectivamente recibidas y el historial de movimientos.

**Esperado:** existen operaciones estándar de salida de devolución y de nueva entrada; no se duplica la línea comercial de la OC. La nueva recepción tiene trazabilidad y puede ser devuelta de nuevo si fuera necesario.

**Atención:** escoger **solo Devolver** no promete una recepción de reemplazo automática. Para el caso de cambio, use explícitamente la opción de **devolver y reemplazar** de Odoo 19.

### Caso 4. Facturación posterior a una recepción adicional

1. Reciba y facture `1` de `3` unidades (caso 1).
2. Valide después otra recepción de `1` unidad.
3. Revise la OC: queda cantidad positiva pendiente de facturar.
4. Pulse **Crear factura** otra vez.

**Esperado:** el siguiente borrador incorpora únicamente la cantidad adicional pendiente de facturar. Los documentos contables existentes no se modifican.

### Caso 5. Devolución después de contabilizar una factura

1. Contabilice una factura de proveedor de un bien ya recibido.
2. Devuelva el bien al proveedor mediante Inventario.
3. En Contabilidad, gestione la **nota de crédito de proveedor** / reversión de la factura correspondiente según la política contable de CUN.

**Esperado:** el flujo de Inventario controla cantidades físicas y Contabilidad mantiene su documento de abono separado. **No** se genera una nota de crédito automáticamente por devolver mercadería: debe registrarse según el proceso contable autorizado.

### Caso 6. Servicios exclusivamente

1. Confirme/envíe una OC CUN que contenga únicamente servicios.
2. Antes de firmar el recibido de servicios: no debe existir facturación CUN habilitada.
3. Firme el recibido de servicios CUN.
4. Cree la factura proveedor.

**Esperado:** se factura el servicio aprobado sin crear operaciones `stock.picking` ficticias.

### Caso 7. Seguridad y regresión

- Una OC CUN aún no enviada o con actas obligatorias pendientes continúa bloqueada para facturar y recibir.
- Una OC estándar no vinculada a Requisición CUN conserva el botón/flujo nativo de facturación.
- Una factura histórica o contabilizada no cambia al generar una nueva factura parcial.
- La Orden CUN conserva los productos/cantidades/precios adjudicados: recepciones y devoluciones no desbloquean edición comercial de líneas.
- Una segunda devolución sobre una recepción de reemplazo validada debe poder iniciarse desde Inventario.

## Limitaciones y precauciones

- **La política nativa del producto controla el cálculo `qty_to_invoice`.** Si el producto está configurado **Sobre cantidades pedidas**, Odoo puede proponer toda la cantidad ordenada aun después de una recepción parcial. Para seguir la regla «facturar exclusivamente lo recibido» configure **Sobre cantidades recibidas** antes de la operación.
- El cálculo de cantidades netas recibidas en devoluciones depende del comportamiento estándar de `purchase_stock` y de si el movimiento de retorno corresponde a un reembolso. Revise las cantidades en la OC tras validar cada devolución.
- Las notas de crédito se gestionan por el flujo contable nativo; no se crean automáticamente en esta versión.
- Validar en Odoo 19 local con base de pruebas antes de aplicar a QA/producción. La revisión estática del paquete no equivale a ejecutar los flujos con la instalación real.

## Instalación / actualización

Actualice el módulo existente `cun_erp_provider_management` sobre la base **Odoo 19**. No es una migración a Odoo 20. Reinicie el servidor y actualice la lista de aplicaciones si corresponde. En modo terminal, use las rutas de configuración y el nombre real de su base:

```shell
python odoo-bin -c odoo.conf -d NOMBRE_BASE_ODOO19 -u cun_erp_provider_management --stop-after-init
```

Después abra la Orden, actualice el navegador y ejecute todos los casos anteriores antes de dar por aprobado el cambio.
