"""v157 - clasifica solicitudes históricas por sección.

No elimina ni fusiona solicitudes. Únicamente llena request_type en registros
creados antes de v157.
"""


def migrate(cr, version):
    cr.execute(
        """
        UPDATE cun_erp_provider_change_request
           SET request_type = CASE
               WHEN COALESCE(change_categories, FALSE)
                    AND NOT COALESCE(change_tax, FALSE)
                    AND NOT COALESCE(change_bank, FALSE)
                    AND NOT COALESCE(change_documents, FALSE)
                   THEN 'categories'
               WHEN COALESCE(change_tax, FALSE)
                    AND NOT COALESCE(change_categories, FALSE)
                    AND NOT COALESCE(change_bank, FALSE)
                    AND NOT COALESCE(change_documents, FALSE)
                   THEN 'tax'
               WHEN COALESCE(change_bank, FALSE)
                    AND NOT COALESCE(change_categories, FALSE)
                    AND NOT COALESCE(change_tax, FALSE)
                    AND NOT COALESCE(change_documents, FALSE)
                   THEN 'bank'
               WHEN COALESCE(change_documents, FALSE)
                    AND NOT COALESCE(change_categories, FALSE)
                    AND NOT COALESCE(change_tax, FALSE)
                    AND NOT COALESCE(change_bank, FALSE)
                   THEN 'documents'
               ELSE 'mixed'
           END
         WHERE request_type IS NULL
            OR request_type = ''
        """
    )
