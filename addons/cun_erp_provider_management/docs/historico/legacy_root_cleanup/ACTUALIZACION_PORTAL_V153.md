# v153 - Portal Proveedor CUN estable + Actas con buscador/paginación

Versión: `19.0.8.19.13`

## Objetivo

Corregir el HTTP 500 observado en `/my/proveedor` después de v152 y dejar
el Portal preparado para crecer con más pestañas sin convertir el perfil
en una pantalla interminable.

## Cambios

### Perfil primero

`Perfil proveedor CUN` es siempre la primera pestaña y la pestaña por defecto.

### Carga perezosa

La ruta `/my/proveedor` ya no consulta Actas, Solicitudes, Documentos ni
información tributaria si el usuario no está en esa pestaña. Esto reduce
dependencias y evita que un fallo de una lista secundaria tumbe todo el perfil.

Se usa un nuevo XML ID:

`portal_cun_provider_profile_v153`

para no reutilizar una copia QWeb problemática almacenada de la vista v152.

### Actas

Pestaña `Actas` con:

- Buscar por número de OC o Requisición.
- Filtrar por Pendiente de firma / Firmada.
- Paginación de 8 registros.
- Ver Orden.
- Visualizar PDF.
- Descargar.
- Firmar cuando corresponda.

### Solicitudes de cambio

Incluye buscador, filtro por estado y paginación de 8 registros.

### Compatibilidad

No se altera:

- Cotizaciones.
- Adjudicación.
- Flujo de Orden de compra.
- S3.
- Firma CUN/proveedor.
- Recepción/facturación internas.
- Gestor integral.
