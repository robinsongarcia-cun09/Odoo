# CUN 19.0.8.20.55 — Ayudas contextuales

## Alcance
- El texto de ayuda fijo bajo los campos se traslada al signo (?) junto a su etiqueta, en Validación, Datos básicos y Datos bancarios.
- Los contadores de caracteres permanecen visibles pero compactos, en la misma fila de la etiqueta.
- Los errores por campo y el resumen de validación siguen apareciendo cuando hay errores.
- Sin cambios a reglas del servidor, integración, modelos, bancos o migraciones.

## Pruebas manuales
1. Actualizar el módulo y recargar con Ctrl+F5.
2. Pasar el cursor o enfocar con Tab el signo (?) de Número de documento, Nombre, Correo, Dirección y Número de cuenta: debe verse el texto contextual.
3. Verificar que ya no aparecen párrafos de ayuda bajo cada entrada y que los contadores están junto a sus etiquetas.
4. Ingresar más de 160 caracteres en el nombre y un correo inválido. Pulsar Siguiente: debe señalar el campo incorrecto sin bloquear silenciosamente.
5. En dispositivos táctiles, pulsar el signo de interrogación: la ayuda debe poder verse al recibir foco.
