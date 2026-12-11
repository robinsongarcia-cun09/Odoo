# Migración de proveedores CUN

## Objetivo

Migrar proveedores históricos del Portal Financiero a Odoo sin obligarlos a pasar nuevamente por el onboarding público.

## Formatos soportados

- XLSX.
- XML validado contra XSD.

## Excel

El libro se formaliza con cuatro hojas:

1. `PROVEEDORES`
2. `CATEGORIAS`
3. `BANCOS`
4. `DOCUMENTOS`

No se transportan contraseñas.

## Estados

Solo se importan registros cuyo estado de origen sea `ACTIVO`.

## Portal

Para `portal_access = SI`:

- conservar `portal_login`;
- crear/reutilizar usuario Portal;
- no enviar campaña de invitación;
- no migrar contraseñas;
- primer acceso o contraseña olvidada usa el restablecimiento estándar de Odoo.

## Proveedor existente

La clave funcional principal es el VAT/documento normalizado.

Si ya existe `res.partner`, se reutiliza y actualiza; no se duplica silenciosamente.

## Documentos

Los PDF siguen físicamente en S3.

El archivo de migración aporta:

- `s3_key`;
- bucket;
- filename;
- fecha de expedición cuando corresponda.

Odoo guarda metadata y genera enlaces temporales mediante la API S3.

## Trazabilidad

Cada migración debe conservar:

- lote `MIG-CUN-xxxxx`;
- archivo;
- formato;
- fecha;
- usuario;
- resultado por proveedor;
- ID externo;
- contacto creado/reutilizado;
- solicitud histórica aprobada;
- usuario Portal;
- advertencias y errores.

En el chatter del contacto debe constar que fue migrado, el lote y el sistema origen.

## Importación parcial

La simulación separa válidos, advertencias, errores y omitidos.

Al ejecutar se procesan los válidos de forma independiente. Un proveedor inválido no debe revertir los importados correctamente.

## Estado actual

La infraestructura de migración existe en el addon. El arranque de Odoo fue recuperado en `19.0.7.0.1` corrigiendo el uso de una API eliminada de Odoo 19.

La siguiente prueba funcional es:

1. abrir `Proveedores CUN > Migraciones`;
2. crear lote;
3. cargar la plantilla XLSX;
4. ejecutar `Validar / Simular`;
5. revisar resultados;
6. solo después ejecutar la importación.

## Reutilización de solicitud CUN existente

Para proveedores históricos ya existentes, la migración reutiliza una solicitud
CUN `Aprobada` cuando coincide:

- tipo de identificación;
- VAT/documento normalizado;
- país.

El correo puede cambiar y no forma parte de la identidad primaria de esta regla.

Si existe una solicitud todavía en trámite (`Borrador`, `Enviada`,
`En revisión` o `Error de sincronización`), la línea se reporta como conflicto
y no se transforma automáticamente a Aprobada.

## Unicidad de correo y Portal

Regla CUN:

`1 proveedor CUN = 1 correo único`.

La simulación bloquea:

- correo repetido entre filas del archivo;
- correo utilizado por otro contacto;
- correo asociado a otra solicitud CUN activa/aprobada;
- `portal_login` repetido entre filas;
- login/email de `res.users` asociado a otro partner.

Para el mismo VAT/proveedor se permite conservar su correo actual o cambiarlo
por uno nuevo únicamente cuando el nuevo correo/login está libre.

La misma validación se repite al momento de Importar.


## Evidencia XLSX — MIG-CUN-00002

Después de aplicar la regla de unicidad de correo y revalidar el lote:

```text
Total: 2
Válidos: 1
Advertencias: 1
Errores: 0
Omitidos: 0
```

`PF-000001` aparece como `Actualizar / Válido` porque ya fue creado en la
primera ejecución.

`PF-000002` aparece como `Actualizar / Advertencia` únicamente por documentos
faltantes; no existe un conflicto de correo/login.

La captura se conserva en:

`docs/evidencias/2026-08-24_migracion_xlsx_revalidada_v36.png`


## Cierre de prueba XLSX — MIG-CUN-00002

Prueba manual completada:

```text
[x] Simular
[x] detectar Crear/Actualizar
[x] importación parcial controlada
[x] revalidación
[x] control correo/login
[x] idempotencia
[x] actualización de proveedor existente
[x] advertencias no bloqueantes
[x] estado final Importado
[x] 0 errores
```

Resultado final:

```text
Importados: 0
Actualizados: 2
Errores: 0
Omitidos: 0
```

La prueba XLSX queda cerrada funcionalmente.


## Validación XML/XSD — MIG-CUN-00003

Prueba manual completada:

```text
[x] archivo XML cargado
[x] validación XSD
[x] 2 proveedores detectados
[x] 1 válido
[x] 1 advertencia
[x] 0 errores
[x] 0 omitidos
[x] proveedores existentes detectados como Actualizar
[x] advertencia documental conservada
[x] simulación sin modificar datos
```

Pendiente:

```text
[ ] Importar válidos
[ ] verificar actualización idempotente
[ ] cerrar prueba XML
```


## Cierre XML/XSD — MIG-CUN-00003

Resultado final:

```text
[x] XML cargado
[x] XSD válido
[x] simulación correcta
[x] importación correcta
[x] 2 proveedores actualizados
[x] 0 errores
[x] idempotencia
[x] correo/login único
[x] advertencia documental conservada
```

Estado final:

```text
Importado
```

La fase de Migración queda cerrada funcionalmente en ambos formatos:

```text
XLSX
XML + XSD
```


## Ajustes de calidad de datos (19.0.8.20.119)

Ver [ajustes_migracion_19_0_8_20_119.md](ajustes_migracion_19_0_8_20_119.md): normalización DIAN del NIT histórico, ciudad sin registro, español, `vat_co` opcional, acceso Portal vacío seguro y documentos históricos.
