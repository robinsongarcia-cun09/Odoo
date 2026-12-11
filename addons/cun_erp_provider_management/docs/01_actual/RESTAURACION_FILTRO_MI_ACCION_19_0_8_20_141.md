# Hotfix 19.0.8.20.141 — restaurar «Requiere mi acción»

## Objetivo

Conservar la bandeja de trabajo de Requisiciones de compras CUN exactamente como estaba antes del cambio 19.0.8.20.140: el filtro «Requiere mi acción» debe estar activo por defecto para **todos** los usuarios, incluidos administradores y responsables de compras.

## Alcance de la corrección

- En `approval.request.action_cun_open_my_purchase_requisitions`, el contexto `search_default_cun_requires_my_action` vuelve a `1` sin excepciones por rol.
- Se conservan los grupos unificados y las reglas de autorización del flujo normal e integral.
- Los permisos del usuario siguen determinando qué requisiciones puede consultar; los roles no activan aprobaciones extraordinarias de forma automática.
- El usuario puede retirar manualmente el filtro de la barra de búsqueda para consultar otras requisiciones visibles.
- No se alteran los estados, la clasificación por tareas pendientes, inventario, contratos, facturación ni S3.

## Prueba funcional requerida

1. Administrador sin Gestor integral: abrir Compras → Requisiciones de compras; confirmar el filtro «Requiere mi acción» aplicado.
2. Responsable de compras CUN: comprobar el mismo filtro y sus asignaciones operativas.
3. Aprobador de requisición: comprobar que ve sus pendientes, no los de los demás.
4. Retirar manualmente el filtro; comprobar que muestra solo las requisiciones permitidas por permisos y reglas de registro.
5. Verificar que el administrador sin Gestor integral no pueda utilizar aprobaciones excepcionales.

Este hotfix tiene únicamente alcance de contexto de acción y versión/documentación. Su funcionamiento final requiere probarse en la instancia Odoo 19 local.
