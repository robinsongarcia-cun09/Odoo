# Hotfix v174 — instalación limpia en Odoo.sh

## Versión

`19.0.8.19.34`

## Incidencia

La instalación del módulo en una base limpia de Odoo.sh fallaba al cargar:

`views/purchase_cun_navigation_views.xml`

El XML contenía un `record` parcial:

```xml
<record id="menu_cun_purchase_requisition_approvals" model="ir.ui.menu">
    <field name="active" eval="False"/>
</record>
```

En bases locales actualizadas el XMLID histórico ya existía, por lo que Odoo
actualizaba el menú correctamente.

En una instalación limpia el XMLID no existe. Odoo interpretaba el bloque como
la creación de un nuevo `ir.ui.menu`, pero el registro no incluía `name`, que es
obligatorio. PostgreSQL devolvía:

`null value in column "name" of relation "ir_ui_menu" violates not-null constraint`

## Corrección

El `record` parcial se elimina de los datos normales del módulo.

Para bases que ya tenían ese menú histórico, la migración:

`migrations/19.0.8.19.34/post-migrate.py`

busca el XMLID en `ir_model_data` y lo desactiva únicamente si existe.

## Resultado

- Instalación limpia Odoo.sh: no se intenta crear el menú histórico.
- Upgrade de una base antigua: el menú histórico se desactiva.
- Menú vigente `Requisiciones de compras`: sin cambios.
- Flujo funcional: sin cambios.
