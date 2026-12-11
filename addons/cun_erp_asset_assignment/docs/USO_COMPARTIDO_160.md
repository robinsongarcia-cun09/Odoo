# 19.0.1.6.0 — Custodia individual y compartida CUN

Base: 19.0.1.5.2 con descripción corregida. El trabajador (`employee_id`) sigue siendo el custodio obligatorio al enviar, recibir y firmar. En uso compartido también se exige ambiente y autorización vigente. Se conserva el vínculo con Mantenimiento, registro patrimonial y ficha del empleado. Los expedientes previos conservan el tipo Individual por defecto; no se transforman actas ni firmas.

## Configuración y operación

1. Administrador de activos: Uso compartido → Tipos de ambiente y Ambientes. Crear ambiente con código único por compañía/sede, ubicación interna bajo Stock, piso, alias originales del Excel y responsables autorizados (empleados, perfil, vigencia).
2. Configurar criterios de detección por compañía, sede, producto/categoría, alias y prioridad. Los gestores crean/importan candidatos con referencias de origen y series existentes, ejecutan Detectar, revisan y confirman. Confirmar crea un borrador; nunca una custodia definitiva ni un movimiento. No se deduce uso compartido por ausencia de responsable.
3. Solicitud: seleccionar tipo, sede, ambiente, trabajador responsable y series. Enviar a almacén requiere sus destinatarios configurados. La serie debe ser propia, disponible y no comprometida.
4. Almacén prepara traslado nativo si la ubicación cambia. Si coincide, registra la verificación física sin traslado y el motivo; no se crean movimientos ficticios. Ambas rutas requieren las firmas y el acta definitiva S3. El flujo individual conserva su validación de traslado.
5. Devolución: motivo, condición y traslado de retorno cuando corresponda; si no hay traslado, recepción física documentada. Se mantienen PDF y firmas. La carga histórica conserva la excepción de conciliación física del flujo anterior.
6. Cambio de ambiente: cerrar la custodia mediante devolución y abrir una nueva solicitud al nuevo trabajador/ambiente, incluso en el mismo piso. Para otra sede, efectuar previamente un traslado nativo explícito de la serie entre almacenes y comprobar recepción. No hay asistente automático de reasignación directa; tampoco se cambia el ambiente de un expediente firmado.

## Carga de datos para Codex

No se incluyen registros personales del Excel ni se importan datos en la instalación. Codex debe homologar IDs reales en la base de pruebas respaldada. Modelos: `cun.asset.environment.type`, `cun.asset.environment`, `cun.asset.environment.responsible`, `cun.asset.detection.rule`, `cun.asset.detection.candidate`. Usar ORM e identificación inequívoca de compañía, almacén, ubicación, empleado, serie y referencia de origen. Alias: texto original, uno por línea. Candidatos ambiguos permanecen pendientes. No inventar series ni responsables. No tocar stock.quant por SQL.

## Validación local requerida

- Individual: envío, traslado, firmas, devolución, actas previas, correo nativo y ficha del trabajador.
- Compartido: mismo piso con verificación obligatoria; piso distinto con traslado; trabajador no autorizado o ausente; doble serie; registro patrimonial y mantenimiento vinculados al trabajador; devolución; candidato excluido o ambiguo; carga histórica y permisos por compañía.
- Verificar tiempos del panel, correos y S3 en ambiente local. No se ha instalado Odoo Enterprise en el entorno de construcción; las pruebas ORM incluidas requieren ejecutarse allí. El catálogo no se precarga automáticamente; usar la preparación de Codex.
