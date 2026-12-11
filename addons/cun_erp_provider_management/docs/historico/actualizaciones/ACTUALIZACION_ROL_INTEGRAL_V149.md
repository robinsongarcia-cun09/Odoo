# v149 - Roles removibles y Gestor integral CUN

Versión: `19.0.8.19.9`

## Decisión funcional

Se implementa la alternativa **B - Integral total**.

Una persona con el rol **Gestor integral CUN** puede ejecutar un CPE de punta
a punta, incluida la aprobación inicial de la requisición.

## Usuario normal

Conserva el flujo segregado:

Solicitante → Jefe → Vicerrector → Cotizador → Validador → Proveedor →
Compras/Recepción → Contabilidad.

## Gestor integral CUN

Si el propio solicitante tiene el rol integral:

1. Al radicar el CPE queda como único aprobador requerido.
2. No se agregan Jefe, Vicerrector ni aprobadores adicionales de categoría.
3. Al aprobar, el mismo usuario queda asignado como Cotizador CUN.
4. También queda preseleccionado como Validador de adjudicación.
5. El rol implica Aprobador de proveedores, Compras Administrador,
   Inventario Usuario y Responsable contable CUN.
6. Todas las acciones siguen dejando trazabilidad en los modelos/chatter
   existentes.

Los usuarios con `base.group_system` reciben el rol integral de forma
implícita, por lo que un usuario Master/Administrador puede ejecutar la prueba
completa.

## Roles removibles

Los privilegios CUN definen el placeholder `Sin rol` (y `Sin rol integral` en
el privilegio integral). Esto permite dejar cada responsabilidad sin
asignación desde la ficha de usuario sin crear un grupo ficticio.

## Alcance de seguridad

El modo integral solo se activa si el `request_owner_id` de la propia
requisición tiene el rol Gestor integral CUN. Tener el rol no convierte las
requisiciones de otros solicitantes en autoaprobables.

## Prueba manual

1. Actualizar el addon a `19.0.8.19.9`.
2. Abrir Ajustes → Usuarios y revisar los roles CUN.
3. Confirmar que existe `Sin rol` y `Gestor integral CUN`.
4. Con usuario Master, crear una CPE nueva.
5. Radicarla.
6. Confirmar que el único aprobador sea el propio Master.
7. Aprobar la CPE.
8. Confirmar que Master quede como Cotizador y Validador.
9. Completar cotización → adjudicación → proveedor → OC → recepción →
   factura/pago.
10. Revisar el chatter/trazabilidad de cada etapa.
