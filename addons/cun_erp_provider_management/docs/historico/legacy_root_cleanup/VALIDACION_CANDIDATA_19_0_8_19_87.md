# CUN Compras — candidata integrada 19.0.8.19.87 (NO certificada en servidor Odoo)

## Principio de compatibilidad
Se mantiene el flujo histórico de adjudicación a **un proveedor** y se añade la modalidad **un ganador por cada producto**; los precios y líneas comerciales de las órdenes iniciales siguen bloqueados. Las órdenes de meses posteriores solo nacen desde un contrato individual activo asociado a un expediente contractual de la requisición. La comparación se llama «Comparación de ofertas».

## Nuevas funciones en esta candidata
- Selector de modalidad en la preparación de adjudicación; en modo por producto cada línea elige una oferta recibida y su precio/impuesto (con precarga al cambiar de proveedor). Validación conjunta del presupuesto y del validador.
- En modo por producto, creación de una OC por proveedor con sus productos. Los proveedores candidatos pueden generar OC borrador con contacto **no aprobado**; la confirmación siempre verifica si el proveedor se encuentra aprobado. La acción «Verificar proveedor aprobado» busca coincidencia por NIT.
- Expediente de contratación por requisición y contratos por proveedor, archivo de acta inicial/final, vigencia, saldos y nuevas órdenes vinculadas a contrato. Una orden sucesiva puede tener líneas comerciales propias; las órdenes iniciales quedan bloqueadas. No se permiten ejecuciones mensuales sin contrato.
- Salario mínimo anual configurable en Compras; se incluye referencia 2026 de 1.750.905 COP, modificable por Compras manager. Cada requisición conserva una copia del monto utilizado.
- Distribución por OC: solicitud de transferencia interna almacén central → sede, validación física en Inventario y acta de sede. El QR solamente abre el aplicativo y la firma es dibujada por responsable autenticado.
- Ejecución **presupuestal CUN auxiliar**: tras firma, registra cantidad aceptada, fondo, centro de costos y valor. **No genera asientos de Contabilidad ni distribución analítica automática.** Los pendientes se conservan, pero un faltante requiere regularización de inventario por un movimiento nativo de Odoo.
- Registro de custodia de activo serializado por sede y empleado, con acta de entrega firmada cargada. **No se automatiza la creación/depreciación del activo contable de `account.asset`** porque depende de la edición y la configuración contable de la instancia.
- La validación documental permanece mediante OCR y reglas Python, sin llamadas obligatorias a IA externa.

## ATENCIÓN antes de instalar
Esta candidata pasó revisiones **estáticas** de Python y XML, pero no es una compilación probada contra un Odoo 19 con todos sus addons y vistas instalados. Puede producir errores de instalación, permisos o interacciones de flujo. Probar únicamente en **copia de respaldo restaurable** de la base local. Nunca instalar directamente en productivo. Conservar el ZIP y respaldo de v19.0.8.19.86.

## Pruebas manuales — qué hacer y qué esperar

### Escenario 0. Preparación
1. Duplicar base de pruebas y asegurar respaldo recuperable.
2. Actualizar lista de aplicaciones e instalar/actualizar este ZIP.
3. Verificar Compras: «Expedientes CUN», «Distribuciones a sedes», «Ejecución de fondos CUN», «Custodia de activos CUN», «SMMLV anual CUN», «Recepciones en sedes».
4. Revisar en «SMMLV anual CUN» 2026: 1.750.905 COP (actualizar para años siguientes). Sin un SMMLV aplicable no debe enviarse adjudicación.

### Escenario A. Un proveedor — flujo conservado
1. Crear requisición ficticia con dos productos y presupuesto suficiente, enviar ofertas y cerrar recepción.
2. Modalidad «Un proveedor para toda la requisición», seleccionar oferta en Comparación de ofertas.
3. Completar datos económicos, justificar, enviar y aprobar.
4. Esperado: **una sola OC inicial**, proveedor y precios correspondientes. No debe haberse convertido automáticamente en modalidad multi.
5. Confirmar y seguir recepción/factura según reglas contractuales, conservar documentos históricos sin modificación.

