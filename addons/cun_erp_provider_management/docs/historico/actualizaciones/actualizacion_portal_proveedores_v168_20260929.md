# Actualización Portal de Proveedores CUN v168

## 1. Objetivo

Actualizar exclusivamente la experiencia visual del Portal de Proveedores CUN para alinearla con el diseño aprobado, conservando la lógica funcional, rutas, permisos, solicitudes de cambio, cotizaciones, actas, órdenes, facturas y seguridad existentes.

## 2. Versión

- Módulo: `cun_erp_provider_management`
- Versión: `19.0.8.19.28`
- Fecha: `2026-09-29`

## 3. Alcance

El rediseño aplica a usuarios Portal aprobados como proveedores CUN. Los usuarios que no cumplen esa condición continúan usando el Portal estándar de Odoo.

## 4. Navegación

El sidebar presenta Inicio, Mi cuenta y Facturación. Mi cuenta reutiliza las pestañas existentes del perfil; Facturación reutiliza las URLs reales que Odoo publica en el Portal.

## 5. Dashboard

El Inicio muestra resumen del proveedor, estado, identificación, sector, correo, indicadores financieros, datos de contacto y accesos rápidos a Mi cuenta, Nuestras órdenes, Cotizaciones CUN y Facturación.

## 6. Compatibilidad funcional

No se sustituyen controladores de negocio ni modelos. El rediseño reutiliza `/my/proveedor`, `/my/cotizaciones`, páginas estándar de órdenes/facturas y la navegación persistente ya existente.
