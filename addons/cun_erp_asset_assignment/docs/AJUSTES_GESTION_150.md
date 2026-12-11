# Versión 19.0.1.5.0 — Ajustes de gestión, correo y transferencias

> Documento histórico de 19.0.1.5.0. La política de correo descrita aquí fue reemplazada por 19.0.1.5.1; aplicar `RESPONSABLES_ALMACEN_151.md` para destinatarios, bloqueo y permisos actuales.

## Reglas de operación

- Filtro «Colaborador custodio» con búsqueda por texto y sugerencias, sin desplegable inmanejable.
- Las series de bienes en solicitudes activas se excluyen del inventario disponible, desde borrador hasta devolución iniciada o pendiente de firma. La solicitud en curso aparece en la ficha del bien para usuarios autorizados.
- El indicador «En revisión» se refiere solo a bienes con estado físico de daño/reparación, NO a solicitudes en trámite. Se muestra una descripción contextual en el dashboard.
- En una solicitud CUN, la ubicación de origen procede de la serie y del almacén real. El módulo bloquea la modificación del origen en el traslado nativo CUN, sin limitar transferencias estándar ajenas al módulo. Antes de emitir o firmar, valida existencias y origen exactos.
- Si se cancela un traslado CUN de entrega o devolución, el gestor selecciona «Recrear traslado cancelado». Se genera un nuevo stock.picking con el origen validado, sin reactivar ni eliminar el movimiento cancelado. La solicitud conserva la etapa y el chatter registra ambas referencias.
- Los correos de Almacén se dirigen a administradores CUN de la compañía y a los gestores configurados por sede. Si una sede no tiene destinatarios configurados, se utiliza la lista anterior de gestores y administradores. No se crea ningún rol nuevo.
- Portal de firma: el correo del empleado se obtiene de hr.employee, usuario vinculado, contacto laboral/personal o correo alternativo autorizado. Tener usuario portal no es requisito; el acceso de firma es por enlace de un solo uso.
- Chatter: cada evento registra correos destinatarios, ID del correo Odoo, y estado. «En cola» no significa «recibido». Los cambios de estado SMTP se registran desde mail.mail.

## Configuración de responsables por sede

Un administrador entra a **Asignación de Activos CUN → Configuración → Responsables de correo por sede**. Selecciona la configuración correspondiente al almacén y en **Correos de Almacén** elige los usuarios con rol **Gestor de activos CUN**. Los usuarios deben tener correo válido y pertenecer a la compañía. El **Administrador de activos CUN** recibe también los eventos, sin necesidad de configurarlo aparte.

No se crean destinatarios fijos ni nuevas categorías de seguridad. Si la configuración de una sede no existe, se puede crear desde esa pantalla o dejar que Odoo la establezca durante la preparación de la primera entrega.

## Casos de prueba funcional obligatorios

1. Filtrar un nombre parcial de custodio y comprobar la lista.
2. Guardar un borrador con una serie y comprobar que el dashboard ya no permite una segunda solicitud de esa unidad; revisar también la selección desde el formulario.
3. Intentar modificar la ubicación de origen de un picking CUN: debe bloquearse; repetir con un picking nativo ajeno a CUN: debe conservar su comportamiento habitual.
4. Cancelar la entrega CUN; desde el expediente ejecutar «Recrear traslado cancelado»; validar nuevo picking sin alterar el cancelado.
5. Configurar dos gestores de una sede, enviar solicitud y consultar chatter/cola. Confirmar que otra sede respeta su propia configuración.
6. Confirmar entrega: el colaborador con usuario portal y otro sin usuario Odoo reciben el enlace de firma en sus direcciones reales, con estados individuales en chatter.
7. Verificar que el indicador «En revisión» no cambia al guardar una solicitud, y solo responde a condiciones físicas de revisión/reparación.
8. Devolución: cancelar el traslado y recrearlo; verificar las actas S3 y el historial intactos.

**Importante:** no se ejecutaron pruebas funcionales en localhost:1869 desde este entorno. Las validaciones incluidas son estáticas; Odoo debe probarse en una copia local de entrepite19_pruebas.
