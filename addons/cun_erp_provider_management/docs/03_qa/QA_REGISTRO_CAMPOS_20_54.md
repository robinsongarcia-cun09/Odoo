# QA — Formulario público de proveedores CUN — 19.0.8.20.54

## Alcance

Se corrigió el flujo de validación del registro público; no se modificaron los catálogos bancarios, importaciones, modelos de proveedores ni datos existentes.

### Hallazgos resueltos

1. En `Datos básicos` se muestra ayuda de caracteres/formato permitido por campo, incluida ayuda para los 3 selectores obligatorios.
2. Se agregaron contadores visibles de caracteres para Nombre/razón social, Correo, Teléfono, Dirección, Complemento, Código postal, Número de cuenta y Nombre del titular. Se retiraron los `maxlength` que recortaban silenciosamente sin aviso en estos controles. Las restricciones siguen en el servidor.
3. El botón `Siguiente: Categorías` permanece accionable. Si hay errores, se muestra un resumen, se resaltan los campos afectados y el foco se dirige al primero. El formulario no se envía hasta corregirlos. Se aplica el mismo mecanismo de diagnóstico a los pasos con `data-cun-required-step-form` del asistente.
4. El servidor responde con errores asociados a los selectores Sector económico, Departamento y Ciudad cuando falten o sean inválidos.

## Pasos de prueba (localhost:1869)

1. Actualizar el módulo a `19.0.8.20.54`. Reiniciar Odoo y cargar el portal con Ctrl+F5 o en una ventana privada.
2. En `/proveedores/registro/datos-basicos`, verificar ayudas y contadores debajo de los campos de texto.
3. Escribir 161 caracteres en Nombre/razón social. Esperado: `161 / 160`, mensaje de exceso y borde rojo. No debe enviar al intentar continuar.
4. Escribir `compras@empresa.com` y después `compras@empresa.comaaaaaaaaaa`. Esperado: válido para el primero y error visible para el segundo.
5. Escribir `6$%$%%%%555555$$$$` en Dirección. Esperado: rechazo por formato.
6. Dejar Sector económico vacío y completar los demás campos. Pulsar `Siguiente: Categorías`. Esperado: botón accionable, resumen de errores con `Sector económico` y foco en ese selector. Igual para Departamento y Ciudad.
7. Corregir todos los campos (ej.: nombre `Servicios CUN S.A.S.`, correo `compras@empresa.com`, teléfono `3102902233`, dirección `Calle 80 # 102-15`, sector/departamento/ciudad válidos). Esperado: el envío conduce a Categorías, si la identidad y el correo no tienen conflictos con registros existentes.
8. En Información bancaria, exceder 30 dígitos en cuenta y 160 caracteres en titular; verificar aviso visible, contador y bloqueo explicado al intentar avanzar.
9. Revisar que todos los mensajes desaparecen tras corregir cada campo y que las validaciones del servidor siguen actuando cuando se omite JavaScript.

## Validaciones automatizadas realizadas

- Verificación sintáctica JavaScript `node --check`.
- Casos aislados de reglas de campos JavaScript y Python.
- Caso simulado del botón, resumen, foco y envío con errores/campos corregidos.
- Verificación sintáctica de archivos Python y estructura XML.
- Integridad del ZIP.

**Pendiente:** prueba de instalación y de navegación real sobre la base de datos Odoo del usuario.
