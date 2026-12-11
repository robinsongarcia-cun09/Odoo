# CUN · Validación de direcciones (v19.0.8.20.51)

## Alcance

Formulario público de registro de proveedores, paso «Datos básicos» (`/proveedores/registro/datos-basicos`). Se aplican validaciones espejo en JavaScript y Python, y la dirección se revisa de nuevo al finalizar el registro.

- `street` (Dirección): obligatoria, **8–160 caracteres**.
- `street2` (Complemento): opcional, si se diligencia **3–100 caracteres**.
- Solo se admiten letras Unicode, números, espacios y puntuación habitual de direcciones colombianas (`# . , / - º ° ª ' ’ ( ) –`).
- La dirección debe contener al menos dos letras y dos componentes alfanuméricos. Se rechazan seis caracteres idénticos consecutivos y tres signos iguales consecutivos.
- No se exige el prefijo Calle/Carrera ni número de puerta: se aceptan rutas, veredas, fincas, manzanas, etc.
- Se mantienen sin alteraciones los catálogos y comprobaciones de departamento y ciudad.

**Importante:** la validación comprueba plausibilidad básica de formato; no confirma que exista la dirección. Esto requeriría un proveedor externo de normalización/geocodificación y una política para direcciones rurales.

## Pruebas manuales en local

1. Actualiza el addon a la versión 19.0.8.20.51; recarga los recursos del navegador (Ctrl+F5).
2. Entra a `/proveedores/registro/datos-basicos` con una sesión de prueba.
3. Introduce `6$%$%%%%555555$$$$$$` como Dirección. **Esperado:** aparece error y no permite seguir.
4. Introduce `Calle 80 # 102-15` y luego `Vereda El Carmen` y `Km 4 vía Chía, Finca El Roble`. **Esperado:** el campo acepta estas formas urbanas y rurales.
5. Introduce una dirección de 161 caracteres. **Esperado:** el navegador limita a 160, y el servidor rechazaría un POST manipulado de más de 160.
6. En Complemento, prueba `&/))(()`, `A` y 101 caracteres. **Esperado:** rechazo; `Apto 301` y un complemento vacío se aceptan.
7. Desactiva JavaScript o envía un POST malformado a datos básicos con el CSRF de una sesión de pruebas. **Esperado:** aparece error de servidor y la etapa no progresa.
8. Repite con un expediente de prueba que ya estaba en etapas posteriores antes de actualizar. **Esperado:** la finalización vuelve a comprobar la dirección guardada y la rechaza si es inválida.

## Archivos modificados

- `services/provider_field_validation.py`
- `static/src/js/provider_registration.js`
- `views/provider_public_templates.xml`
- `controllers/provider_registration.py`
- `tests/test_cun_provider_field_validation.py`
- `__manifest__.py` (versión).

No se modifican bancos, cuentas bancarias, migraciones, facturación ni aprobaciones. No añade dependencias de servicios externos.
