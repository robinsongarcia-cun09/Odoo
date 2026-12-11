# CUN — Cambio de custodia, recepción y carga histórica

Base: 19.0.1.6.8. Avance 19.0.1.6.9: selectores y carga histórica. No se declara completa la ampliación funcional.

## Implementado

- El panel utiliza SelectMenu nativo de Odoo 19, con búsqueda interna, selección única, mismas opciones y filtros dependientes; se conserva la búsqueda libre del custodio. La búsqueda interna no activa filtros hasta elegir una opción. La lógica del panel tiene pruebas JS independientes.
- Carga inicial: disponible, asignado individual, asignado compartido. El individual mantiene empleado; el compartido requiere ambiente activo de la sede, ubicación coincidente, serie y responsable de Almacén autorizado. Se conserva la carga histórica sin traslado ni firma retrospectiva. Se registran custodio por línea y registro patrimonial; no se crea un empleado responsable del ambiente. Las cargas confirmadas anteriores se conservan. Se añade prueba integral de carga histórica compartida pendiente de ejecutar en Odoo.
- La plantilla CSV incluye tipo, ubicación física, ambiente y responsable. No se importó el inventario real ni se crearon datos de prueba en la BD.

## Diseño pendiente: cambio de custodia

Conservar los cinco menús principales. Mover la operación al submenú Solicitudes; selección de bienes actualmente bajo custodia (permisos y compañía), nuevo colaborador o nuevo responsable autorizado de Almacén, motivo, origen y destino. Individual y compartido. Crear expediente formal vinculado a cada línea original, bloqueo contra devolución u otro cambio concurrente, conservar acta previa. Nuevo PDF con series, responsables anterior/nuevo, fechas, motivo, ubicaciones y firmas de aceptación; almacenar en S3 y formalizar custodia solo al completar las evidencias. Si hay desplazamiento logístico, validar traslado nativo de las mismas series. Si se rechaza o cancela, conservar custodia original salvo regularización física necesaria. El mecanismo 1.6.8 solo tiene propuesta/aprobación por línea y notas; no satisface este diseño y no se presenta como terminado. La aprobación existente escribe el registro con `registry.write`, y la protección del modelo requiere sudo para los campos internos; no relajar esa protección globalmente.

## Diseño pendiente: recepción parcial / total

Antes de firmar, el receptor autorizado puede seleccionar las series aceptadas; motivo por cada rechazo (daño, serie incorrecta, no entregado, otro). Almacén concilia cada serie. Si el traslado está hecho, retorno nativo trazable de las rechazadas y confirmación física; si no hubo desplazamiento, confirmar posición física sin movimiento artificial. No liberar una serie hasta regularizarla. Para daño, conservar condición no asignable. Acta de entrega solo de aceptadas, historial de rechazadas y evidencia separada. Si no se acepta ninguna, cancelar únicamente tras regularizar movimientos/reservas. Si existe firma preliminar, nunca reutilizarla para un conjunto distinto: invalidar/reiniciar la revisión con trazabilidad, sin editar actas definitivas. Mantener bloqueos transaccionales, validación servidor, links externos y permisos del receptor. No confundir con devolución posterior de custodia ya formalizada.

## Responsables de almacén

Actual: configuración admite varios responsables activos/elegibles. Se notifica a todos los configurados del origen/destino sin duplicar destinatarios. Para nueva custodia compartida el responsable por línea es quien firma como Almacén de destino; debe ser responsable configurado y distinto del solicitante. No se distribuye entre todos. Editar configuración no cambia automáticamente custodias existentes ni actas. Una persona eliminada deja de recibir nuevas notificaciones/autorizar nuevas firmas de almacén. Si ya firmó, se conserva la evidencia. Para bienes históricos nuevos se selecciona responsable real autorizado; no se inventa firma. La transferencia de responsabilidad existente necesita el expediente y acta nuevos del diseño pendiente.

## Validaciones

Ejecutado: AST Python 31 archivos, XML 21, CSV 2, lógica independiente JS. No se ejecutaron pruebas ORM, render de OWL real, S3, SMTP ni movimientos en Odoo Enterprise. Los Word anteriores permanecen sin cambios. No instalar considerando que los cinco puntos estén completados.
