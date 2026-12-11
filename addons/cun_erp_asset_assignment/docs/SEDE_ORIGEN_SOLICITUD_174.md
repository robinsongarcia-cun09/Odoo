# 19.0.1.7.4 — Actualización de bienes al cambiar sede de origen

## Comportamiento

En una solicitud en borrador, Individual o Uso compartido, la sede de origen identifica el almacén de donde salen físicamente los bienes. Al elegir otra sede se retiran las líneas seleccionadas del borrador y se actualiza la ubicación de origen a la raíz de existencias de la nueva sede. El usuario selecciona nuevamente los productos y series disponibles; no se sustituyen series automáticamente entre almacenes. Al guardar, las series retiradas dejan de estar comprometidas por ese borrador, siempre que no exista otra restricción de disponibilidad.

La solicitud iniciada desde el Panel conserva su serie y ubicación cuando la sede no cambia. La ubicación compartida de destino continúa siendo independiente de la sede de origen y puede estar en otra sede de la misma compañía. No se alteran expedientes enviados, custodias, devoluciones, firmas, actas, inventario físico ni registros patrimoniales.

## Cambios técnicos

- `asset_assignment.py`: onchange de sede y compañía, actualización de dominios existentes, verificación de presencia física de cada serie seleccionada en la raíz de existencias de la sede; protección también al guardar por ORM. Si se cambia la sede por ORM sin enviar líneas, se limpia la selección. Si se envían líneas nuevas, se valida su origen. No se reutiliza la configuración de entrega de la sede anterior.
- `asset_assignment_line.py`: validación de sede al crear o editar una serie en borrador; las búsquedas de disponibilidad excluyen el expediente persistido actual al editar desde un pseudo-registro. La eliminación de líneas se limita a borradores, propios para solicitante, nunca sucesores de cambio de custodia.
- `ir.model.access.csv`: permite retirar líneas de borrador en los tres roles operativos activos; las reglas de compañía/solicitudes propias y la protección `unlink()` continúan aplicándose. No otorga permisos de escritura sobre Inventario.
- Vista de solicitud: conserva la ubicación de origen calculada por onchange al guardar (`force_save`), incluso cuando la ubicación se muestra de solo lectura por tener líneas seleccionadas.

La disponibilidad real, la ubicación física exacta común y los compromisos de las series se vuelven a validar al enviar la solicitud, como en las versiones anteriores. No hay migraciones de datos ni modificaciones de quants.

## Pruebas manuales en Odoo 19 Enterprise

1. Como solicitante, abrir un bien disponible desde el Panel y crear una solicitud. Confirmar que se mantiene su serie y origen.
2. Cambiar la sede de origen antes de guardar: se limpian las líneas, cambia la ubicación y aparecen únicamente productos y series disponibles de la nueva sede. Si la sede no tiene bienes libres, no aparecen opciones.
3. Seleccionar una serie nueva y guardar. Repetir desde un borrador guardado con una serie anterior; al guardar el cambio la serie anterior debe quedar libre si cumple todas las reglas de disponibilidad.
4. Repetir para Uso compartido con una ubicación de destino en otra sede; el destino se conserva.
5. Verificar que no puede modificarse la sede de una solicitud enviada ni retirar líneas de otro solicitante. No conceder permisos de Inventario al solicitante.
6. Verificar por ORM que una serie de otro almacén se rechaza al crear o modificar una solicitud, incluso si se ignora el dominio de la vista.
7. Continuar una solicitud válida hasta su entrega y devolución para verificar la regresión de 1.7.3.

## Validación

Pruebas ORM añadidas en `tests/test_asset_assignment.py`. Su ejecución requiere una instancia Odoo 19 Enterprise con las dependencias del módulo. Se verifican aquí la sintaxis de Python, XML y CSV, la integridad del paquete y las pruebas independientes del panel. Los documentos Word anteriores se conservan; este anexo Markdown documenta el ajuste puntual.
