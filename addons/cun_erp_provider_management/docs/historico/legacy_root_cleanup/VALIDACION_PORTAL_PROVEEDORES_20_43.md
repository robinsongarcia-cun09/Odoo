# Portal Proveedores CUN — correcciones QA 19.0.8.20.43

## Fuente
- PDF «Bugs Odoo Portal Financiero» aportado por QA (5 páginas).
- Capturas finales en dev.odoo.com y documentos en `localhost:1869`.
- Validación de reglas en código 20.42 previa al parche.

## Errores que se corrigen
1. **Registro final bloqueado por Agente IA**: el código había dejado requisitos `ai_agent_used` en portal, aunque el validador actual ejecuta OCR y reglas locales. Se reemplaza por `content_validation_state == valid` en ambas validaciones (portal y servidor).
2. **Nombre bancario no evaluado**: el controlador omitía `bank_name`, además de `person_type` y `country_code`; ahora se completa contexto. Se mantiene un error cuando no coincide con el banco elegido, para no aceptar cualquier PDF.
3. **Cambio de persona natural a jurídica**: si cambia identidad, tipo o documento, se reinicia la solicitud temporal y se limpian archivos anteriores en S3, sin tocar registros históricos enviados.
4. **Errores del formulario**: controles de longitud y formato, errores por campo y validación repetida del lado del servidor.
5. **Catálogo de bancos**: se amplía la lista inicial para facilitar selección, se ordena alfabéticamente con `order='name'` y no se borran relaciones existentes. La lista oficial de la SFC debe verificarse periódicamente por administración.
6. **Documentos históricos**: un RUT anterior a los formatos recientes no se rechaza por falta de marcadores modernos si el emisor, NIT/DV y nombre coinciden. Se mantiene revisión humana de autenticidad. Identidad reconoce también cédulas digitales y amarillas actuales; las históricas sin vigencia no deben aceptarse como originales vigentes.

## Alcance y precauciones
- La validación local **no es una certificación de autenticidad**, ni consulta documentos originales a DIAN, Registraduría o bancos. Los escaneos ilegibles o de muchas páginas pueden quedar observados: nunca se aprueban automáticamente.
- Certificación bancaria CUN: fecha máxima de 30 días y coherencia de banco, titular, número de cuenta y tipo. El banco **DAVIbank** antes llamado **Scotiabank Colpatria** no es el mismo que Davivienda.
- Los PDF de pruebas anteriores usaban `BANCO LABORATORIO CUN`, entidad ficticia que no coincide con bancos reales seleccionables. Además llevan marca explícita de DOCUMENTO FICTICIO: esta versión los rechaza para impedir que se hagan pasar por documentos oficiales. Para QA hay que usar documentos reales autorizados por sus titulares (en un entorno aislado) o mocks en pruebas unitarias sin crear un proveedor real.
- **Las capturas muestran servidores diferentes:** dev.odoo.com y `localhost:1869`. Actualizar solo local no repara el otro.
- Las nuevas reglas aplican a futuras cargas. Documentos históricos `observed` necesitan revalidación o revisión humana; **no** se altera automáticamente la base de datos.

## Guía de pruebas manuales en Odoo 19
| ID | Acción | Resultado esperado |
| --- | --- | --- |
| QA-01 | Persona natural, rellenar hasta Documentos, volver a Validación y cambiar a jurídica | Datos anteriores vacíos y sin PDF ni datos bancarios reutilizados |
| QA-02 | Nombre con tildes, S.A.S. o dígitos comerciales | Permite nombres legítimos, muestra error por símbolos inválidos |
| QA-03 | Teléfono excesivo, correo inválido, postal con letras | Mensaje junto al campo; no avanza |
| QA-04 | Bancos listados | Orden alfabético, sin duplicar código externo ni eliminar cuentas previas |
| QA-05 | Banco seleccionado «DAVIbank» con certificado «Scotiabank Colpatria» histórico con fecha y datos correctos | Coincide por alias (el plazo CUN de 30 días sigue aplicando) |
| QA-06 | Seleccionar «Banco de Bogotá», adjuntar certificado «Bancolombia» | Rechazo motivado por banco diferente |
| QA-07 | RUT anterior a 2025 que mantiene razón social y NIT/DV válidos | No se exige reexpedición por ausencia de marcadores nuevos; queda señal histórica |
| QA-08 | RUT con NIT/DV o razón social diferente | Rechazo; ningún PDF aleatorio puede reemplazarlo |
| QA-09 | Escaneado sin OCR, PDF cifrado o incompleto | Se observa/rechaza, sin omitir validación |
| QA-10 | Cargar los tres PDF `valid`, aceptar términos y finalizar | No requiere `ai_agent_used`, crea solicitud si los demás datos son válidos |
| QA-11 | Intentar enviar solicitud desde backoffice con documentos `valid` | Se aplica regla local, no se exige IA |
| QA-12 | Actualizar el módulo local y repetir en dev.odoo.com | Confirmar misma versión de módulo en ambos antes de comparar resultados |

## Referencias oficiales
- DIAN RUT indefinido, cambios 2025: https://www.dian.gov.co/Prensa/Paginas/NG-Comunicado-de-Prensa-001-2025.aspx
- Registraduría formatos vigentes: https://registraduria.gov.co/-Cedula-de-ciudadania-digital-1337-.html
- Registraduría formatos obsoletos: https://registraduria.gov.co/-Cedula-de-ciudadania-amarilla-con-hologramas-1341-.html
- SFC lista entidades vigiladas: https://www.superfinanciera.gov.co/publicaciones/61694/
- Cambio Scotiabank a DAVIbank (Cámara de Comercio): https://cdn.aglty.io/scotiabank-colombia/Colpatria/pdf/acerca-de/inversionistas/camara-de-comercio.pdf
