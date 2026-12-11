# Compras CUN — Ajuste de pestañas e icono (v19.0.8.20.136)

## Alcance solicitado

1. Renombrar la **pestaña** nativa «Descripción» de las requisiciones CUN a «Justificación». No modifica el campo `product_line_ids.description` ni la justificación guardada (`reason`).
2. Ocultar la pestaña «Aprobadores» **solo en requisiciones CUN** a usuarios sin el rol `group_cun_integral_flow_manager`. Administradores de Odoo sin ese rol también deben verla oculta. En otras aprobaciones nativas permanece visible.
3. Reemplazar el icono del menú nativo **Compras** mediante `purchase.menu_purchase_root` y el archivo `static/description/cun_purchase_icon.png`. Se conserva el logo institucional y el icono propio de «Proveedores CUN».

## Diseño técnico

- Vista `views/approval_cpefo02_views.xml`: se usan los XPaths de las páginas nativas por campos `reason` y `approver_ids`, evitando seleccionar páginas por `string`.
- Modelo `models/approval_cpefo02.py`: booleano no almacenado `cun_user_is_integral_manager`, calculado por usuario actual (`@api.depends_context('uid')`) y basado exclusivamente en `has_group` del rol integral.
- La condición del tab «Aprobadores» es `cun_is_cpe_request and not cun_user_is_integral_manager`, sin cambios en el flujo de aprobaciones, usuarios asignados, secuencia, estados ni reglas de acceso.
- La pestaña nativa «Descripción» de categorías no CUN conserva su nombre, porque el nombre del tab se cambia en la vista heredada común. **Nota:** dado que Odoo compone una única arquitectura XML por modelo para todos los registros, el rótulo del tab se aplica también al resto de las categorías Approval que compartan esa página. Si se requiere mantener «Descripción» en categorías no CUN, debe ajustarse la presentación condicional desde el cliente.
- Archivo `views/purchase_cun_navigation_views.xml`: actualiza exclusivamente el `web_icon` del menú de Compras, no el de Proveedores CUN.

## Casos QA locales (`localhost:1869`)

1. Requisición CUN y usuario sin Gestor integral → tab **Justificación**; tab **Aprobadores** oculto; no se interrumpe aprobación nativa.
2. Misma CUN y usuario **con** Gestor integral → ambos tabs visibles.
3. Administrador Odoo **sin** Gestor integral → tab Aprobadores oculto en requisiciones CUN. Administrador **con** rol → visible.
4. Aprobación Odoo ajena a CUN → pestaña de aprobadores permanece visible; probar la etiqueta del tab de reason tras actualizar.
5. Requisición CUN: comprobar que se conserva el texto de justificación, líneas de producto, cotizaciones, comparador, OC, recibidos, facturas y evaluaciones.
6. Menú Compras: verificar el nuevo icono y que rutas nativas de Purchase funcionen. La caché de menú del navegador puede requerir sesión nueva/recarga.

## No alterado

S3, contratos, PDFs, actas, recepciones, facturación, evaluaciones, migración, permisos existentes, `no_reset_password=True` ni lógica de Gestor integral.

**Nota de validación:** comprobación estática de XML, Python, paquete ZIP e icono. Pruebas funcionales pendientes en Odoo 19.
