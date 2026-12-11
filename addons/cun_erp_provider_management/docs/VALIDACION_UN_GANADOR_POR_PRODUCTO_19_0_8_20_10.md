# Validación — Un único ganador por producto (19.0.8.20.10)

**Regla vigente:** dos modalidades: (a) proveedor único para la requisición, (b) un proveedor para cada producto. Se descarta reparto de un mismo producto entre varios proveedores.

1. Con modalidad por producto, seleccionar A en producto 1 y B en producto 2, sin cerrar el modal. Deben conservarse ambos marcados.
2. Seleccionar C para producto 1. Solo cambia la casilla de producto 1.
3. Pulsar sobre la casilla marcada de producto 1. Debe permanecer elegida; no se borra accidentalmente.
4. Comprobar scroll horizontal y vertical **internos** de la matriz y ausencia de scroll horizontal general del modal.
5. Pulsar **Aplicar ganadores por producto**. Verificar proveedor, precio e IVA de cada línea en la requisición; no se confirma ni genera OC.
6. Probar modalidad proveedor único y el botón original **Usar proveedor seleccionado**.
7. Probar validación y generación de OC agrupadas por proveedor con la base de pruebas.

No se modifican reglas de contratos (45 SMMLV), proveedores pendientes, recepciones ni facturas.
