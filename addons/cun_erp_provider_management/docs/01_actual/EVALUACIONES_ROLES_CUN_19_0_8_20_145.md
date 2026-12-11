# CUN 19.0.8.20.145 – Delegación controlada de las tres evaluaciones

## Incidencia (OC P00097)

Los usuarios con el rol visible **Gestión operativa de compras CUN / Responsable de compras CUN** y/o el **Gestor integral CUN** podían gestionar su etapa de la OC, pero no iniciar ni finalizar encuestas si el evaluador asignado era otro usuario. Las comprobaciones de identidad estrictas vivían en el modelo, en el asistente, en la apertura automática, en el cálculo de botones y en el bloqueo de envío/factura. También faltaban reglas de lectura para esos roles.

## Nueva matriz de autorización

| Evaluación | Evaluador asignado | Responsable de compras CUN | Gestor integral CUN |
|---|---|---|---|
| Inicial – Compras | Sí | Sí | Sí |
| Final – Área solicitante | Sí | Solo si asignado | Sí |
| Final – Compras | Sí | Sí | Sí |

- Se exige usuario interno activo, OC derivada de requisición CUN y compañía autorizada para respuestas delegadas.
- Un administrador de Odoo **sin** rol CUN explícito no recibe permisos delegados por ser administrador.
- El estado debe ser pendiente y el evento debe haberse producido (confirmación, recepción firmada integral de bienes/servicios o creación de factura según fase). No se modifican estas reglas.
- **Evaluador asignado (`responsible_id`)** permanece intacto, mientras **Respondida por (`submitted_by`)** guarda la identidad real del usuario que finalizó. No se editan encuestas finalizadas.
- Se conservan la encuesta única por OC/fase, sus pesos, el resultado histórico, las invalidaciones y la regla de no anular la tercera evaluación por cancelar la factura.
- Los usuarios normales, solicitantes y aprobadores siguen pudiendo responder las encuestas que les fueron asignadas. No se habilita acceso a cotizaciones comerciales.

## Puntos técnicos

- `models/cun_supplier_evaluation.py`: `_cun_user_can_answer` centraliza la matriz; se aplica en `_check_evaluator`, botón de OC, apertura automática, asistente y los hitos protegidos de OC.
- `security/cun_supplier_evaluation_security.xml`: reglas de visibilidad por fase para el rol operativo; integral para todas las fases. No se modifican grupos ni sus implicaciones.
- `views/cun_supplier_evaluation_views.xml`: se ofrece la columna opcional «Respondida por» para distinguir evaluador asignado y actor real.
- `tests/test_cun_supplier_eval_roles.py`: regresiones aisladas de la matriz y reglas. No sustituyen tests funcionales en Odoo.

## Pruebas manuales obligatorias en Odoo 19

1. En **P00097**, ingresar con Responsable de compras CUN y sin ser el evaluador asignado. Abrir Inicial – Compras y finalizarla. Debe mostrarse su usuario en `Respondida por` sin modificar el evaluador original.
2. Hacer la misma prueba con Gestor integral CUN. Verificar que un administrador sin rol integral no pueda hacerlo por sustitución.
3. Área solicitante: Responsable de compras CUN NO puede responder por otro; Gestor integral SÍ cuando todos los recibidos están firmados; responsable asignado SÍ.
4. Crear borrador de factura y terminar Final – Compras. Cancelar la factura y confirmar que la encuesta finalizada no se anula.
5. Comprobar lectura de evaluaciones/lineas para responsables autorizados y ausencia de errores de ACL. Probar compañías múltiples, solicitudes sin CUN y usuarios Portal.
6. Comprobar que el filtro de requisiciones **Requiere mi acción**, roles y aprobadores nativos no cambiaron.

**Estado**: pruebas estáticas locales; la instalación y transacción real en Odoo 19 quedan pendientes.
