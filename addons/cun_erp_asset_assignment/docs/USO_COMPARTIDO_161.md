# 19.0.1.6.1 — Uso compartido simplificado

Base 19.0.1.6.0. Se mantiene el trabajador como custodio y se reutiliza el mismo expediente.

1. Administrador: **Configuración → Ubicaciones compartidas**. Registrar nombre (p. ej. Salón 302), sede, ubicación interna nativa y colaborador responsable. No hace falta configurar tipos, reglas ni candidatos. El código interno se genera automáticamente si no se proporciona.
2. Crear solicitud normal: seleccionar Individual o Uso compartido, sede, y, para compartido, ubicación compartida. Si tiene un único responsable vigente, el formulario lo selecciona automáticamente. Si existen varios autorizados previamente, se elige uno. El responsable sigue siendo el colaborador del expediente.
3. Entregar, firmar y devolver por el mismo flujo. Si cambia ubicación logística, traslado nativo; si no cambia, verificación física obligatoria. No se modifican controles de series, seguridad, S3 ni correo.
4. **Activos asignados → Por colaborador** incluye ambos tipos. Los filtros Individual/Uso compartido están disponibles en las listas normales. El panel conserva el número anterior de filtros; permite buscar por colaborador o ubicación compartida.

Los XML IDs del menú Uso compartido y de sus cinco submenús se conservan. Se desactivan el menú padre y cuatro submenús, se mueve Ubicaciones compartidas a Configuración. Modelos, registros, autorizaciones, criterios y candidatos ya creados siguen en la base; no se eliminan tablas, ni se cambia la custodia histórica. Los criterios/candidatos no son un paso del flujo visible. Codex solo necesita homologar el catálogo de ubicaciones y responsables reales para estas pruebas; no crear reglas o candidatos nuevos. Los documentos 160 quedan como histórico, esta versión prevalece.

Pruebas locales: actualización sin desinstalar; comprobar menú único para administrador; crear ubicación con responsable; solicitud compartida con autoselección; solicitud individual intacta; visualizar ambas en Por colaborador; entrega mismo piso y distinto piso, firma y devolución; verificar actas anteriores y permisos. Pruebas ORM pendientes de ejecución en Odoo Enterprise.
