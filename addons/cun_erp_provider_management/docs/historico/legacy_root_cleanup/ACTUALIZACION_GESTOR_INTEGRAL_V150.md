# v150 - Gestor integral CUN como excepción supervisora

Versión del addon: `19.0.8.19.10`

## Objetivo

Mantener intacto el flujo normal segregado, pero permitir que un usuario con
**Gestor integral CUN** pueda completar una CPE aunque la requisición tenga
Cotizador, Validador u otros responsables diferentes.

## Regla principal

El rol integral **no reasigna** responsables.

Ejemplo:

- Cotizador registrado: `Cotizador Compras 1 Demo CUN`
- Usuario que interviene: `Oscar Maestro / Gestor integral CUN`

Oscar puede agregar proveedores, enviar cotizaciones, preparar/validar
adjudicación y continuar las etapas posteriores, pero el campo Cotizador
permanece con su valor original. La acción real queda registrada en chatter y
en los metadatos normales de Odoo.

## Seguridad

Los roles normales no cambian.

- Cotizador CUN: continúa limitado a sus requisiciones.
- Validador CUN: continúa limitado a sus adjudicaciones.
- Responsable contable: conserva su alcance.
- Aprobador de proveedores: conserva su alcance.

Solo `group_cun_integral_flow_manager` recibe reglas adicionales de supervisión
para evitar que las reglas por asignación lo bloqueen.

## Aprobación inicial excepcional

Cuando una CPE de otra persona está `Pendiente`, el Gestor integral dispone del
botón **Aprobar como Gestor integral**.

El botón:

1. No cambia solicitante ni aprobadores originales.
2. Aprueba las líneas aún pendientes.
3. Registra en chatter quién utilizó la excepción.
4. Deja que el flujo CUN continúe normalmente hacia cotización.

## Caso de prueba principal

1. Crear/radicar una CPE con usuario A.
2. Dejar Cotizador asignado B.
3. Ingresar con un usuario que tenga `Gestor integral CUN`.
4. Abrir la CPE.
5. Agregar un proveedor/candidato aunque B siga siendo Cotizador.
6. Enviar cotización.
7. Preparar y validar adjudicación aunque el Validador asignado sea C.
8. Continuar proveedor → OC → recepción → factura/pago.
9. Confirmar que B y C siguen visibles como responsables originales.
10. Confirmar en chatter quién ejecutó cada acción excepcional.

Este comportamiento es una excepción de continuidad operativa y no sustituye
la segregación normal de funciones.
