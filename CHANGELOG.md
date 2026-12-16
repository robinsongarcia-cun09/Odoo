# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).

## [Unreleased]

### Fixed
- Restaurados 19 archivos ausentes en `enterprise/` (rutas de mas de 260 caracteres perdidas al copiar en Windows). Corrige el error "An error occurred while loading javascript modules" en Odoo Studio (`web_studio`: `o_td_label_properties`, `aside_properties`, `footer_properties`, `sidebar_properties_toolbox`, `view_structure_properties`, `type_specific_and_computed_properties`, `menu_properties.xml`). Tambien `account_online_synchronization`, `pos_restaurant_preparation_display`, `pos_self_order_preparation_display`, `marketing_automation_website_sale` y `web_studio_ai_fields`.
