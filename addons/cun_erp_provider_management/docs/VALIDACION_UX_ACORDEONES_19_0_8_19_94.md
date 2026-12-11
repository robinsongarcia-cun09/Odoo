# Validación de secciones plegables — 19.0.8.19.94

Cambios de interfaz sobre 19.0.8.19.93. No se modifica el modelo de adjudicación ni los métodos del comparador.

## Pruebas manuales en Odoo 19
1. Actualizar en copia de base. Abrir CPE00075 → pestaña Cotización.
2. Verificar sección «1. Modalidad y elección de proveedores» expandida, con modalidad y botón «Comparar ofertas y elegir proveedores» juntos.
3. Contraer/expandir secciones 1, 2 y 3. Verificar que los campos, precios y selecciones no se borren.
4. Modo único: abrir comparador, seleccionar proveedor, usar la propuesta y verificar que su precarga sigue funcionando.
5. Modo por producto: escoger A para producto 1 y B para producto 2. Verificar reflejo en líneas y persistencia después de guardar.
6. En el modal: primera sección expandida; sección de proveedor único visible solo en ese modo; matriz de comparación colapsada por defecto; ayuda de correcciones colapsada por defecto.
7. Verificar que «Guardar correcciones», «Restablecer valores», «Adjudicar», enlaces PDF y «Cerrar» funcionan.
8. Verificar que el botón «Enviar a validación», controles de aprobación y trazabilidad siguen disponibles en su estado correspondiente.
9. Revisar en pantalla estrecha y con múltiples proveedores/productos. La matriz conserva desplazamiento cuando haga falta.

## Limitaciones
La validación hecha al empaquetar es estática (XML, Python, ZIP); probar el comportamiento DOM/Odoo en la instancia local antes de desplegar.
