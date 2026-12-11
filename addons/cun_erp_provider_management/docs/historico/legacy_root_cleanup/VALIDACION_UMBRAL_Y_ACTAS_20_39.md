# CUN / Compras - Validación v19.0.8.20.39

## Alcance
- Se mantiene intacto el SMMLV COP por año; en **Compras > Configuración > SMMLV anual CUN** ahora se configura también **Umbral contrato (SMMLV)** (45.00 por defecto).
- El presupuesto aprobado TOTAL de la requisición se compara con `SMMLV año * umbral año`. Se requiere contrato solo cuando el presupuesto **supera** ese resultado (no cuando es igual).
- En una OC vinculada a requisición solo aparece `Contrato` como check automático y no editable. Si es verdadero, se habilita la pestaña **Actas**.
- En **Actas** se adjunta el PDF de contrato, se elige **Acta Inicial** o **Acta Final** a gestionar y se muestran acciones de firma y envío según su estado. No se cambian los procesos de firma ni de envío ni se fabrican firmas.
- La selección de acta en pantalla NO significa que la otra deja de ser obligatoria: se conservan ambas actas para compras contractuales, tal como exige el flujo 20.38.

## Pruebas manuales
1. En SMMLV anual CUN, comprobar que 2026 conserva el valor COP establecido y el umbral configurado inicialmente en **45.00**. Cambiar a otro umbral (p.ej. 30) en ambiente de prueba y guardar.
2. Crear una requisición NUEVA con presupuesto total exactamente igual al límite: NO debe exigir contrato. Crear otra con presupuesto que supera ese valor: SÍ debe exigirlo. Requiere completar el flujo de adjudicación para aplicar la configuración anual a la requisición.
3. Preparar OC para cada caso: verificar check de Contrato desmarcado/marcado, respectivamente. En OC sin contrato no debe verse la pestaña Actas.
4. En OC con contrato, entrar a **Actas**, cargar un PDF contractual, confirmar OC, elegir Acta Inicial, firmarla con rol autorizado y enviarla al proveedor. Probar el mismo recorrido con Acta Final. Verificar que el PDF se mantiene en la OC, y que los estados evolucionan al completar firma de ambas partes.
5. Comprobar que sin contrato PDF no se confirma la OC contractual; que no se envía OC contractual si las actas obligatorias no están completamente firmadas; que OC sin contrato no exige actas.
6. Comprobar que los registros antiguos conservan su snapshot contractual y las OC ya confirmadas no se reescriben automáticamente por cambiar umbral del año.
7. Usuario de compras sin rol de firmante: puede ver actas y enviar al proveedor después de la firma CUN, pero NO firmar como CUN.

## Limitaciones y seguridad
- El umbral anual es administrable por el grupo de gestores de Compras y administradores definidos en la vista. Modificarlo no altera adjudicaciones ya validadas.
- La validación integrada con Odoo 19 debe ejecutarse en `localhost:1869`; la revisión estática de XML/Python no sustituye una prueba de instalación o UI.
- No se modifican los modelos legados de expediente contractual, la lógica de proveedores, notas crédito, comparador, firma del almacén central ni los permisos de firma.
