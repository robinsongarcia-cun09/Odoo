# CUN 20.53 — Nombre y correo del registro público

## Cambio acotado

- Nombre / razón social: 2 a 160 caracteres. Se retiró `maxlength` HTML porque truncaba de forma silenciosa. El usuario puede escribir 161 y recibe error rojo inmediato, contador y botón Siguiente bloqueado. El servidor valida la misma longitud.
- Correo corporativo: máximo 254, usuario máximo 64, reglas de sintaxis para el dominio, subdominios, TLD, caracteres y repetición anómala de letras. Error visible al escribir y bloqueo de avance. El servidor replica controles esenciales.
- Los correos no se verifican por DNS ni se confirma que exista el buzón; validación estructural exclusivamente. Un dominio tipográfico que cumpla las reglas sigue siendo posible: verificación de correo requiere envío de enlace o código.
- No se cambiaron bancos, migraciones ni el flujo de registro.

## Validación manual en localhost:1869

1. Actualiza el addon a 19.0.8.20.53, reinicia Odoo y usa Ctrl+F5 (o `?debug=assets`) para cargar los nuevos assets.
2. En `/proveedores/registro/datos-basicos` ingresa el nombre de 160 caracteres del caso QA. Contador `160 / 160 — Límite alcanzado`; el campo es válido.
3. Agrega `X` para 161 caracteres: aparece `161 / 160` en rojo, error `elimina 1` y el botón Siguiente queda deshabilitado. Al borrar X vuelve a ser válido.
4. Escribe `agsgh@gmail.comaaaaaaaaaaaaaaaaaa` como correo: muestra error debajo del campo sin esperar al envío.
5. Corrige a `agsgh@gmail.com`: desaparece el error.
6. Prueba `compras@empresa.com`, `proveedor@cun.edu.co`, `usuario+ventas@empresa.technology` como válidos.
7. Desactiva JS y envía 161 caracteres o correo con letras repetidas para verificar que Python rechaza (sin datos persistidos).
