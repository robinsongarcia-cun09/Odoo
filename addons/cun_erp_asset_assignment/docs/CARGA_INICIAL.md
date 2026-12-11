# Configuración, carga inicial y datos de pruebas

## Configuración previa (administrador CUN)

En **Configuración → Responsables de almacén**, registrar compañía y almacén, elegir uno o varios gestores/administradores internos activos con correo válido y compañía autorizada. Revisar correos de destino calculados y parámetros técnicos de Inventario. No añadir responsables por defecto ni editar los permisos de usuarios como parte de una importación. Una configuración ya existente se conserva; una archivada no debe reactivarse automáticamente.

En **Configuración → Ubicaciones compartidas**, crear nombre, compañía, sede, ubicación interna de esa sede y estado activo (código si corresponde). El selector muestra las ubicaciones internas activas descendientes de la raíz nativa del almacén (`view_location_id`), no solo de Existencias (`lot_stock_id`); excluye la raíz virtual, otros tipos y otras sedes. Cambiar sede limpia una ubicación incompatible. Reutilizar stock.location real; la misma ubicación logística puede representar varios ambientes si corresponde. No configurar trabajador responsable por ambiente; en uso compartido la custodia corresponde a Almacén y en individual al colaborador. No crear criterios/candidatos como parte de la operación normal.

## Importación histórica

Ruta: **Solicitudes → Carga inicial → Importar activos existentes** (gestor/administrador). Crear carga por compañía/sede, guardar, abrir Editar / importar líneas (Excel o CSV) mediante importación estándar. Utilizar [PLANTILLA_CARGA_INICIAL.csv](PLANTILLA_CARGA_INICIAL.csv), que conserva los encabezados originales. Resolver IDs externos contra registros reales, no asumir que existen.

| Caso | Campos específicos |
|---|---|
| `load_case=available` | Bien en almacén; producto, cantidad, serie si aplica, ubicación, condición, referencia origen. Sin custodio. |
| `load_case=assigned`, `assignment_type=individual` | Colaborador real, fecha de inicio si se conoce, ubicación y condición. Puede indicar `environment_id` opcional si coincide con la ubicación y sede históricas; no asignar custodio de Almacén a bienes individuales. |
| `load_case=assigned`, `assignment_type=shared` | Ubicación compartida y `warehouse_custodian_id` real y autorizado para la sede; no empleado. |

Campos comunes: `source_reference` estable y obligatorio, `product_id`, `quantity`, `serial_number` según seguimiento, `patrimonial_code` cuando exista, `location_id`, `physical_state`, `notes`; identificadores de relaciones según plantilla. `custody_start` indica inicio histórico. Consultar selección real de estados en `models/asset_registry.py` antes de importar; no adivinar claves.

Pulsar **Validar y previsualizar** (`action_validate`); corregir inconsistencias y confirmar (`action_confirm`). La carga inicial registra información patrimonial y custodias históricas; no crea ni corrige quants, compras, facturas, depreciaciones ni actas retroactivas firmadas. `source_reference` y `patrimonial_code` permiten detectar duplicados. Los bienes históricos sin movimiento previo necesitan conciliación física nativa antes de estar disponibles para otra entrega. Si se divide una cantidad histórica no serializada, la división patrimonial no es ajuste físico de stock. Las nuevas solicitudes requieren serie única disponible por unidad.

## Preparación segura con Codex

Codex trabaja solo sobre datos de una base local de pruebas confirmada, no en los archivos de código. Identificar versión instalada y esquema real; respaldar PostgreSQL y filestore antes de escrituras. Usar ORM, operaciones idempotentes y registro de IDs creados/reutilizados. No borrar registros, cambiar seguimientos históricos, inventar existencias/series ni ejecutar envíos SMTP reales. No tocar producción, compras, nómina, contabilidad ni firmas.

Si se utiliza `IMPORTAR INVENTARIO FISICO CUN ODOO.xlsx`:

1. Homologar compañía, códigos de almacén y ruta real de ubicaciones; no crear raíces duplicadas. Conservar referencia de fila y texto original.
2. Cruzar producto, categoría, referencia, marca/modelo y serie. Separar sin serie, repetidos, ubicaciones ambiguas, bienes dañados/de baja, cantidades agrupadas y terceros sin propietario confirmado. La ausencia de responsable no implica uso compartido. No inventar correspondencias.
3. Crear solo configuraciones y datos maestros inequívocos autorizados. Reutilizar responsables existentes; un responsable de pruebas solo puede añadirse explícitamente en base local autorizada. Crear ubicaciones compartidas reales por sede/piso/ambiente sin trabajadores ni reglas de detección.
4. Elegir series propias, libres y en buen estado para pruebas individuales, compartidas, retorno y cambio de sede. Si un producto serializado tiene quants positivos sin serie, requerir identificación física y conciliación estándar de Inventario. No corregirlo con SQL ni deducir serie de código de producto.
5. Entregar resumen de registros creados, reutilizados, bloqueados y motivos. No exponer datos personales ni secretos. No efectuar movimientos reales sin autorización y verificación física.
