# Comparación de ofertas — Navegación por producto (19.0.8.20.02)

## Alcance

- Conserva la matriz comparativa general al comienzo del modal.
- Modalidad **un proveedor para toda la requisición**: sigue utilizando el selector original y «Usar proveedor seleccionado».
- Modalidad **un ganador por producto**: la primera columna permite elegir qué producto revisar y el panel derecho muestra únicamente las ofertas de ese producto.
- Cada proveedor muestra precio sin IVA, porcentaje de IVA, total con IVA, estado seleccionado, acción Seleccionar y PDF.
- Precio e IVA siguen pudiendo corregirse mediante el apartado «Correcciones de precio e IVA» y el botón «Guardar correcciones».
- No se cambian las reglas de aprobación, expedientes, contratos, OC, facturación ni fondos.

## Pruebas funcionales obligatorias dentro de Odoo 19

1. Actualizar el módulo en base de pruebas. Abrir una requisición en preparación de adjudicación con cuatro productos y al menos tres ofertas por producto.
2. Abrir el modal con modalidad por producto. Verificar matriz general primero y navegador de dos columnas debajo.
3. Elegir el producto B en la columna izquierda: el panel derecho **solo** debe mostrar ofertas del producto B.
4. Seleccionar el proveedor C para producto B. Comprobar que se actualizan proveedor, precio e IVA en la requisición y **no** cambian las adjudicaciones A, C ni D.
5. Reabrir el modal: producto B debe mostrar como elegida la oferta del proveedor C.
6. Corregir un precio de una oferta y guardar correcciones; seleccionar esa oferta y comprobar que se traspasa el valor corregido.
7. Abrir PDF de la oferta y confirmar que el modal de comparación puede seguir utilizándose.
8. Cambiar a proveedor único en otra requisición; el selector general y «Usar proveedor seleccionado» deben seguir funcionando.
9. Probar una requisición con más de 15 proveedores para un producto: debe conservar scroll horizontal en el panel sin romper el modal.
10. Después de validar, comprobar generación de varias OC agrupadas por proveedor y continuidad de recepción y facturación.

## Criterio de avance

No dar por certificada la versión hasta completar las pruebas 1–10. Una validación XML/Python no sustituye pruebas del widget relacional y los permisos en Odoo.
