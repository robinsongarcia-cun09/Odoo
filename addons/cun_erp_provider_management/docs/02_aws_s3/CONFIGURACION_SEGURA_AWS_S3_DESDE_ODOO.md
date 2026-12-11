# Configuración segura de AWS S3 desde Odoo 19 — CUN

## 1. Objetivo

El addon `cun_erp_provider_management` permite administrar AWS S3 desde Odoo sin guardar las credenciales AWS en texto plano.

Pantalla:

```text
Ajustes
→ Integraciones CUN
→ Almacenamiento AWS S3 CUN
```

También existe acceso operativo:

```text
Proveedores CUN
→ Configuración
→ Almacenamiento AWS S3 CUN
```

El segundo acceso permite que el rol específico de S3 no tenga que recibir permisos generales de Administrador del sistema.

## 2. Rol de seguridad

Grupo:

```text
Administrador AWS S3 CUN
```

Solo usuarios con ese grupo pueden:

- abrir la configuración S3;
- reemplazar credenciales;
- eliminar credenciales administradas;
- ejecutar `Probar conexión`.

Para asignarlo:

```text
Ajustes
→ Usuarios y empresas
→ Usuarios
→ seleccionar usuario
→ Derechos de acceso
→ Proveedores CUN / Integraciones AWS CUN
→ Administrador AWS S3 CUN
```

No asignar este grupo a usuarios funcionales que no administren infraestructura/integraciones.

## 3. Qué es CUN_CREDENTIALS_MASTER_KEY

`CUN_CREDENTIALS_MASTER_KEY` **NO es una credencial de AWS**.

AWS entrega, según el esquema actual:

```text
AWS_S3_BUCKET
AWS_ACCESS_KEY_ID
AWS_SECRET_ACCESS_KEY
AWS_REGION
AWS_SESSION_TOKEN  # solo si aplica
```

La CUN crea internamente:

```text
CUN_CREDENTIALS_MASTER_KEY
```

Su única función es cifrar/descifrar las credenciales AWS almacenadas en PostgreSQL.

Flujo:

```text
Secret Access Key escrita por administrador
→ cifrado Fernet con CUN_CREDENTIALS_MASTER_KEY
→ PostgreSQL guarda ciphertext
→ Odoo necesita conectarse
→ descifra solo en memoria
→ boto3
→ AWS S3
```

La master key nunca se guarda en PostgreSQL ni en una pantalla de Odoo.

## 4. Generar la clave maestra LOCAL

Usar exactamente el Python que ejecuta Odoo.

Entorno actual:

```powershell
D:\ODOOENTREPITE19\Python\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

El comando devuelve una cadena similar a:

```text
xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx=
```

Ese valor es la master key local.

No compartirlo por correo, chat, Git ni documentación.

### launch.json local

En el `launch.json` actual se conserva `PYTHONPATH` y `LANG` y se agrega únicamente:

```json
"env": {
    "PYTHONPATH": "D:\\ODOOENTREPITE19\\server\\odoo\\extraAddons",
    "LANG": "en_US.UTF-8",
    "CUN_CREDENTIALS_MASTER_KEY": "VALOR_GENERADO_LOCALMENTE"
}
```

Después:

```text
detener Debug
→ iniciar nuevamente Odoo
```

Odoo solo lee la variable al iniciar el proceso.

## 5. Producción — generar una clave DIFERENTE

No reutilizar la clave local en producción.

En el servidor de producción, usando el Python/venv real de Odoo:

```bash
/opt/odoo/venv/bin/python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

La ruta `/opt/odoo/venv/bin/python` es un ejemplo. Infraestructura debe usar el ejecutable real.

Guardar el resultado en el mecanismo seguro del entorno:

- Secret Manager;
- variable protegida del contenedor;
- systemd `EnvironmentFile`;
- secret de Kubernetes;
- vault corporativo.

Ejemplo systemd:

```ini
[Service]
Environment="CUN_CREDENTIALS_MASTER_KEY=VALOR_PRODUCCION"
```

Mejor aún, si infraestructura usa archivo protegido:

