# v151 — Acta Inicial dentro del flujo de Orden de compra CUN

Versión: `19.0.8.19.11`

## Flujo

`OC confirmada → Pendiente firma CUN → Pendiente firma proveedor → Firmada → Recepción/Factura`

- Nuevo grupo **Firmante de Actas CUN**. Cualquier miembro puede firmar; no se crea actividad a una persona.
- `Gestor integral CUN` hereda esta capacidad como excepción.
- La firma es manuscrita en pantalla y la imagen se almacena en S3.
- El Acta generada, la versión firmada CUN y la versión final viven en S3.
- `Enviar OC CUN` sigue siendo manual y solo se habilita después de firma CUN.
- El correo adjunta OC + Acta firmada CUN y enlaza al Portal para firma del proveedor.
- El proveedor puede firmar en ese momento o más tarde desde **Actas** dentro de su Orden de compra.
- `Recibir` y `Crear factura` permanecen bloqueados también a nivel servidor hasta firma de ambas partes.
- La pestaña se llama **Actas** para admitir nuevas clases de acta posteriormente.

## Sedes

Se elimina el catálogo funcional paralelo **Sedes CUN**. Las CPE usan directamente `hr.work.location` estándar de:

`Empleados → Configuración → Ubicaciones de trabajo`

La migración archiva las ubicaciones creadas por el catálogo antiguo y remapea CPE históricas a una ubicación estándar equivalente cuando la encuentra. No borra históricos.

## Prueba manual principal

1. Crear CPE con una Ubicación de trabajo estándar y completar cotización/adjudicación.
2. Generar y confirmar OC.
3. Verificar pestaña **Actas** y estado `Pendiente firma CUN`.
4. Como miembro de `Firmante de Actas CUN`, firmar en pantalla.
5. Comprobar estado `Pendiente firma proveedor` y habilitación de `Enviar OC CUN`.
6. Enviar OC CUN; revisar que el correo lleve los dos PDF y enlace de firma.
7. Ingresar al Portal proveedor; visualizar/descargar Acta y firmarla.
8. Verificar estado `Firmada`.
9. Confirmar que `Recibir` y `Crear factura` ya funcionan.
10. Antes de la firma final, intentar validar una recepción directamente: debe bloquearse en servidor.
