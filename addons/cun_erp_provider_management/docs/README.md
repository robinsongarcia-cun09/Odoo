# Documentación — CUN ERP Provider Management

Versión del módulo: `19.0.8.20.137`

## Fuente vigente

Leer primero:

```text
01_actual/documentacion_actual_cun_erp_provider_management_20261006.md
```

Es la fuente funcional y técnica principal del estado actual del addon.

## Estructura autorizada

```text
docs/
├─ README.md
├─ 01_actual/
├─ 02_aws_s3/
├─ 03_estandares/
├─ 04_operacion/
├─ evidencias/
└─ historico/
```

- `01_actual/`: **un único documento vigente**.
- `02_aws_s3/`: documentación crítica de AWS S3 y ejemplos de entorno.
- `03_estandares/`: nomenclatura y estándar documental.
- `04_operacion/`: migraciones, SQL y scripts operativos.
- `evidencias/`: capturas y validaciones.
- `historico/`: material anterior conservado únicamente para trazabilidad.

## Regla obligatoria para próximas versiones

**No crear documentación versionada en la raíz de `docs/`.**

Queda prohibido volver a acumular allí archivos del tipo:

```text
ACTUALIZACION_Vxxx.md
HOTFIX_Vxxx.md
actualizacion_portal_proveedores_vxxx.md
01_DOCUMENTACION_..._vxxx.docx
sql/
scripts/
examples/
```

Cada entrega debe actualizar el único documento de `01_actual/`. Si un documento
por versión debe conservarse por auditoría, pertenece exclusivamente a
`historico/`; nunca se duplica en la raíz.

## Limpieza al actualizar sobre una carpeta existente

Windows/7-Zip no elimina archivos antiguos cuando se extrae una versión nueva encima de la carpeta del addon. Por eso un `.md` viejo puede seguir apareciendo aunque ya no exista en el ZIP actual.

Desde cualquier ubicación, ejecutar:

```powershell
D:\ODOOENTREPITE19\python\python.exe D:\ODOOENTREPITE19\server\cun_addons\cun_erp_provider_management\tools\cleanup_docs_structure.py
```

El script **no borra documentación**: mueve cualquier archivo o carpeta sobrante de la raíz de `docs/` a `docs/historico/legacy_root_cleanup/` y cualquier documento vigente anterior que haya quedado acumulado en `docs/01_actual/` a `docs/historico/legacy_current_cleanup/`. En `01_actual/` conserva exclusivamente el archivo enlazado por este README.

Después validar:

```powershell
D:\ODOOENTREPITE19\python\python.exe D:\ODOOENTREPITE19\server\cun_addons\cun_erp_provider_management\tools\validate_docs_structure.py
```

La ruta correcta del validador es la del addon; no es `D:\ODOOENTREPITE19\tools`.