### Escenario B. Varios ganadores en una requisición
1. Crear requisición nueva con tres productos y dos ofertas recibidas en plazo.
2. Modalidad «Un proveedor ganador por producto»; adjudicar producto 1/3 a proveedor A y producto 2 a proveedor B; asignar precio e impuestos por línea.
3. Enviar y aprobar adjudicación con usuario validador distinto.
4. Esperado: dos **OC en borrador**, A con 2 líneas, B con 1; una única requisición de origen; el total adjudicado no supera presupuesto.
5. Intentar alterar líneas de una OC inicial: debe bloquearse.

### Escenario C. Proveedor nuevo bloquea solo su OC
1. Usar A ya aprobado y B candidato en B.
2. Esperado: OC-A confirmable, OC-B en borrador. Confirmar OC-B antes de aprobar proveedor: error con motivo.
3. Aprobar candidato B por flujo normal de registro CUN, usar «Verificar proveedor aprobado» en OC-B.
4. Esperado: solo se habilita B cuando NIT coincide y proveedor es operativo; A no cambia.

### Escenario D. Umbral, contratos y múltiples OC
1. Crear requisición de **más de 45 SMMLV**, con múltiples adjudicatarios.
2. Abrir expediente, registrar contrato A y B con vigencia, monto y acta de inicio adjunta por proveedor.
3. Intentar confirmar OC sin contrato activo, o con contrato vencido/sin saldo: debe bloquearse.
4. Con A activo, vincular contrato a OC-A y confirmar. B se mantiene independiente.
5. Abrir contrato A → Nueva OC del contrato, agregar líneas manualmente, confirmar si vigencia/saldo suficientes. Verificar que el saldo cambia.
6. Requisición bajo umbral: las OC de adjudicación inicial por proveedor sí se permiten, pero una OC adicional de ejecución mensual debe bloquearse.
7. Registrar acta de fin y cerrar contrato cuando su ejecución/recepciones/facturas cumplen condiciones.

### Escenario E. Transferencia, acta QR y fondo
1. Recepcionar primero en almacén central una OC de 10 equipos (Inventario estándar).
2. Configurar en la ubicación interna de Sede A su fondo CUN y cuenta analítica/centro de costos.
3. Crear «Distribución a sedes»: OC, origen almacén central, destino Sede A, responsable usuario autorizado, 10 unidades.
4. «Crear transferencia» y validar movimientos con seriales cuando aplique; «Preparar acta QR».
5. Escanear QR: debe pedir inicio de sesión si es necesario y mostrar cantidades, no firmar automáticamente. Responsable firma 7 de 10 con novedad; una persona no autorizada recibe 403.
6. Esperado: ejecución de fondo por **7**, 3 pendientes documentados, sin factura ni asiento nuevo, firma única.
7. Verificar el stock físico de las 3 unidades restantes: si no llegaron, registrar corrección o devolución estándar en Inventario; no asumir que el acta reajusta stock automáticamente.

### Escenario F. Activos
1. Verificar que el computador dispone de serial en el lote de Inventario y acta firmada de sede.
2. Crear custodia con serial, sede, empleado y acta de entrega individual firmada.
3. Confirmar, intentar duplicar el serial para otra asignación activa: debe bloquear.
4. Registrar devolución y nueva asignación. La depreciación del activo contable sigue proceso nativo de Contabilidad.

### Escenario G. Regresión
- Portal proveedores, solicitudes aprobadas/rechazadas, emails y reenvíos, enlace seguro, AWS S3, PDF sin contraseña, PDF protegido y corrupto, OCR sin Gemini/OpenAI, comparación PDF editable, selección de un solo ganador, impuestos y totales, actas históricas, recepción y facturación de productos y servicios, derechos de usuario, regresión en CPE00075 y otra requisición histórica no deben perderse.

## Límites de esta candidata
- Requiere **validación real de modelos, vistas, campos y permisos en Odoo 19** antes de considerarse final.
- Contratos jurídicos: actas de inicio/fin son documentos firmados **adjuntados**, no se ha conectado aún la firma contractual al flujo portal bilateral de las actas de OC heredadas.
- El nuevo libro de fondos es **operativo/presupuestal**, no genera por sí solo el asiento contable ni reserva de presupuesto en un módulo financiero externo.
- La custodia de seriales no registra depreciación contable automática.
- Para múltiples OC, pagos y cierres, es necesario revisar casos de reembolso, devolución, adiciones contractuales y facturación repetida en pruebas end-to-end.
