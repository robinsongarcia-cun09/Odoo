# Fase inicial de evolución CUN · 19.0.8.19.85

## Alcance incluido
- Eliminación de llamadas externas de IA del proceso `CunProviderDocumentValidator.validate`; mantiene pypdf/PyPDF2, Textract OCR si está configurado, y las reglas deterministas preexistentes.
- Modelo interno `cun.site.receipt` y sus líneas para registrar recepción por sede, con responsable, transferencia opcional, OC, cantidades enviadas/aceptadas y novedades.
- Pantalla de firma autenticada en `/cun/sedes/recibo/<id>` con canvas, enlace y QR nativo por `/report/barcode/` de Odoo. El QR NO constituye firma y no habilita accesos públicos.
- Bloqueo de segunda firma y controles de cantidades, identidad del firmante, PNG y transferencia de destino.

## Restricciones deliberadas (no confundir con completado)
- No se crean asientos, cambios de fondo, reservas presupuestales ni transferencias físicas al firmar. El acta registra evidencia de aceptación documental.
- Las líneas deben prepararse manualmente desde Compras: no se importan automáticamente de transferencias.
- NO se implementan aún: expediente de contrato por requisición, contratos por adjudicatario, generación de varias OC por ganador, bloqueo por proveedor en confirmación, umbral SMMLV, activos fijos enlazados, ni repartos automáticos por sede.
- Firma dibujada de tipo electrónico sencillo: se guarda adjunto con acceso de Odoo. Para exigencia jurídica, antifraude o documentos contractuales, validar con Asesoría Jurídica.
- La URL/QR contiene identificador del acta, sin secreto de autorización. Solo usuario autenticado y designado puede firmar.
- Debe probarse en una copia de la base local antes de instalar en producción.

## Prueba manual en entorno local Odoo 19
1. Respaldar base de datos y addon. Instalar/actualizar módulo desde Aplicaciones.
2. Crear OC de prueba y, si procede, una transferencia interna terminada a ubicación interna de sede.
3. Ir a **Compras > Recepciones en sedes > Nuevo**; completar OC, responsable usuario interno, ubicación y, opcionalmente, transferencia validada. Añadir líneas con productos y cantidades enviadas. Guardar.
4. Abrir registro y pulsar **Abrir y firmar acta** como el responsable; comprobar QR y enlace. Si otro usuario accede, debe recibir 403.
5. Firmar con una cantidad aceptada inferior a la enviada y una novedad. Debe persistir el valor pendiente positivo y estado "Recibida y firmada".
6. Probar aceptar más que enviado, valor negativo, PNG vacío, firmar por segunda vez y transferencia no validada: deben rechazarse.
7. Crear PDF normal y cifrado para el registro del proveedor. El normal debe seguir las reglas existentes y el cifrado debe ser rechazado por las validaciones técnicas. No deben salir llamadas a Gemini/OpenAI.
8. Verificar que facturas, fondos, centros de costos y stock no cambian por el acto de firmar la recepción.

## Requisitos de paso a fase siguiente
- Instalación XML sin errores y menús visibles al usuario de compras.
- Firma, QR, permisos y escenarios parciales validados manualmente en base local.
- La integración automática con movimientos de almacén y la afectación presupuestal requieren diseño y pruebas transaccionales aparte.
