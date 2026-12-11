# v154 - Corrección Portal proveedor CUN

Versión: `19.0.8.19.14`

## Corrección principal

Se reemplaza la pantalla v153 por una nueva plantilla QWeb v154 y se vuelve a
usar como base la misma obtención de datos que funcionaba antes del rediseño
v152/v153.

El Portal ya no depende de expresiones QWeb complejas para mostrar información:
el controlador prepara textos y URLs simples antes de renderizar.

Las secciones secundarias están protegidas para que un error en Actas o
Solicitudes no tumbe `/my/proveedor` completo.

## Navegación de pestañas

- `Perfil proveedor CUN` siempre aparece primero.
- Se muestran 3 pestañas adicionales por página.
- Buscador de pestañas.
- Paginador anterior / siguiente.
- Cuando se abre una sección se muestra automáticamente la página de pestañas
  donde se encuentra.

## Actas

La pestaña Actas consulta únicamente órdenes de compra CUN pertenecientes al
proveedor autenticado y actas que ya fueron enviadas al proveedor.

Permite:
- Ver Orden.
- Visualizar.
- Descargar.
- Firmar.
- Buscar por OC o requisición.
- Filtrar por estado.
- Paginar resultados.

## Nota sobre el log

Los avisos de PostgreSQL 12, las bases Odoo 14/16/17/18 omitidas por cron y la
base `entr` sin `ir_module_module` son problemas del entorno local, pero no son
el traceback HTTP 500 de `/my/proveedor`.
