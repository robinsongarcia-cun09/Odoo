# Credenciales AWS S3 — referencia actual

Desde `19.0.8.11.0`, la configuración recomendada es:

```text
Ajustes
→ Integraciones CUN
→ Almacenamiento AWS S3 CUN
```

Las credenciales AWS pueden administrarse cifradas desde Odoo.

La única variable obligatoria fuera de PostgreSQL cuando se usa este modo es:

```text
CUN_CREDENTIALS_MASTER_KEY
```

Para instrucciones completas de:

- generación local;
- `launch.json`;
- producción Linux/systemd/contenedores;
- asignación del rol;
- reemplazo de credenciales;
- prueba de conexión;
- recuperación si cambia la master key;

consultar:

```text
docs/CONFIGURACION_SEGURA_AWS_S3_DESDE_ODOO.md
```

También se conserva el modo:

```text
IAM Role / cadena estándar AWS del servidor
```

para infraestructura que no quiera mantener Access/Secret estáticas dentro de Odoo.