```text
/etc/odoo/cun-secrets.env
```

```dotenv
CUN_CREDENTIALS_MASTER_KEY=VALOR_PRODUCCION
```

y:

```ini
[Service]
EnvironmentFile=/etc/odoo/cun-secrets.env
```

Permisos sugeridos:

```bash
sudo chown root:odoo /etc/odoo/cun-secrets.env
sudo chmod 640 /etc/odoo/cun-secrets.env
```

## 6. Configurar las credenciales AWS en Odoo

Con la master key ya cargada y Odoo reiniciado:

```text
1. Asignar rol Administrador AWS S3 CUN.
2. Abrir Almacenamiento AWS S3 CUN.
3. Método:
   Credenciales administradas en Odoo.
4. Configurar:
   - Bucket
   - Región
   - Duración URL temporal
5. Pulsar:
   Configurar / reemplazar credenciales.
6. Escribir:
   - AWS Access Key ID
   - AWS Secret Access Key
   - AWS Session Token, si aplica
7. Cifrar y guardar.
8. Pulsar:
   Probar conexión.
```

La pantalla nunca vuelve a mostrar el secreto. Solo conserva una pista del Access Key:

```text
********ABCD
```

## 7. Qué valida Probar conexión

Se crea un objeto técnico temporal:

```text
_cun_healthcheck/odoo_<uuid>.txt
```

y se valida:

```text
PUT    → escritura
GET    → lectura
DELETE → eliminación
HEAD   → confirma que ya no existe
```

El archivo técnico se elimina al terminar.

Resultado esperado:

```text
Conexión AWS S3 correcta.
Escritura, lectura y eliminación verificadas.
```

## 8. IAM Role / cadena estándar de boto3

La pantalla también soporta:

```text
IAM Role / cadena estándar AWS del servidor
```

En ese modo Odoo no usa las credenciales cifradas.

`boto3` obtiene las credenciales mediante su cadena normal:

- IAM Role de EC2/ECS;
- credenciales del contenedor;
- AWS profile;
- variables AWS del entorno.

Bucket, región y duración de URL pueden continuar administrándose desde Odoo.

Este modo es el preferido cuando infraestructura lo soporte.

## 9. ¿Qué pasa si cambia una credencial AWS?

No se modifica código.

```text
Almacenamiento AWS S3 CUN
→ Configurar / reemplazar credenciales
→ ingresar nueva Access/Secret
→ Cifrar y guardar
→ Probar conexión
```

No es necesario actualizar el addon.

## 10. ¿Qué pasa si cambia o se pierde la master key?

La master key no debe rotarse como si fuera una credencial AWS normal.

Si cambia, el ciphertext antiguo ya no puede descifrarse.

Procedimiento de recuperación:

```text
1. configurar nueva CUN_CREDENTIALS_MASTER_KEY en el servidor;
2. reiniciar Odoo;
3. abrir Almacenamiento AWS S3 CUN;
4. Configurar / reemplazar credenciales;
5. volver a introducir las credenciales AWS vigentes;
6. Probar conexión.
```

Los archivos existentes en S3 no se pierden. Sus `storage_key` siguen siendo válidas.

La pérdida de la master key afecta únicamente la posibilidad de descifrar las credenciales guardadas anteriormente.

## 11. Datos almacenados

PostgreSQL:

```text
bucket
región
duración URL
Access Key cifrada
Secret Key cifrada
Session Token cifrado, si aplica
pista de Access Key
fecha/usuario de última actualización
estado de prueba
```

Nunca se almacena:

```text
CUN_CREDENTIALS_MASTER_KEY
PDF físico
Secret Key en texto plano
```

## 12. Relación con el proyecto principal

Esta configuración es una subfase técnica.

No modifica el flujo principal:

```text
Requisición
→ aprobación
→ Cotizador Round-Robin
→ invitaciones
→ propuestas
→ comparación
→ ganador
→ proveedor/onboarding cuando aplique
→ RFQ
→ Orden de compra
```

Después de validar S3, el trabajo continúa desde Q2B/Q2C sin rediseñar lo ya construido.


## 13. Dependencias Python: boto3 y cryptography

