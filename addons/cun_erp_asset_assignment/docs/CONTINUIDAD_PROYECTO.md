# CUN — Contexto vigente para desarrollo y continuidad

**Addon:** `cun_erp_asset_assignment` · Odoo 19 Enterprise · versión base `19.0.1.8.2`.
**Propósito:** gestión de activos físicos institucionales por serie, desde solicitud y entrega hasta devolución, cambio de custodia y cierre tecnológico. No es un sistema contable ni sustituye Inventario.

## Lectura inicial para cualquier agente

| Documento | Contenido |
|---|---|
| [FLUJO_FUNCIONAL.md](FLUJO_FUNCIONAL.md) | Operación vigente, roles, estados, firmas, devoluciones, custodia y paz y salvo. |
| [ARQUITECTURA.md](ARQUITECTURA.md) | Modelos, archivos, seguridad, Inventario, panel, correo y S3. |
| [CARGA_INICIAL.md](CARGA_INICIAL.md) | Parametrización, carga histórica y preparación de datos con Codex. |
| [PRUEBAS_MANUALES.md](PRUEBAS_MANUALES.md) | Despliegue, matriz de regresión y limitaciones pendientes. |
| [PLANTILLA_CARGA_INICIAL.csv](PLANTILLA_CARGA_INICIAL.csv) | Encabezados originales para importación estándar. |

El código y el manifiesto son la fuente de verdad técnica. Estos documentos sustituyen los anexos históricos por versión, incluidos los Word antiguos. `README.md` y `CHANGELOG.md` en la raíz se conservan sin cambios por el alcance de esta limpieza; pueden mencionar rutas históricas eliminadas. No utilizar esos anexos como requisitos vigentes.

## Reglas del proyecto

- ChatGPT desarrolla, corrige, prueba estáticamente, documenta y empaqueta el módulo. Codex únicamente inspecciona o prepara datos locales cuando se autorice; no modifica el addon.
- Priorizar Odoo nativo: ORM, stock.picking, stock.move, series, QWeb, mail, grupos, OWL y Contabilidad. Reutilizar el S3 de Compras CUN; no crear configuración de SMTP, logo, colores ni credenciales duplicadas.
- No destruir información de producción, actas firmadas, trazabilidad, registros patrimoniales, compras ni contabilidad. No escribir directamente en stock.quant ni inventar números de serie, facturas, movimientos o firmas.
- Interfaz en español, limpia: Panel, Solicitudes y Configuración; configuración solo para administrador. No crear menús redundantes ni cuadros informativos azules. Ayudas mediante el símbolo (?) nativo y `help` en campos. Selectores del panel con búsqueda; el solicitante no debe ver enlaces a productos ni funciones administrativas.
- RR. HH. es el solicitante, no necesariamente el colaborador receptor. El gestor corresponde a Almacén. El administrador tiene las funciones autorizadas del módulo, no implica permisos financieros ilimitados.
- La ubicación compartida está disponible para ambos tipos de asignación y define el destino físico. En individual, el colaborador sigue siendo receptor y custodio (la ubicación es opcional por compatibilidad); en compartido, el firmante receptor es el solicitante y el custodio es el responsable autorizado de Almacén. La sede y ubicación de destino se fijan al enviar, y el panel muestra el quant real, no un movimiento supuesto. No retornar al antiguo diseño de responsables por ambiente. Para configurar destinos compartidos usar la jerarquía completa de `view_location_id` del almacén, con ubicaciones internas; no restringir a `lot_stock_id` ni cambiar las reglas de disponibilidad de origen.
- Las operaciones de devolución se presentan desde la asignación original, incluso si existen expedientes técnicos vinculados. No exponer al usuario pasos técnicos innecesarios ni generar una nueva asignación para cada devolución ordinaria. Solo dos pestañas: Bienes de la operación y Actas e historial. La segunda reúne devoluciones, actas y paz y salvo. Todo PDF interno se muestra en un modal de Odoo; nunca abrir una pestaña del navegador. El portal externo de firma conserva su visor integrado.
- Mantener una única documentación vigente: actualizar estos mismos archivos al cambiar la funcionalidad; eliminar texto sustituido y no crear anexos `*_VERSION.md` ni Word por cada ajuste. Actualizar el manifiesto solo cuando corresponda a una entrega funcional y según el alcance acordado.

## Entorno y estado

Desarrollo/pruebas locales: Odoo en `localhost:1869`; instalación habitual `D:\ODOOENTREPITE19\server`. Verificar el `addons_path`, intérprete, configuración y nombre real de la base antes de operar (referencia histórica: `entrepite19_pruebas`). No utilizar producción.

La versión 19.0.1.8.2 incluye recepción parcial y total, devoluciones desde la asignación original, sede real de recepción, cambio de custodia mediante devolución y nueva entrega, no devolución y paz y salvo. El cambio directo con acta única no existe. Las pruebas ORM, PDF, SMTP y S3 reales requieren la instancia Enterprise; no confundir validación estática o pruebas JS aisladas con validación funcional integral.
