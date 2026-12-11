# Migración de proveedores CUN — consulta por estado y exportación XLSX

**Versión:** 19.0.8.20.125  
**Modelo:** `cun.erp.provider.migration.batch` y `cun.erp.provider.migration.line`.

## Alcance

- Tras Validar/Simular, la ficha del lote se organiza en dos pestañas con paginación de 25 filas por página:
  - **Aptos para importar:** `valid`, `warning` y, después de importar, `imported`, `updated`.
  - **Con errores:** `error`, incluido cualquier error producido durante la importación.
- Cada pestaña permite **Descargar Excel** con **todas** sus líneas (no solo la página visible), nombre, NIT/identificación, correo, ID externo, estado del origen, acción, resultado y mensaje íntegro del validador. La tabla presenta una vista abreviada de los motivos para evitar filas gigantes.
- La ayuda de las dos pestañas se muestra únicamente mediante el icono informativo, sin recuadros o textos permanentes.
- El botón lupa **Detalle** abre el mensaje completo del registro en una ventana de solo lectura.
- El exportador no modifica `result_state`, no revalida, no importa y no crea adjuntos. Genera el archivo bajo demanda.
- Descarga restringida a usuarios autenticados con `group_cun_erp_provider_approver`; aplica ACL al lote y líneas sin `sudo`.
- El XLSX fuerza texto literal para evitar ejecución de fórmulas recibidas desde datos externos; no exporta `source_data`, claves S3, tokens ni credenciales.
- Se mantiene **Resumen**, donde puede verse el total, válidos, advertencias, errores, omitidos, importados y actualizados.

## Reglas que permanecen intactas

- `action_import_valid` solo importa `valid` y `warning`, sin modificación.
- Los históricos incompletos siguen quedando pendientes de actualización y aprobación antes de operar en el portal.
- `skipped` continúa contado como omitido, no se confunde con proveedor apto ni con error bloqueante.
- No cambian los modelos de registro público, aprobación, compras, contratos, S3, facturación ni evaluaciones.

## QA local obligatorio (localhost:1869)

1. Actualizar el addon y abrir un lote ya validado como `MIG-CUN-00006`.
2. Verificar 3.599 proveedores en **Aptos para importar** y 634 en **Con errores**, según los conteos de ese lote; usar los paginadores.
3. Abrir **Detalle** de una fila con error: comprobar que muestra todos sus motivos.
4. Descargar ambos XLSX y comprobar conteos exactos, NIT, nombre y mensajes completos. Excel no debe ejecutar fórmulas de nombres o de mensajes.
5. Probar exportación siendo un usuario sin el grupo aprobador: debe denegar acceso.
6. Importar un lote pequeño con advertencias: sus líneas pasan a `imported`/`updated` y permanecen visibles en la pestaña apta. Los errores de importación aparecen en la pestaña bloqueada.
7. Confirmar que un lote borrador no permite descargar exportaciones.
8. Probar con una base copia y comparar el flujo contractual y de compras para descartar regresiones.

**Limitación:** pruebas de integración, instalación de vistas y compatibilidad de Odoo Enterprise se ejecutan en el entorno local del proyecto; las pruebas estáticas fuera de Odoo no las sustituyen.
