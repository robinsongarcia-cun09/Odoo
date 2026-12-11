# Validación QA — adjudicación por producto y alta del proveedor ganador (20.66)

## Alcance

- Ambas modalidades exigen la **justificación de adjudicación** en Preparación de adjudicación.
- En adjudicación **Un proveedor ganador por producto**, el enlace individual de registro del ganador continúa siendo válido aunque la Requisición avance a `rfq_created`, `purchase_order` o fases contables de otras órdenes.
- La solicitud aprobada enlaza **únicamente** la OC en borrador del ganador identificado por `cun_adjudication_invitation_id`; no genera órdenes duplicadas, no altera precios, cantidades o impuestos, ni cambia el estado global de la Requisición.
- Una requisición cancelada, una adjudicación ya no aprobada, una invitación que ya no sea ganadora o un token reemplazado se mantienen bloqueados.
- Una OC confirmada no cambia automáticamente de proveedor. Si la solicitud se rechaza, la OC del candidato queda bloqueada y las demás órdenes siguen igual.

## Pruebas manuales en `localhost:1869`

1. Con una requisición en **Preparación de adjudicación**, seleccionar **Un proveedor para toda la requisición**, borrar la justificación y comprobar que se indica obligatoria.
2. Cambiar a **Un proveedor ganador por producto** y comprobar que **Motivo de adjudicación por producto** muestra obligatorio. Intentar enviar a validar sin texto y confirmar que se rechaza; diligenciar la justificación y continuar.
3. Seleccionar como ganador por lo menos un proveedor ya aprobado y uno **candidato nuevo**, validar la adjudicación y verificar que sus órdenes se preparan por separado. **No confirmar la OC del candidato**.
4. Abrir el enlace original de registro enviado al candidato desde un navegador privado; debe abrir el registro CUN sin el mensaje «La Requisición ya no está pendiente de registro de proveedor».
5. Completar el registro con documentos autorizados y tramitar la aprobación del proveedor. Abrir la OC del candidato y comprobar que el proveedor enlazado corresponde al aprobado, sin modificar líneas comerciales ni la OC del otro ganador.
6. Volver a intentar la sincronización de la solicitud ya aprobada: no debe duplicar OC ni alterar otros proveedores.
7. En una requisición distinta (de pruebas) cancelar o invalidar la adjudicación: el enlace anterior debe rechazarse.
8. Verificar que el flujo **un único ganador** sigue exigiendo `waiting_provider_registration` para los enlaces de registro.

## Limitaciones

Los resultados anteriores son criterios de aceptación; las pruebas funcionales de base de datos y navegación se deben ejecutar en Odoo 19 local o QA. Se recomienda respaldo y proveedores ficticios aprobados solo en un ambiente de prueba. No introducir documentos ficticios deliberadamente en el validador real.
