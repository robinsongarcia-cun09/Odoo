> **V19.0.1.6.1:** preparar ubicaciones compartidas y colaboradores responsables mediante ORM. No crear reglas ni candidatos nuevos para el flujo normal; se conservan los existentes. Ver USO_COMPARTIDO_161.md.

# Codex — solo datos y configuración local

**Límite:** Codex inspecciona y prepara datos en `entrepite19_pruebas` mediante ORM o SQL seguro; no modifica código del addon ni crea ZIP.

Objetivo: encontrar sedes CUN reales y configurar sus `stock.warehouse` y ubicaciones disponibles; asignar roles a usuarios de RR. HH./Almacén existentes; buscar productos almacenables con stock, sin exigir compra/factura. Crear borradores de prueba si se autorizó, con colaborador distinto al usuario RR. HH.

No inventar IDs, productos, facturas, quants, compras, seriales o movimientos. No tocar producción. Crear solo datos de configuración idempotentes y autorizados en base de pruebas; registrar IDs creados/reutilizados. El addon gestiona internamente la ubicación técnica de bienes entregados y el vínculo con Mantenimiento.

**Antes de ejecutar scripts ORM:** verificar que la versión instalada del addon sea `19.0.1.3.3` y que el esquema y modelos coincidan. Devolver diagnóstico si no lo está.
