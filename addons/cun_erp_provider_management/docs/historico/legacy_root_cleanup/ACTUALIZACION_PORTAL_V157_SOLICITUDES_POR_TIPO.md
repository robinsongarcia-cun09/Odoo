# v157 - Portal por pestañas + solicitudes independientes por sección

Versión: `19.0.8.19.17`

## Decisión funcional B

Se permite una solicitud activa por cada tipo:

- Categorías.
- Información tributaria.
- Información bancaria.
- Documentos.

Un proveedor puede tener simultáneamente, por ejemplo:

- CUN-CAMB-00006 / Categorías / En revisión.
- CUN-CAMB-00007 / Bancaria / Enviada.
- CUN-CAMB-00008 / Documentos / Borrador.

No se permite crear dos solicitudes activas del mismo tipo.

## Formularios separados

Cada solicitud nueva nace exclusivamente desde su pestaña del Perfil:

- Categorías → formulario exclusivo de categorías.
- Tributaria → formulario exclusivo tributario.
- Bancaria → formulario exclusivo bancario.
- Documentos → formulario exclusivo documental.

La pestaña Solicitudes de cambio queda como historial; ya no crea una solicitud
genérica de múltiples bloques.

Las solicitudes históricas se clasifican automáticamente. Si una solicitud
antigua contenía varios bloques queda marcada como `Solicitud histórica múltiple`
y continúa usando la vista de compatibilidad anterior.

## /my

El inicio del Portal ahora también funciona como pestañas laterales:

- Operación CUN.
- Facturación.
- Mi cuenta.
- Otras operaciones.

El buscador lateral busca opciones en todas las categorías y presenta
resultados sin cambiar las URLs ni permisos originales de Odoo.

## Compatibilidad

No se cambia:

- Cotizaciones.
- Actas.
- S3.
- Órdenes de compra.
- Recepción/facturación internas.
- Gestor integral.
