## 19.0.1.7.1 — Cambio de custodia con destino explícito (07/12/2026)

- Desde el único botón **Solicitud**, motivo **Cambio de custodia**, seleccionar Individual (colaborador) o Uso compartido (ubicación, y opcionalmente responsable autorizado de Almacén). Para la misma ubicación compartida se exige un responsable distinto.
- Una devolución firmada y archivada prepara automáticamente una nueva asignación vinculada en borrador, con las mismas series, registros patrimoniales y enlaces de equipo/compra/activo contable. El usuario envía este borrador por el flujo habitual; no se crean movimientos ficticios ni nuevas custodias antes de firmar.
- Se conservan los expedientes y actas anteriores. Los bienes no seleccionados permanecen bajo su custodia. El nuevo acta de entrega identifica el cambio y la devolución que lo precedió. Validaciones de compañía, responsable, serie, disponibilidad y permisos en servidor; no hay menús ni ACL nuevos.
- Si no puede prepararse el nuevo borrador, queda trazabilidad en Chatter y Almacén puede reintentar desde la devolución finalizada. No se adivinan destinos de cambios antiguos registrados solo en texto.
- Alcance: ruta de devolución + entrega, no acta única con traspaso directo. La recepción parcial antes de firmar sigue pendiente de una implementación independiente. Ver `docs/CAMBIO_CUSTODIA_171.md`.
- Validación estática y pruebas JS realizadas; pruebas ORM de tres escenarios añadidas/ampliadas, pendientes de ejecución en Odoo 19 Enterprise.

### Prueba funcional local

1. Abra una asignación bajo custodia con dos o más series. Pulse Solicitud y elija Cambio de custodia. Seleccione únicamente una serie, tipo de destino y colaborador o ubicación. Registre el motivo.
2. Verifique que la devolución conserva la asignación anterior, los bienes restantes y el destino previsto. Compruebe que un destino de otra compañía o un custodio no autorizado es rechazado.
3. Prepare y confirme la devolución con Inventario nativo; si origen y destino de devolución coinciden, utilice la verificación física ya existente. Registre las firmas de devolución y compruebe el archivo S3.
4. Abra Nueva asignación vinculada. Debe existir exactamente un borrador para las mismas series y el mismo registro patrimonial. Envíe a Almacén y complete traslado, firmas y entrega. Si el destino compartido prevé un responsable, únicamente él puede firmar por Almacén.
5. Verifique el nuevo PDF de entrega por cambio de custodia, el histórico por serie, el registro patrimonial y el equipo de Mantenimiento. Las actas anteriores deben seguir consultables y los otros bienes no deben cambiar.
6. Repita para individual a individual, individual a compartido, compartido a individual, compartido a otro ambiente, y mismo ambiente con otro responsable. Compruebe que reintentar no duplique el borrador.
7. Pruebe un bien dañado, un destino archivado y un bien histórico no conciliado. La devolución debe poder cerrarse, pero no crear una nueva asignación hasta regularizar datos/stock. Si ya se generó un borrador y el destino pierde autorización, debe bloquearse el envío o firma, sin sustituir automáticamente al firmante.

### Limitaciones y decisiones

El cambio reutiliza los dos circuitos firmados existentes. Si el bien ya está en la ubicación final, no se promete un traslado directo entre custodios: se aplica la lógica de retorno y nueva entrega ya validada por el módulo. Para un destino individual se conserva la sede de la nueva salida (la sede de retorno), como en una solicitud individual habitual. La nueva solicitud se deja en borrador para permitir la revisión y envío explícito. Se requiere una serie única y registro patrimonial conciliado. No se amplía el acceso de los solicitantes a Inventario. No se modifican documentos Word históricos. No se realizaron pruebas contra BD, SMTP ni S3 reales.
