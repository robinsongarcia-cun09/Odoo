# Validación — Configuraciones CUN v19.0.8.20.30

## Objetivo
Ocultar **solo** las cinco opciones todavía no definidas en Compras > Configuración > Configuraciones CUN:
- Expedientes CUN
- Recepciones en sedes
- Distribuciones a sedes
- Ejecución de fondos CUN
- Custodia de activos CUN

Se desactivan sus registros `ir.ui.menu` (`active=False`) durante la actualización. Sus acciones, vistas, modelos, datos y relaciones **no se eliminan** para preservar la funcionalidad y la integridad de la base de datos.

## Funcionalidad expresamente conservada
El menú **SMMLV anual CUN**, el modelo `cun.minimum.wage`, sus valores anuales y el umbral de **45 SMMLV** permanecen activos. El cálculo de necesidad de contrato y actas no se modifica.

## Pruebas manuales en Odoo 19
1. Actualizar el módulo `cun_erp_provider_management` en la base local de pruebas.
2. Refrescar el navegador (Ctrl+Shift+R).
3. Ir a Compras > Configuración > Configuraciones CUN; comprobar que solo aparezca **SMMLV anual CUN** entre las opciones de ese apartado.
4. Entrar a SMMLV anual CUN y comprobar que el registro del año vigente esté disponible y sea editable por usuario autorizado.
5. Abrir una requisición existente y comprobar que el cálculo automático del contrato y sus actas funciona igual.
6. Revisar una requisición con OC ya creadas para verificar que no se afectaron flujos de cotización, adjudicación, órdenes, facturas ni recepción.

**Nota:** los datos existentes y modelos técnicos se conservan; el cambio es únicamente de navegación.
