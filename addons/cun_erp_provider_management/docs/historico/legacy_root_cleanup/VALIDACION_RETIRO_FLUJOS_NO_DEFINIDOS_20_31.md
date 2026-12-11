# v19.0.8.20.31 — Retiro de funcionalidades aún no definidas

## Eliminadas del código ejecutable
- Recepción por sede CUN / QR / firma (`cun.site.receipt`, `cun.site.receipt.line`, controlador `/cun/sedes/recibo/<id>`).
- Distribución interna provisional (`cun.stock.distribution`, `cun.stock.distribution.line`).
- Ejecución de fondos por recepción de sede (`cun.site.fund.execution` y campos de fondos en `stock.location`).
- Custodia/asignación de activos por serial (`cun.asset.custody`).
- Menú y acción independientes **Expedientes CUN**. Se conserva **núcleo contractual** (`cun.contract.dossier`, `cun.contract.supplier`) porque es imprescindible para el flujo vigente >45 SMMLV.

## Se conserva expresamente
- **SMMLV anual CUN**, el valor por año y umbral automático >45 SMMLV.
- Contratos individuales, expediente interno para la requisición, acta de inicio, acta de fin y restricciones sobre OC con contrato.
- Aprobaciones, proveedores, ofertas, comparador, adjudicación, OC, facturas, notas crédito y pagos.
- **Recepción nativa de almacén central y firma obligatoria** (`stock.picking`).

## Nota sobre el acta de fin
Se reemplaza la referencia al modelo retirado de acta de sede por el control de recepciones nativas y firmas en almacén central. La recepción final en cada sede todavía no se valida automáticamente hasta que se defina su flujo. No considerar el cierre de contrato equivalente a la recepción firmada de todas las sedes.

## Seguridad de datos y migración
- No se borran tablas ni registros empresariales históricos de sedes, fondos o activos de la base PostgreSQL.
- El script `migrations/19.0.8.20.31/pre-migrate.py` elimina únicamente metadatos técnicos anteriores (menús, acciones, vistas, ACL y secuencia); requiere actualización normal de módulo.
- Hacer respaldo de base de datos y adjuntos antes de actualizar. Probar en local, no producción.

## Pruebas manuales
1. Actualizar sobre copia de prueba y comprobar que no se produce RPC_ERROR.
2. Compras → Configuración → Configuraciones CUN: únicamente **SMMLV anual CUN** del grupo retirado permanece disponible.
3. Comprobar salario 2026 y evaluación del umbral por el **total de la requisición**: por debajo o igual a 45 SMMLV no exige contrato; por encima sí lo exige.
4. Crear o abrir expediente contractual DESDE la requisición, verificar contratos individuales, acta inicial, activación y bloqueo de OC hasta cumplir requisitos.
5. Probar una OC sin contrato y sus recepciones nativas; firma obligatoria antes de validar.
6. Verificar comparador (scrolls), elección del ganador por producto, correo, facturas, notas crédito y tarjetas de seguimiento.
7. Verificar que `/cun/sedes/recibo/<id>` ya no está disponible.
8. Contrato superior a 45 SMMLV: validar que no se cierre si alguna recepción central permanece pendiente o sin firma.
