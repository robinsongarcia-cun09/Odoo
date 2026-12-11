# Ajustes de custodia y devoluciones — 19.0.1.6.2

## Operación
- Solicitante: Panel y Solicitudes. Gestor: además Almacén y Custodia. Administrador: además Configuración. Carga inicial se conserva dentro de Custodia para los perfiles autorizados.
- Ver producto desde el panel y las líneas: únicamente administrador de activos; no cambia los permisos nativos de otros módulos.
- Uso compartido: seleccionar ubicación compartida y bienes, sin configurar un trabajador por salón. El solicitante y el responsable de almacén autorizado firman; el responsable de almacén firmante queda registrado por unidad. No se asigna el bien compartido como equipo personal del solicitante.
- Cambio de responsable: desde la línea de un bien compartido, solicitar cambio a otro usuario de almacén autorizado, indicando motivo. Gestión desde la misma línea, con aprobación/rechazo y trazabilidad. No altera las otras líneas ni reescribe actas anteriores.
- Devolución: seleccionar uno, varios o todos los bienes. Se genera un expediente de devolución vinculado a la entrega original, con sus movimientos, firmas y acta. Las unidades no seleccionadas continúan bajo custodia; el expediente original queda devuelto cuando todas se devuelven. Para condiciones físicas distintas, tramitar selecciones separadas. Los bienes en condición dañada no vuelven a estar disponibles automáticamente.
- Las dos firmas de una entrega compartida nueva deben corresponder a personas distintas. Si un responsable de almacén solicita una devolución compartida, otro responsable autorizado debe firmar por almacén.

## Compatibilidad
Actualizar sin desinstalar, con respaldo de BD y filestore. La migración conserva las asignaciones compartidas anteriores no borrador y sus firmas, empleados y actas; se mantiene su comportamiento histórico. La carga histórica conserva el esquema previo para no perder su evidencia. Los modelos de detección permanecen sin menús visibles. No se agregan configuraciones de correo ni nuevos menús principales.

## Pruebas en Odoo local
1. Ingresar como solicitante: verificar menús y ausencia de Ver producto; intentar acceso directo al método de acción y comprobar rechazo.
2. Como administrador, abrir ficha del bien y Ver producto. Crear ubicación compartida sin trabajador.
3. Crear solicitud compartida, seleccionar varias series (incluidas dos del mismo producto), enviar, preparar y entregar. Verificar traslado exacto o recepción sin traslado cuando corresponda.
4. Firmar como solicitante y responsable autorizado distinto, verificar acta y custodia por línea; comprobar que no se crea una asignación personal de mantenimiento al solicitante.
5. Solicitar cambio de responsable en una línea, aprobar y verificar que las demás no cambian y se conserva el acta.
6. Devolver una unidad dañada de un expediente con varios bienes, comprobar su acta de retorno, condición patrimonial y las restantes bajo custodia. Devolver el resto y comprobar cierre del original.
7. Repetir devolución parcial y total para asignación individual; probar cancelación/reintentos y usuarios sin permisos.
8. Verificar expedientes históricos, correo, S3, compras y depreciación sin modificaciones de evidencia previa.

Validación realizada fuera de Odoo: sintaxis Python, XML, CSV, integridad ZIP y pruebas independientes JavaScript del panel. Pruebas ORM, inventario, SMTP, S3 y flujos completos pendientes en instancia Odoo 19 Enterprise.
