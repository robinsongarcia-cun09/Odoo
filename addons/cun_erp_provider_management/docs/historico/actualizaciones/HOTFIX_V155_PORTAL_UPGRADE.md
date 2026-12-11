# v155 - Hotfix de actualización del Portal proveedor

Versión: `19.0.8.19.15`

## Causa

v154 no llegaba a instalarse. `provider_portal_change_templates.xml` todavía
intentaba heredar:

`cun_erp_provider_management.portal_cun_provider_profile`

Ese XML ID pertenecía al Perfil anterior y ya no existe en la nueva vista.

## Corrección

Se elimina únicamente esa herencia obsoleta. No se pierde el historial:
v154 ya lo contiene dentro de la pestaña **Solicitudes de cambio**.

También se limpia defensivamente la antigua vista heredada si quedó registrada
en la base.

Al poder finalizar el upgrade, quedan disponibles las funciones v154 que antes
no aparecían: Perfil, buscador/paginador de pestañas y Actas.