Desde `19.0.8.11.1` estas librerías **NO se declaran como
`external_dependencies` en el `__manifest__.py`**.

Motivo:

```text
external_dependencies en manifest
→ Odoo verifica la librería al actualizar el addon
→ si todavía no está instalada
→ bloquea completamente la actualización del módulo
```

Eso no es conveniente para este proyecto porque la instalación de librerías
pertenece al ambiente de ejecución de Odoo, no a los datos del addon.

El addon puede actualizarse y la pantalla de S3 puede abrir. Al usar S3,
el servicio valida si las dependencias están disponibles y muestra un error
funcional entendible si falta alguna.

### Desarrollo Windows

Instalar usando exactamente el Python configurado en `launch.json`:

```powershell
D:\ODOOENTREPITE19\Python\python.exe -m pip install boto3 cryptography
```

Verificar:

```powershell
D:\ODOOENTREPITE19\Python\python.exe -c "import boto3, cryptography; print('OK')"
```

### Producción con script `.sh`

La producción debe instalar las librerías dentro del mismo virtualenv que
ejecuta Odoo.

Ejemplo:

```bash
/opt/odoo/venv/bin/python -m pip install \
  "boto3>=1.34,<2" \
  "cryptography>=42,<48"
```

El repositorio incluye:

```text
docs/02_aws_s3/examples/start_odoo_prod_with_s3.sh.example
docs/02_aws_s3/examples/cun-secrets.env.example
```

El `.sh` de producción debe:

```text
1. usar el Python/venv real de Odoo;
2. garantizar boto3 y cryptography;
3. cargar CUN_CREDENTIALS_MASTER_KEY desde un secreto externo;
4. validar que la variable exista;
5. ejecutar Odoo.
```

No se deben escribir `AWS_ACCESS_KEY_ID` ni `AWS_SECRET_ACCESS_KEY` en el
`.sh` cuando se usa el modo "Credenciales administradas en Odoo".

## 14. Recomendación para despliegue productivo

La mejor práctica es instalar las dependencias durante el despliegue o
construcción de la imagen, no cada vez que Odoo arranca.

Ejemplo conceptual:

```text
deploy.sh / Docker build / pipeline
→ pip install boto3 cryptography
→ configurar secreto CUN_CREDENTIALS_MASTER_KEY
→ reiniciar servicio Odoo
```

Luego las credenciales AWS rotables se administran desde:

```text
Ajustes
→ Integraciones CUN
→ Almacenamiento AWS S3 CUN
```

y no requieren modificar código ni reiniciar Odoo después de cada rotación.
## 15. Odoo.sh — configuración soportada de la clave maestra

El módulo resuelve la clave maestra en este orden:

```text
1. CUN_CREDENTIALS_MASTER_KEY (variable de entorno, si existe)
2. Archivo seguro en data_dir/cun-secrets/cun_credentials_master.key
```

En Odoo.sh el `data_dir` habitual es `/home/odoo/data`, por lo que la ruta resultante es:

```text
/home/odoo/data/cun-secrets/cun_credentials_master.key
```

La clave no se guarda en PostgreSQL, Git, XML ni `ir.config_parameter`.

### Configuración en una rama Odoo.sh

1. Desplegar la versión del módulo que incluya esta funcionalidad.
2. Entrar en **Ajustes → Integraciones CUN → Almacenamiento AWS S3 CUN**.
3. Confirmar el estado **Clave maestra disponible**.
4. Si no existe, pulsar **Inicializar clave maestra**.
5. Usar **Configurar / reemplazar credenciales** para registrar Access Key / Secret Key.
6. Pulsar **Probar conexión**.

Al guardar credenciales administradas, el módulo también inicializa automáticamente el archivo seguro si no existe una clave externa válida.

Para una rama Staging como `compras-cun`, se recomienda usar credenciales y bucket de prueba separados de Producción.

### Dependencias Odoo.sh

Odoo.sh instala dependencias Python declaradas en `requirements.txt`. El repositorio debe contener:

```text
boto3>=1.34,<2
cryptography>=42,<48
```


