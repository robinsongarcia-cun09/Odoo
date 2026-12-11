# Validación UX Cotización / adjudicación – 19.0.8.19.92

Esta versión modifica solamente la vista `views/approval_cpefo02_views.xml` y la versión del manifiesto. No cambia modelos, métodos ni reglas de adjudicación.

1. Abrir una requisición en `Preparación de adjudicación`; verificar que se muestra primero la modalidad, después las líneas y al final una única zona de acciones.
2. Pasar el cursor por los iconos de información junto a los pasos 1, 2 y 3; comprobar que aparece la ayuda correspondiente.
3. Como cotizador, comprobar que `Comparación de ofertas` abre el modal existente y que se puede aplicar una oferta en modalidad por producto.
4. Como gerente de Compras, comprobar que `Reabrir recepción` abre el asistente existente. No ejecutar si se desea conservar selecciones actuales.
5. Comprobar que `Enviar a validación` sigue solicitando los mismos requisitos que antes.
6. Probar modalidad de proveedor único y modalidad por producto, y permisos con usuario sin rol de gerente.
7. Revisar el funcionamiento de validación aprobada y estados bloqueados para asegurar que las acciones no aparecen indebidamente.

No se ha probado contra una instancia real de Odoo; realizar la actualización primero en una copia de la base.
