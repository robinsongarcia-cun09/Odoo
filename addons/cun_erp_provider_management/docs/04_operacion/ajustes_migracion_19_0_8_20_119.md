# CUN · Migración histórica — ajustes 19.0.8.20.119

Fecha: 2026-11-26. Base: `19.0.8.20.118`.

## Objetivo y alcance

Corregir normalización y carga histórica sin cambiar las reglas del registro público, compras, contratos, facturación, evaluaciones ni AWS S3.

### Ciudades

- Se comparan ciudades por estado y por nombre normalizado (sin acentos, diferencias de mayúsculas y sufijo `D.C.`/`Distrito Capital`).
- Si no existe, **Validar/Simular** registra el nombre pendiente de crear, sin modificar la base de datos.
- Durante **Importar** se busca otra vez y, si sigue sin existir, se crea `res.city` con el estado verificado y se asigna a la solicitud. La creación y la línea de proveedor se ejecutan dentro del mismo `savepoint`: si falla la fila, se revierte su ciudad nueva.
- No se crea país ni departamento cuando faltan: estos siguen sujetos a catálogo. Evita ciudades huérfanas.

### NIT y dígito de verificación

- Solo para la **migración histórica** de documentos NIT: 9 o 10 dígitos base sin DV se convierten a `BASE-DV` usando los factores DIAN módulo 11.
- Ejemplo: `830036940` → `830036940-5`.
- Si ya tiene guion y DV, se respeta el valor y se valida con la regla existente (`stdnum.co.nit`); no se corrige un DV contradictorio silenciosamente.
- Una entrada de **10 dígitos sin guion** se interpreta como base de 10 cifras, no como 9+DV, para evitar ambigüedad. Si el origen enviaba 9+DV sin guion, debe corregirse en la fuente con `BASE-DV`.
- 6, 7, 8, 12 o más cifras no se rellenan con ceros ni se convierten a CC: deben verificarse contra RUT. `NIT + persona natural` y `CC + persona jurídica` siguen reportando inconsistencias.
- El registro de proveedores público sigue exigiendo NIT+DV sin autocompletar.

### Reutilización e idempotencia

- La migración busca por NIT completo, base previa sin DV y NIT unido sin guion. Si hay más de una coincidencia, falla esa fila en lugar de duplicar/escoger otra identidad.
- Solo durante migración, el alta de `res.partner` reutiliza el contacto que pasó la búsqueda segura. El onboarding nativo conserva sus controles.

### Compatibilidad Odoo.sh/local: `vat_co`

- Se guarda el NIT completo `BASE-DV` en `res.partner.vat`.
- Si en esa base existe `res.partner.vat_co`, es `Char` y es escribible, también se guarda `BASE-DV` en ese campo. No hay dependencia ni creación de columnas nuevas en local.
- La localización colombiana puede definir otros campos según versión y módulos instalados; no se intentan escribir campos que no existan.

### Idioma

- Todos los `res.partner` importados/actualizados se guardan en español (`es_CO`, si está activo; de lo contrario `es_419` o `es_ES`, en ese orden).
- Los usuarios Portal creados expresamente también usan el mismo idioma.
- Si no hay un idioma español activo, falla la fila con error explicativo. Active el idioma antes de importar.

### `portal_access`

- `SI` crea o reutiliza el usuario Portal tras controles de unicidad.
- `NO` no crea usuario Portal. **Vacío se interpreta como `NO`**, especialmente para archivos históricos, evitando dar accesos no autorizados.
- Valores distintos a SI/NO/vacío continúan siendo errores.
- Si ya existía usuario Portal en una actualización con `NO`, **no** se desactiva automáticamente: es una operación de seguridad independiente.

### DOCUMENTOS y referencia bancaria

- Se vinculan por `provider_external_id`. Los documentos admitidos: `rut`, `identity`, `bank_reference`.
- Solo se guardan metadatos en Odoo; los archivos siguen en S3 y **no se trasladan ni crean físicamente**.
- Para la referencia bancaria se mantiene la regla actual: `expedition_date` obligatorio y máximo 30 días; la migración no inventa la fecha.
- Si falta un documento, un `s3_key`, o la fecha de referencia bancaria es inválida: la fila queda **Advertencia** por migración incompleta, no se marca como documento válido ni se bloquea exclusivamente por este motivo.
- Si la opción "Validar S3" está desactivada, el proceso no certifica que las claves existan en AWS S3; para QA/producción se recomienda activarla con las credenciales del entorno.
- No se altera la regla documental del onboarding público.

## Diagnóstico del Excel entregado, sin cambiar sus datos

El Excel analizado contiene **4.233** proveedores (`ACTIVO`), **501** filas de categorías, **3.873** filas bancarias y **336** referencias documentales, correspondientes a **102** proveedores. `portal_access` se encuentra vacío en todos los proveedores. También faltan subcategorías para 3.751; banco para 548; 172 tienen más de una fila bancaria; 1.759 no tienen correo; 119 referencias bancarias no informan expedición.

Esta versión corrige errores artificiales de ciudad, DV y Portal vacío. No convierte automáticamente datos incompletos en proveedores válidos ni promete que todos los 4.233 registros puedan importarse. Para las otras inconsistencias, revisar el reporte CSV de auditoría generado fuera del módulo.

## QA antes de Odoo.sh

1. Hacer copia de seguridad del módulo y de la base local.
2. Actualizar addon y, en un **lote nuevo**, ejecutar Validar/Simular sobre el mismo Excel, sin importar todavía.
3. Confirmar NIT `830036940` → `830036940-5`, `BOGOTA D.C.` resuelve `Bogotá` o queda marcada para creación solo al importar; `portal_access` vacío no crea usuarios.
4. Revisar un proveedor sin documentos y uno con `rut`/`identity`: debe conservar advertencias, sin inventar S3 ni fechas.
5. Importar **una muestra limitada en una base de pruebas** con datos completos. Comprobar res.partner, `vat`, `vat_co` si existe, idioma, ciudad, categoría y cuenta.
6. Revalidar/importar la misma muestra y comprobar que reutiliza el mismo partner (sin duplicados).
7. Verificar el portal público, registro ordinario, contratos, S3 y cotizaciones para detectar regresiones.
8. Solo después desplegar en Odoo.sh, sin reutilizar un lote marcado importado o modificar documentos del origen.
