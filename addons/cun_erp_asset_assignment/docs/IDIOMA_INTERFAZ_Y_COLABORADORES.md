# CUN — Convención de idioma y terminología de colaboradores

**Versión:** 19.0.1.4.7 (23/11/2026).  
**Ámbito:** `cun_erp_asset_assignment`, Odoo 19 Enterprise.

## Regla de experiencia de usuario

Todo texto visible aportado por el addon se presenta en español: menús, acciones, formularios, columnas, pestañas, estados, ayudas, correos, actas y portal público. Los nombres de marcas o códigos de producto y ciertos nombres técnicos de Odoo pertenecen a sus datos de origen y no se alteran.

El término institucional es **colaborador**. Cuando un proceso no ha terminado, se usa **«Colaborador que recibirá el activo»**; una vez completada la entrega se muestra **«Colaborador que recibió»**.

## Pantallas principales

| Contexto | Etiqueta |
|---|---|
| Menú de activos asignados | Por colaborador |
| Acción de asignaciones vigentes | Equipos entregados a colaboradores |
| Solicitudes de activos | Colaborador que recibirá el activo |
| Lista de asignaciones vigentes | Colaborador que recibió |
| Listado de devoluciones finalizadas | Colaborador que recibió |
| Referencia de registro | Número de solicitud / Número de asignación |
| Usuario solicitante | Solicitante |
| Empresa activa | Compañía |
| Estado del expediente | Estado |
| Alta del expediente | Fecha de solicitud |
| Entrega real | Fecha de entrega |

## Compatibilidad

No se renombra ninguno de los campos técnicos `employee_id`, `company_id`, `state`, `create_date`, `delivered_at`, ni modelos `hr.employee`, `stock.picking` o `account.asset`; únicamente sus etiquetas de presentación. Tampoco se cambian estados ni valores de selección técnicos. Se mantienen los IDs de las acciones existentes; se agregan vistas alternativas de listado para las entregas.

## Validación manual

1. Entrar en **Asignación de Activos CUN → Activos asignados → Por colaborador** y verificar que el encabezado sea **Equipos entregados a colaboradores**.
2. Revisar las columnas **Número de asignación**, **Compañía**, **Estado**, **Fecha de solicitud**, **Fecha de entrega** y **Colaborador que recibió**.
3. Abrir **Solicitudes → Crear solicitud** y verificar que el campo esté expresado en futuro: **Colaborador que recibirá el activo**.
4. Abrir una solicitud entregada y comprobar que el historial, el correo al colaborador y el portal de firma sigan funcionando.
5. Probar con un usuario Gestor y otro Solicitante: el cambio de texto no altera permisos.

Las pruebas completas dentro del servidor local deben ejecutarse después de actualizar el addon. Las comprobaciones estáticas de Python/XML no acreditan por sí solas la instalación.

### Cambios de versión 19.0.1.4.8
- Gráfica: asignados/total por sede, naranja/gris y textos de color negro.
- Campos visibles de entrega y devolución traducidos al español.
- Se conservan los nombres técnicos en inglés y la custodia, firmas, S3 y correo sin cambios.
- Prueba funcional pendiente en la instancia Odoo 19 local.
