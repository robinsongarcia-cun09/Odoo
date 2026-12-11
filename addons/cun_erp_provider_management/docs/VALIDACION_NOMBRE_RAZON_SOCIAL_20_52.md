# CUN Proveedores — Validación de Nombre / razón social — 20.52

Alcance: formulario público `/proveedores/registro/datos-basicos` en Odoo 19.

- Mínimo: 2 caracteres (admite nombres comerciales como `3M`, `LG`).
- Máximo: 160 caracteres, regla propia del portal CUN, **no** restricción global de `res.partner.name`.
- Permite letras con tildes, espacios, números comerciales y signos habituales (`. , & ' ( ) / # ° + -`).
- Rechaza valores sin letras, guiones bajos, signos no admitidos y repeticiones anómalas de 6 o más caracteres iguales.
- Misma regla en navegador (JS) y servidor (Python); atributo HTML `minlength=2`, `maxlength=160`.
- No se alteran las definiciones nativas de `res.partner.name` ni registros existentes o la migración.

## Prueba manual

1. Actualizar addon 20.52 y recargar con Ctrl+F5.
2. Ir al registro, Paso 2 / datos básicos.
3. Intentar `A` (rechazado), `1234567` (rechazado), `AAAAAAA` (rechazado).
4. Intentar `3M`, `María López`, `Servicios Integrales CUN S.A.S.` (aceptados).
5. Intentar más de 160 caracteres (el navegador no permite escribir más y el servidor rechaza si se envía por HTTP directo).
6. Confirmar que otros campos y procesos (bancos/migraciones) siguen sin cambios.

La validación comprueba estructura, no la existencia ni legitimidad registral de la razón social.
