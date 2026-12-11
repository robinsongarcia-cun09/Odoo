# -*- coding: utf-8 -*-
"""v183: normaliza la configuración del Agente IA para Gemini/OpenAI."""


def migrate(cr, version):
    # Existing v182 databases had provider fixed to 'openai'.  If an admin had
    # already entered a Gemini URL/model (the common CUN setup), preserve the
    # credential and correct only the provider protocol.
    cr.execute(
        """
        UPDATE cun_document_ai_configuration
           SET provider = 'gemini'
         WHERE provider = 'openai'
           AND (
                LOWER(COALESCE(base_url, '')) LIKE '%%generativelanguage.googleapis.com%%'
                OR LOWER(COALESCE(model_name, '')) LIKE 'gemini%%'
           )
        """
    )
