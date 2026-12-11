> **Actualización 19.0.1.5.2:** El KPI «En revisión» fue sustituido por **Solicitudes pendientes** (expedientes únicos). Reparación/daño permanece como filtro. Filtros por almacén ID y compañía, caché de resultados derivados y menú de pendientes. Detalle: [AJUSTES_INSTITUCIONALES_152.md](AJUSTES_INSTITUCIONALES_152.md). Las secciones anteriores se conservan como historial cuando corresponda.

# Panel de Activos CUN — v19.0.1.4.1

## Objetivo y usuarios

Un panel de uso diario para consultar bienes registrados, existencias, disponibilidad y custodia por sede. No requiere que el usuario configure ubicaciones técnicas. Disponible para roles Solicitante, Gestor y Administrador CUN; el gestor dispone además de nombres de custodios.

## Fuentes de datos

- `stock.quant`: cantidad física identificada por serie/lote y ubicación interna.
- `stock.lot`: número de serie o lote real, nunca sintético dentro del módulo.
- `stock.warehouse`: sedes/alma­cenes existentes y ubicaciones de existencias.
- `cun.asset.registry`: placa, condición física, custodia y empleado asignado.
- Registro histórico sin quant conciliado: listado como pendiente, sin sumar existencia física.

## Menú y experiencia

**Asignación de Activos CUN → Panel de activos.** Botón **Crear solicitud de asignación**, filtro de búsqueda, filtros combinables, cinco KPIs, disponibilidad por sede, bienes individuales y resumen por producto/sede. **Consultar** abre una ficha en el mismo panel.

## Política de número de serie único

Para enviar solicitudes nuevas, los productos deben tener `tracking == serial` y cada línea debe contener una unidad. El solicitante no inventa series: el traslado nativo de Odoo reserva el número real, que el módulo copia a la línea y al acta. Si el inventario antiguo no tiene series, la regularización corresponde a Inventario/gestión de datos y nunca se realiza mediante un ajuste invisible del módulo. Se conserva la compatibilidad con custodias históricas antiguas.

## Cifras y límites

Los filtros del panel se aplican a los datos retornados para las compañías autorizadas. La consulta limita la cantidad de quants para evitar excesiva carga y avisa cuando se supera el límite. Los contadores no incluyen bienes sin lote o serie; estos deben regularizarse para formar parte del inventario individual.

## Seguridad

El backend verifica grupo CUN y compañía. La respuesta para solicitantes omite el nombre del custodio; gestores pueden consultarlo. No se muestran precios, documentos contables ni enlaces S3. Los formularios y acciones de entrega conservan ACL y validaciones nativas.

## Pruebas

1. Actualizar módulo y confirmar que aparezca `Panel de activos`.
2. Comprobar filas en productos que Codex haya regularizado con stock + serie, sin IDs fijos.
3. Cambiar sede y buscar placa/serie; comparar cantidad total contra Inventario de Odoo.
4. Pulsar `Crear solicitud de asignación` y enviar una unidad de producto con seguimiento serial; debe pasar a almacén.
5. Intentar enviar una solicitud nueva sin seguimiento serial; debe bloquearse con instrucción clara.
6. Preparar entrega, confirmar que el serial reservado se escribe en la línea y en el acta.
7. Comprobar con usuario sin rol CUN que no ve menú ni obtiene datos del método backend.
8. Verificar que los históricos mantienen su custodia sin cambios automáticos.
9. Validar en la interfaz real a resolución de escritorio y móvil; no basta con análisis de XML.

## Corrección de carga Owl y navegación inicial (19.0.1.4.1)

El menú raíz ejecuta `action_cun_asset_dashboard` y el primer submenú sigue siendo «Panel de activos». La plantilla no puede invocar directamente a `String()` (sería `ctx.String`); las opciones de compañía ya incluyen el atributo `value` calculado en el componente JS. Ante un fallo del RPC, aparece un aviso con «Reintentar» en la propia pantalla, nunca un resumen de ceros que aparenta provenir de Inventario.

**Prueba de aceptación:** abrir el módulo desde el selector de aplicaciones después de borrar caché web, confirmar que abre el dashboard y que filtrar por Compañía no ocasiona OwlError. Abrir «Crear solicitud de asignación» desde el encabezado y comprobar que mantiene los permisos del rol. Si la consulta RPC falla, debe aparecer un mensaje claro, no un error de ciclo de vida de Owl.


## Crear solicitud desde un bien disponible — v19.0.1.4.2
1. Abrir **Panel de activos** y filtrar opcionalmente por sede.
2. Localizar una unidad marcada **Disponible**, abrir **Consultar** y pulsar **Crear solicitud**.
3. El formulario debe mostrar la misma variante, serie, almacén y ubicación. El solicitante es el usuario actual.
4. Elegir únicamente al colaborador y confirmar o ajustar el motivo precargado.
5. Enviar a Almacén. La serie se valida de nuevo al enviar; si otro proceso la reservó entretanto debe elegir otra unidad.
6. Almacén prepara el traslado desde la ubicación concreta y verifica que se reservó la serie exacta; el resto del flujo de acta y firma permanece igual.

Si se usa **Crear solicitud** del menú, elegir sede, ubicación, producto y serie en ese orden. Los combos estarán filtrados por bienes físicamente disponibles.


## Actualización UX e historial 19.0.1.4.6

Consultar `docs/MEJORAS_UX_HISTORIAL_ACTAS.md` para los tres indicadores, el filtro por compañía activa, el acceso Ver asignación, los traslados nativos y el historial de actas por número de serie.

### Cambios de versión 19.0.1.4.8
- Gráfica: asignados/total por sede, naranja/gris y textos de color negro.
- Campos visibles de entrega y devolución traducidos al español.
- Se conservan los nombres técnicos en inglés y la custodia, firmas, S3 y correo sin cambios.
- Prueba funcional pendiente en la instancia Odoo 19 local.

## 19.0.1.4.9 — Ir a la ficha nativa del producto

En el detalle de cada bien hay un botón **Ver producto**. La acción Owl abre el registro `product.product` correspondiente mediante `ir.actions.act_window` (sin privilegios administrativos forzados), por lo que Odoo respeta las ACL del usuario. La opción **Crear solicitud** conserva variante, serie, ubicación y sede del bien consultado.

## 19.0.1.6.4 — Consulta de solicitudes desde la ficha del bien (07/12/2026)

- Mostrar «Ver solicitud» y su consecutivo en la ficha del bien cuando hay un expediente activo vinculado y legible, incluidos los borradores.
- Resolver los expedientes legibles por búsqueda ORM sin sudo, respetando reglas de acceso y compañías. Un tercero no recibe ID, nombre ni enlace de una solicitud ajena.
- Conservar compromiso de la serie, KPI de pendientes (sin borradores), permisos de Ver producto y flujo existente. Sin cambios de esquema ni migración de datos.
- Pruebas de navegación Node superadas; pruebas ORM de regresión incorporadas, pendientes en Odoo local.

Validación local: abrir un borrador propio desde Panel → Consultar → Ver solicitud; repetir como otro solicitante, gestor y administrador. Comprobar que no se habilita Crear solicitud para una serie comprometida y que los borradores no cuentan como solicitudes pendientes.
