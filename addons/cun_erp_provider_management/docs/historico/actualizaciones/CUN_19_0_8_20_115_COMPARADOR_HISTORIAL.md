# CUN — 19.0.8.20.115 · Comparador: Total historial CUN

## Solicitud de interfaz

Renombrar «Historial /10» a «Total historial CUN», exponer la evaluación total del proveedor sobre 100 y aclarar en la ayuda las diferencias entre Evaluación CUN, Total historial CUN y Puntaje comparativo.

## Comportamiento

| Columna | Fuente | Presentación |
| --- | --- | --- |
| Evaluación CUN | Consolidado de encuestas finalizadas por OC, último semestre con evaluaciones completas | Nota formal /100, semestre y número de OC |
| Total historial CUN | Misma evaluación formal si existe; de lo contrario, indicador por cantidad y recencia de compras | «Evaluación total: N/100» o «Historial de compras: N/100» con aviso de que no es evaluación formal |
| Puntaje comparativo | Oferta actual y siete criterios comerciales, más historial | Total /100 (historial aporta un máximo de 10 dentro del total) |

Cuando hay encuestas completas, Evaluación CUN y Total historial CUN comparten fuente: su nota puede coincidir. El dato /100 del historial es de presentación; la ponderación interna para el comparador **no cambia**. Para 77,5/100, el aporte se mantiene en 7,75 de 100 puntos.

## Archivos modificados

- `wizard/cun_requisition_price_comparison_wizard.py`: celda, encabezado y ayuda HTML de ambos modos del comparador.
- `__manifest__.py`: versión 19.0.8.20.115.
- `docs/README.md`: versión de referencia.
- `docs/01_actual/documentacion_actual_cun_erp_provider_management_20261006.md`: continuidad funcional.

## Plan de pruebas en Odoo 19

1. Proveedor con 1 evaluación formal de 77,5/100: columna Total historial CUN = Evaluación total: 77.5/100; comparativo sin cambio.
2. Proveedor con varias OC evaluadas en último semestre con datos completos: comprobar promedio y número de OC.
3. Proveedor sin evaluaciones completas y con compras: columna muestra Historial de compras; comparar aporte histórico previo.
4. Proveedor sin compras ni encuestas: Historial de compras 0.0/100, sin presentarlo como evaluación formal.
5. Revisar texto desplegable y desglose, tanto en modo único como por producto; no debe haber columna «Historial /10».
6. Verificar que recomendar/adjudicar conserva resultados y que los importes de proveedor no cambian.

> Las pruebas de renderizado de Odoo requieren instalar/actualizar el módulo en entorno local; las validaciones estáticas no lo sustituyen.
