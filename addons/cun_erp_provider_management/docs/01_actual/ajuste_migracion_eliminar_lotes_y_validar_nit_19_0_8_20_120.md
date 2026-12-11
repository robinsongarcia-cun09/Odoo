# CUN — Migración de proveedores: eliminación segura y control de NIT

**Versión:** 19.0.8.20.120  
**Ambiente de validación:** local Odoo 19 Enterprise antes de cualquier despliegue a Odoo.sh.

## 1. Eliminar un lote de prueba

En **Proveedores CUN → Migraciones → lote**, el rol `group_cun_erp_provider_approver` dispone de **Eliminar lote de prueba** mientras el lote permanezca en `draft` o `validated` y no haya importado registros. El botón exige confirmación y elimina solo el lote, el archivo adjunto al campo binario y el detalle de simulación del lote. No elimina proveedores, solicitudes, cuentas bancarias, usuarios Portal ni documentos en S3.

También está habilitada la eliminación estándar desde el listado para ese grupo, con una protección en el servidor (`@api.ondelete`) que impide borrar lotes con importación iniciada, conteos de registros importados/actualizados, líneas importadas/actualizadas o solicitudes de proveedores referenciándolos. La validación y el reinicio de resultados también comprueban esta regla; no se permite revalidar un lote ya importado. Para reintentar, cree un lote nuevo.

### QA mínimo

1. Crear lote en borrador, borrarlo desde su formulario y verificar que desaparece.
2. Validar 4.233 filas sin importar; borrar el lote y verificar que desaparecen el lote y sus líneas, sin cambios en res.partner.
3. Importar un lote pequeño de muestra; verificar que la eliminación por formulario y desde el listado se bloquea.
4. En una importación parcial, comprobar que tampoco se puede borrar/revalidar.
5. Verificar que un usuario sin rol aprobador no tenga la acción de borrado.
6. Verificar la ejecución de la actualización del módulo sobre copia de la base; guardar copia de seguridad antes del despliegue.

## 2. Validación del NIT colombiano

El NIT y su **dígito de verificación (DV)** son conceptos separados. La regla técnica habitual para empresas nacionales es base de **9 dígitos + DV**; el módulo venía admitiendo bases de 9 o 10 dígitos. Una persona natural puede estar inscrita en RUT con un NIT relacionado con su documento de identidad, y han existido identificaciones antiguas de 8 dígitos.

**No ampliar a longitudes arbitrarias sin soporte documental**: un DV matemáticamente correcto **no demuestra** que la DIAN haya asignado el NIT. Para cada valor atípico del histórico debe cotejarse tipo de documento, persona natural/jurídica, número de la casilla 5 del RUT y DV casilla 6. No añadir ceros ni escoger dónde separar DV de forma automática en datos ambiguos.

En esta versión **no se cambia** el validador general de identidades del portal ni la normalización de NIT de la migración (conservación de la regla 9–10 para no introducir identidades erróneas o alterar flujos contractuales y de facturación). El aviso de migración explica la necesidad de revisión documental para casos atípicos. Casos de NIT de persona natural o longitud histórica excepcional deben resolverse en una fase separada con pruebas de facturación electrónica y homologación DIAN.

Fuentes oficiales (consulta 2026-11-26):
- https://normograma.dian.gov.co/dian/compilacion/docs/oficio_dian_13511_2015.htm
- https://normograma.dian.gov.co/dian/compilacion/docs/orden_administrativa_dian_0011_1996.htm
- https://normograma.dian.gov.co/dian/compilacion/docs/resolucion_dian_0032_2021.htm
- https://normograma.dian.gov.co/dian/compilacion/docs/oficio_dian_909585_2021.htm

## 3. Alcance

Archivos modificados: `models/cun_erp_provider_migration.py`, `views/cun_erp_provider_migration_views.xml`, `security/ir.model.access.csv`, `__manifest__.py` y este documento. No se modifican recepciones, devoluciones, evaluaciones, contratos, S3 ni facturación.
