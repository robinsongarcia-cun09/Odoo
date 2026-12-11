# Ubicaciones compartidas entre sedes — 19.0.1.6.3

## Incidencia

La solicitud de uso compartido filtraba por `warehouse_id` de origen. Una serie en B1SF no podía destinarse a un aula de Barranquilla o Sede A, aunque los destinos estuvieran configurados y activos.

## Solución

- `warehouse_id` y `source_location_id` identifican el origen físico; `environment_id` selecciona el destino de la misma compañía. Se muestra sede de destino y ubicación logística.
- `destination_warehouse_id` conserva la sede de destino al enviar; `custody_location_id` conserva la ubicación. Expedientes previos sin ese campo mantienen la sede de origen como destino histórico, por la restricción previa. No se reescriben registros históricos ni PDFs existentes.
- Se exige configuración válida de responsables de ambas sedes y se notifican ambos grupos sin duplicados. Para las nuevas custodias de Almacén, solo un responsable configurado de destino (distinto del solicitante) puede firmar por Almacén y asumir o cambiar la custodia. No se restablecen responsables históricos.
- Traslado interno de una serie del origen al destino. Si coincide la ubicación, se conserva la verificación física existente. En devolución, el traslado sale de la sede de custodia y vuelve a la ubicación de origen registrada, conservando selección parcial y acta separada. No se configuran rutas multietapa ni tránsito intercompañía.
- La sede se muestra en el selector para distinguir nombres repetidos. Se conserva configuración, menús, permisos y flujo individual.

## Pruebas locales

1. Actualizar sin desinstalar tras respaldo de base y filestore. Abrir CUN-ASIG-00013 en borrador, elegir Uso compartido y buscar una ubicación activa de otra sede (misma compañía). Verificar que origen y serie no cambian y que el destino se muestra correctamente.
2. Enviar con responsables configurados de ambos almacenes; comprobar notificación sin duplicados. Si falta un responsable válido, debe permanecer en borrador.
3. Preparar y validar traslado nativo de la misma serie a la ubicación exacta. Verificar que el solicitante y un responsable de destino diferente firman; el de origen sin autorización de destino no puede firmar por Almacén.
4. Finalizar acta en S3; verificar ubicación y responsable en custodia y panel. Solicitar devolución de una o varias líneas, validar retorno a origen y firmar. Los demás bienes conservan su custodia.
5. Repetir para una ubicación de la misma sede y para asignación individual. Revisar expedientes anteriores, actas S3 y datos históricos sin alteraciones.
6. Probar destino archivado y destino de otra compañía: deben rechazarse. Editar una ubicación ya enviada: no debe cambiar silenciosamente el destino de un traslado pendiente.

## Validación

Pruebas integrales añadidas al módulo, no ejecutadas en Odoo Enterprise en el entorno de construcción. El funcionamiento de reservas, traslados, firmas y SMTP/S3 se debe validar en una base local de pruebas. El manual Word histórico se conserva; este anexo Markdown prevalece para la modificación puntual.
