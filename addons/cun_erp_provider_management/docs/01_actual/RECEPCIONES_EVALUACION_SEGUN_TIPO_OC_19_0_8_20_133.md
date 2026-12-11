# Recepciones y evaluación por composición de la OC — CUN 19.0.8.20.133

## Objetivo

La segunda encuesta **Evaluación Final – Área Solicitante** se activa cuando se recibe y firma íntegramente lo que **realmente contiene** la orden de compra CUN. No se exige registrar bienes si la OC solo contiene servicios, ni servicios si la OC solo contiene bienes.

## Reglas verificadas

| Tipo de OC | Condición de habilitación de la evaluación |
| --- | --- |
| **Solo bienes** | Cada bien tiene su cantidad completa neta de devoluciones y existe recepción nativa terminada y firmada CUN. |
| **Solo servicios** | Cada servicio tiene la cantidad completa aceptada mediante constancia firmada CUN. No requiere `stock.picking`. |
| **Bienes y servicios** | Se cumplen simultáneamente las condiciones de bienes y servicios. |
| **Recepción parcial** | No se habilita mientras quede pendiente alguna línea relevante. |
| **Devoluciones** | El saldo neto de bienes o servicios se vuelve a comprobar para nuevas activaciones; conservar historial y reglas existentes de las encuestas finalizadas. |
| **Sin líneas reales** | No activa la encuesta. |

Se excluyen secciones, notas, anticipos y líneas con cantidades no positivas. La evaluación inicial continúa vinculada a la confirmación de OC; la evaluación de cierre de Compras a la creación de factura. No se altera la facturación parcial permitida por Odoo/CUN ni las restricciones de contratos.

## Vista para usuarios finales

La pestaña de lectura **Servicios recibidos CUN** en la recepción nativa de **OC mixtas** muestra únicamente **Servicio / Solicitado / Recibido CUN / Pendiente**. Se elimina la columna de estado o «Situación» por resultar redundante con los saldos. Debajo se conservan las constancias y movimientos firmados, sin añadir movimientos de inventario para servicios.

En las OC **solo de servicios** no se genera una recepción ficticia en Inventario: se usa `Servicios CUN` en la propia OC y se activa la evaluación al aceptar todos sus servicios. En OC **solo de bienes** se usa exclusivamente la recepción de Inventario. El mensaje de validación también menciona solo los tipos presentes en la OC.

## Pruebas de regresión

1. Solo servicio 1/1 firmado: habilita segunda evaluación (sin picking).
2. Solo servicio 0.5/1: no habilita; completar 1/1 y firmar sí habilita.
3. Solo bien 1/1 validado pero sin firma CUN: no habilita.
4. Solo bien 1/1 validado y firmado: sí habilita.
5. Mixta servicio 1/1, bien 0/1: no habilita.
6. Mixta bien 1/1 firmado, servicio 0/1: no habilita.
7. Mixta ambos 1/1 y firmados: sí habilita, independientemente del orden de recepción.
8. Dos servicios, uno incompleto: no habilita.
9. Dos bienes, uno incompleto: no habilita.
10. Devolución que reduce saldo aceptado: no reactivar anticipadamente.
11. Compras ajenas a CUN: sin cambios.
12. Validar vista de «Servicios recibidos CUN»: sin columna Estado/Situación; constancias conservadas.

## Alcance y límites

No se modifican movimientos nativos, `qty_received`, facturación, contratos, actas, S3, permisos ni `no_reset_password`. Se realizan pruebas estáticas y unitarias aisladas. Antes de producción hay que comprobar el flujo completo en Odoo 19 + PostgreSQL.
