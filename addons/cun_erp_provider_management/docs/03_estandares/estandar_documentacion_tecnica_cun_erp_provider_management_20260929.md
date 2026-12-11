# Estándar obligatorio de documentación técnica — CUN ERP Provider Management

A partir de la versión `19.0.8.19.27`, la documentación técnica nueva o actualizada
que se incorpore a `cun_erp_provider_management` deberá conservar la estructura
institucional utilizada por la **Política de Nomenclatura de Archivos para
Almacenes de Objetos**.

## Estructura documental obligatoria

Cuando aplique al tema documentado, el documento deberá mantener esta organización:

1. Introducción
2. Objetivo
3. Alcance
4. Definiciones
5. Estructura / arquitectura principal
6. Reglas de componentes o prefijos
7. Reglas de objetos / artefactos
8. Diccionario o catálogo controlado
9. Seguridad y cumplimiento
10. Ejemplos
11. Cumplimiento y responsabilidades
12. Revisión y actualización
13. Referencias

La portada debe incluir control de versión, fecha, autor/área y descripción. Al
final debe incluir la tabla de elaborado, revisado y aprobado cuando corresponda.

## Nomenclatura de archivos de documentación

Los nuevos archivos deberán usar nombres en minúsculas, sin espacios, tildes ni
`ñ`, separando palabras con `_`.

Formato recomendado:

```text
{tipo_documento}_{tema}_{modulo}_{yyyymmdd}.{extension}
```

Ejemplos:

```text
documentacion_tecnica_aws_s3_cun_erp_provider_management_20260929.docx
documentacion_tecnica_nomenclatura_cun_erp_provider_management_20260929.docx
plan_pruebas_actas_cun_erp_provider_management_20260929.md
```

## Documentos de referencia dentro del módulo

- `docs/documentacion_tecnica_nomenclatura_cun_erp_provider_management_20260929.docx`
- `docs/documentacion_tecnica_aws_s3_cun_erp_provider_management_20260929.docx`
- `docs/documentacion_tecnica_aws_s3_cun_erp_provider_management_20260929.md`

## Regla para AWS S3

La documentación AWS S3 distingue explícitamente entre:

- comportamiento vigente del código;
- claves heredadas ya almacenadas;
- estándar objetivo obligatorio para nuevas claves;
- pendientes técnicos que requieren desarrollo antes de considerarse implementados.

No se debe documentar una migración o una normalización como implementada si el
código todavía conserva las claves históricas.
