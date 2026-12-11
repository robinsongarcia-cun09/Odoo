# Devolución: recepción en la sede real — 19.0.1.7.7

## Incidente
CUN-ASIG-00016 / operación técnica CUN-ASIG-00017. El mensaje indicaba 0 disponibles de la serie CUN-PRU-SER-000208 en B1SF/Activos entregados - B1SF. El código anterior usaba la ubicación de custodia registrada como origen fijo. No se dispone de la base local para identificar el quant ni confirmar si existe una reserva externa.

## Operación
Desde la asignación original, Almacén pulsa Recibir devolución. Confirma la sede en la que recibe, inspección por equipo, novedades y recepción física. El destino se obtiene de las existencias nativas de la sede. Para la sede original se conserva su ubicación de salida si sigue siendo válida. Para otra sede se usa su configuración de origen válida, o raíz de existencias. No hay ajuste directo de quants.

En operaciones normales serializadas se localiza una unidad interna inequívoca por serie y compañía, sin propietario tercero ni reserva ajena. Se conserva la validación exacta de producto, serie, cantidad, origen y destino; si todos están en el destino exacto no se fabrica otro movimiento, se documenta verificación física. Si se encuentran en otra única ubicación, se crea y valida el traslado interno. No se permiten ubicaciones mixtas en una misma operación técnica: necesitan conciliación o devoluciones separadas. Una operación con traslado ya preparado conserva su ruta; si está cancelado se reintenta con el origen real. Si el inventario no permite confirmar, la transacción no formaliza la devolución. Los expedientes históricos sin movimiento original conservan el flujo de conciliación histórica.

La recepción queda pendiente de las dos firmas del acta. La custodia solo se cierra al almacenar el acta definitiva en S3; el equipo bueno vuelve a estar disponible en las existencias de la sede receptora. El dañado permanece bloqueado. El expediente de entrega, firmas y PDF anteriores no se modifican. En uso compartido, el responsable configurado de la sede receptora firma por CUN; el solicitante sigue firmando como receptor. Para cambios de custodia, el nuevo borrador usa la sede y ubicación de retorno.

## Verificación local
1. Actualizar el módulo sin desinstalar; cerrar el asistente anterior y recargar.
2. Abrir CUN-ASIG-00016 y pulsar Recibir devolución. Seleccionar sede real, estado y confirmar.
3. Si la serie está en destino, verificar que no se creó traslado duplicado y que se registró recepción. Si está en otra ubicación interna libre, verificar el movimiento nativo exacto.
4. Firmar por CUN y colaborador; confirmar ubicación patrimonial y disponibilidad en el panel, o bloqueo por daño.
5. Repetir con sede distinta, uso compartido, retorno parcial y cambio de custodia. Comprobar que otros equipos siguen bajo custodia.
6. Verificar serie inexistente o reservada: error claro, sin stock ficticio ni cambios de estado. Verificar acceso denegado de solicitante a recepción física y cambios RPC de ruta.
7. Confirmar que los cuadros azules no se muestran y que las ayudas aparecen en símbolos de interrogación.

Pruebas de sintaxis y JS pueden ejecutarse fuera de Odoo. Pruebas ORM y validación real de Inventario, S3 y firmas requieren Odoo 19 Enterprise; no ejecutadas aquí.
