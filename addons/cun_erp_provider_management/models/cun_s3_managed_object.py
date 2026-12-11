from odoo import fields, models


class CunS3ManagedObject(models.Model):
    _name = "cun.s3.managed.object"
    _description = "Objeto gestionado AWS S3 CUN"
    _rec_name = "storage_key"
    _order = "synced_at desc, id desc"

    res_model = fields.Char(string="Modelo", required=True, index=True)
    res_id = fields.Integer(string="ID registro", required=True, index=True)
    field_name = fields.Char(string="Campo", required=True, index=True)
    entity_id = fields.Char(string="ID Entidad opaco", index=True)
    role_code = fields.Char(string="Programa / Cargo", required=True)
    module_code = fields.Char(string="Módulo S3", required=True, index=True)
    request_code = fields.Char(string="ID Solicitud", required=True)
    object_name = fields.Char(string="Objeto", required=True)
    bucket = fields.Char(string="Bucket", required=True)
    storage_key = fields.Char(string="Clave S3", required=True, index=True)
    etag = fields.Char(string="ETag")
    mimetype = fields.Char(string="Mimetype")
    size_bytes = fields.Integer(string="Tamaño (bytes)")
    checksum_sha256 = fields.Char(string="SHA-256", index=True)
    synced_at = fields.Datetime(string="Sincronizado el", default=fields.Datetime.now, index=True)
    state = fields.Selection(
        [
            ("ok", "Sincronizado"),
            ("error", "Error"),
        ],
        string="Estado",
        default="ok",
        required=True,
        index=True,
    )
    error_message = fields.Text(string="Detalle de error")

    _sql_constraints = [
        (
            "cun_s3_managed_object_unique_source",
            "unique(res_model, res_id, field_name)",
            "Ya existe un objeto S3 CUN administrado para este registro y campo.",
        )
    ]
