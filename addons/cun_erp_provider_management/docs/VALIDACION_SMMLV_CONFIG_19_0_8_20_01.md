# Configuración SMMLV CUN — 19.0.8.20.01

## Objetivo
Restaurar el acceso administrativo a Compras > Configuración > Configuraciones CUN > SMMLV anual CUN. No exponer salarios ni multiplicador en la requisición.

## Regla actual
El modelo `cun.minimum.wage` almacena un valor por año. La requisición mantiene año, valor snapshot y umbral de 45; el indicador `cun_requires_contract` se calcula sobre `cun_total_approved_budget` y es verdadero solo si supera 45 SMMLV. Antes de validar adjudicación, el método `action_cun_apply_year_wage` consulta la vigencia y falla explícitamente si falta.

## Pruebas manuales
1. Actualizar el módulo en una base de pruebas.
2. Con un responsable de Compras o administrador, abrir Configuración > Configuraciones CUN > SMMLV anual CUN.
3. Comprobar 2026 = COP 1.750.905 y unicidad por año.
4. Ingresar una vigencia ficticia en una copia de pruebas y comprobar la actualización de la regla contractual en una requisición de esa vigencia.
5. Comprobar que en la vista de requisición no aparecen año, SMMLV, multiplicador ni botón de actualización salarial.
6. Verificar el resultado para valor total inferior, igual y superior a 45 SMMLV.
7. Confirmar que usuarios sin permisos administrativos no pueden editar los salarios.

Advertencia: el cambio solo restaura el menú y sus grupos. No cambia la evaluación contractual existente ni modifica requisiciones históricas.
