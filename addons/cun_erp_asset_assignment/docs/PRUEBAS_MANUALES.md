# Despliegue y pruebas de regresión

## Preparación y actualización funcional (cuando corresponda)

- Odoo 19 Enterprise; verificar archivo de configuración, `addons_path` efectivo, base de pruebas, dependencias, PDF QWeb/wkhtmltopdf, SMTP y contrato S3 de Compras CUN. Usar una sola copia del addon.
- Respaldo de PostgreSQL y filestore antes de actualizar. Reemplazar carpeta, reiniciar Odoo y actualizar **sin desinstalar**. Recargar navegador (`Ctrl+F5`). Si el acceso a Aplicaciones falla por esquema, detener servidor y actualizar desde consola usando el mismo intérprete/configuración y base confirmada, con `-u cun_erp_asset_assignment --stop-after-init`. No crear columnas manualmente.
- Esta entrega funcional requiere actualizar el módulo para aplicar la vista consolidada y el visor de paz y salvo.

## Matriz de regresión vigente

| ID | Escenario | Resultado esperado |
|---|---|---|
| SEG-01 | Usuario sin rol, RR. HH., gestor y admin | Menús y acceso conforme al rol; sin acceso a solicitudes ajenas ni RPC técnico por solicitante. |
| SEG-02 | Solicitante abre acta propia y firma sin Inventario | PDF visible, firma válida; sin 404 ni error stock.picking. |
| SEG-03 | Consulta otra compañía, token ajeno o cambio directo de estado | Bloqueado sin exponer datos. |
| CFG-01 | Varios responsables, ninguno válido, admin no seleccionado | Notificación solo a elegibles, deduplicada; bloqueo si falta responsable; admin sin copia implícita. |
| CFG-02 | Cambiar responsables de almacén | Custodias/actas anteriores intactas; futuras notificaciones actualizadas. |
| CFG-03 | Cambiar sede al configurar ubicación compartida | Mostrar Existencias, sus hijas y ramas internas hermanas (Activos entregados); excluir raíz virtual y otras sedes. Limpiar incompatibles; bloquear selección inválida por ORM. Probar entrega compartida a rama interna hermana. |
| PAN-01 | Panel por compañía/sede/ubicación, buscadores y paginación | Filtros dependientes, indicadores coherentes; sin acceso extra a productos. |
| PAN-02 | Bien comprometido en borrador propio o ajeno | No disponible; Ver solicitud solo si legible; borrador no cuenta como pendiente. |
| PAN-03 | Devolución pendiente y expediente sin quant | Contador de expedientes correcto; enlace al original; filtros coherentes. |
| ASG-01 | Solicitar varias series individuales y cambiar sede en borrador | Limpiar líneas previas y recargar series; impedir series de otra sede por RPC. Ubicación del bien inmediatamente debajo de Sede de origen; destino independiente conservado. |
| ASG-02A | Individual con ubicación compartida de otra sede, o en origen exacto | El colaborador sigue siendo receptor/custodio; notificar sedes implicadas, traslado exacto o comprobación sin traslado, firmar, verificar quant y registro patrimonial, panel y acta. Repetir devolución parcial y total; sin ubicación elegida conservar flujo previo. |
| ASG-02 | Compartido en mismo destino físico o entre dos sedes | Verificación sin traslado ficticio o movimiento nativo exacto; custodio autorizado y solicitante como receptor. |
| ASG-03 | Dos solicitudes simultáneas misma serie; picking cancelado | Solo compromiso válido; reintento sin duplicar movimiento. |
| REC-01 | Solicitar A/B/C y recibir solo B/C | A no recibido conserva motivo, retorna físicamente, se libera si sano; acta y custodia solo B/C. |
| REC-02 | Rechazo total o no comparecencia | Regularizar retorno y cancelar; sin acta firmada de entrega. |
| REC-03 | Rechazo por daño y firma preliminar existente | Bloqueo de nueva asignación; preservar evidencia y exigir nueva firma. |
| FIR-01 | Individual con usuario, sin usuario y archivado; ambos órdenes de firma | Identidad correcta, revisión confirmada, PDF oficial únicamente al completar ambas firmas. |
| FIR-02 | Token vencido, repetido, revocado o revisión antigua | Rechazo, sin firmar expediente incorrecto. |
| FIR-03 | S3 falla y luego se recupera | No formalizar sin PDF definitivo; reintentar sin alterar actas previas. |
| MAIL-01 | Envío, firma, entrega y devolución | Intento poscommit inmediato, logo/colores nativos y destinatarios reales. |
| MAIL-02 | SMTP falla y reintento | Auditoría de error; PDF oficial intacto, copia adjunta verificada; no confundir envío con lectura. |
| DEV-01 | RR. HH. solicita devolución para trabajador distinto | Botón Solicitud accesible; no permiso de recepción física. |
| DEV-02 | Gestor/admin recibe desde original, uno o varios bienes | Modal con referencias de línea válidas, sede y estado individual; sin otra pantalla técnica. |
| DEV-03 | Retorno a otra sede, misma ubicación o serie ausente/reservada | Movimiento nativo exacto o comprobación sin duplicar; bloqueo si no hay evidencia de stock. |
| DEV-04 | Regular/dañado; varios equipos con condiciones distintas | Novedades por línea, bloqueo de dañados, historial consultable. |
| DEV-05 | Devolución parcial y ambas firmas | Durante la devolución, cabecera muestra etapa real y firmas accesibles. Tras ambas firmas y archivo S3, vuelve a Bajo custodia si quedan bienes; conserva acta y estado Devuelto por línea. Si se devuelve el último bien, muestra Devuelto. Repetir en individual y compartido; otra devolución abierta conserva su etapa pendiente. |
| CUS-01 | Cambios individual↔individual/compartido y otro salón | Nuevo destino explícito, devolución firmada seguida de un borrador vinculado con mismas series. |
| CUS-02 | Mismo salón, nuevo responsable; destino pierde autorización | Firma del responsable elegido cuando aplica; no reasignar automáticamente; rechazo de destino inválido. |
| CIE-01 | No devolución por retiro, posterior retorno | Custodia vigente, actividad RR. HH., no paz y salvo ni movimiento ficticio; conservar novedad al recibir después. |
| CIE-02 | Una de varias custodias del empleado sigue abierta | Paz y salvo bloqueado incluso si se cerró el expediente actual. |
| UI-01 | Individual y compartido: consultar devolución, firmar y abrir acta definitiva | Dos pestañas, devolución dentro de Actas e historial, botones operativos conservados, PDF en modal. |
| UI-02 | Generar y volver a abrir paz y salvo; intentar abrir documento ajeno | Modal de Odoo, PDF archivado idéntico, acceso ajeno bloqueado. |
| CIE-03 | Todas las custodias individuales cerradas con actas | PDF paz y salvo S3, SHA-256, emisor; repetir abre el mismo archivo; acceso autorizado. |
| IMP-01 | Carga disponible, individual, compartida y reimportación | Validación previa, custodio correcto, sin duplicar ni cambiar existencias. |
| CON-01 | Vincular activo y devolver/reasignar | Sin asientos/depreciaciones nuevas; acceso solo contable nativo. |

## Pruebas automatizadas y límites

- Python: verificar sintaxis de todos los `.py` (AST/compilación). XML: parsear y validar referencias según manifiesto. CSV: consistencia de encabezados/columnas. Estos controles no garantizan instalación ni permisos ORM.
- `node tests/dashboard_logic_test.mjs`: pruebas de lógica OWL independiente.
- `tests/test_asset_assignment.py`: suite ORM. En base aislada, con dependencias instaladas, ejecutar Odoo con `-u cun_erp_asset_assignment --test-enable --test-tags /cun_erp_asset_assignment --stop-after-init` y configuración/base reales confirmadas. Aislar SMTP, S3 y datos de prueba; no ejecutar en producción.
- La entrega funcional 19.0.1.8.2 incluye validación estática y panel independiente; las pruebas integrales de Odoo Enterprise, wkhtmltopdf, SMTP y S3 reales siguen pendientes.
- Limitaciones a vigilar: topes de lectura del panel en inventarios masivos, retorno con orígenes mixtos, conciliación de custodias históricas, cambio de custodia por devolución + entrega (no acta única), no devolución por operación completa, paz y salvo explícito limitado a custodias individuales registradas. No implementar descuentos automáticos ni inferir stock o responsabilidad a partir de texto ambiguo.
