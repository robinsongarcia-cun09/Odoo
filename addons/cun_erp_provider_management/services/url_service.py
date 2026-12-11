from urllib.parse import urlsplit, urlunsplit

from odoo.http import request


class CunUrlService:
    """Resolve public/internal base URLs without coupling the addon to one host.

    Resolution order per audience:
      1. Explicit CUN setting (portal or internal).
      2. Current HTTP request host, when running inside a request.
      3. Odoo ``web.base.url`` fallback.

    This keeps local development working without configuration while allowing
    Odoo.sh/production to publish different provider and administration hosts.
    """

    PORTAL_PARAM = "cun_erp_provider_management.portal_base_url"
    INTERNAL_PARAM = "cun_erp_provider_management.internal_base_url"

    def __init__(self, env):
        self.env = env
        self.params = env["ir.config_parameter"].sudo()

    @staticmethod
    def normalize_base_url(value):
        value = (value or "").strip()
        if not value:
            return ""

        if "://" not in value:
            lowered = value.lower()
            local = (
                lowered.startswith("localhost")
                or lowered.startswith("127.")
                or lowered.startswith("0.0.0.0")
                or lowered.startswith("[::1]")
            )
            value = ("http://" if local else "https://") + value

        parts = urlsplit(value)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise ValueError("La URL debe usar http:// o https:// e incluir un dominio/host válido.")
        if parts.query or parts.fragment:
            raise ValueError("La URL base no puede incluir parámetros (?) ni fragmentos (#).")
        if parts.path not in ("", "/"):
            raise ValueError("La URL base no puede incluir una ruta. Configure solo esquema y dominio/host.")

        return urlunsplit((parts.scheme, parts.netloc, "", "", "")).rstrip("/")

    def _request_base_url(self):
        try:
            httprequest = request.httprequest
            if httprequest:
                return self.normalize_base_url(httprequest.url_root)
        except (RuntimeError, AttributeError, ValueError):
            return ""
        return ""

    def _odoo_base_url(self):
        value = self.params.get_param("web.base.url", "")
        try:
            return self.normalize_base_url(value)
        except ValueError:
            return (value or "").strip().rstrip("/")

    def _fallback_base_url(self):
        return self._request_base_url() or self._odoo_base_url()

    def portal_base_url(self):
        configured = self.params.get_param(self.PORTAL_PARAM, "")
        if configured:
            try:
                return self.normalize_base_url(configured)
            except ValueError:
                # Settings validation normally prevents this. Keep runtime safe
                # for databases upgraded from manual/legacy parameters.
                pass
        return self._fallback_base_url()

    def internal_base_url(self):
        configured = self.params.get_param(self.INTERNAL_PARAM, "")
        if configured:
            try:
                return self.normalize_base_url(configured)
            except ValueError:
                pass
        return self._fallback_base_url()

    def portal_url(self, path=""):
        return self._join(self.portal_base_url(), path)

    def internal_url(self, path=""):
        return self._join(self.internal_base_url(), path)

    @staticmethod
    def _join(base_url, path):
        base_url = (base_url or "").rstrip("/")
        path = path or ""
        if not path:
            return base_url
        if path.startswith("?") or path.startswith("#"):
            return "%s%s" % (base_url, path)
        return "%s/%s" % (base_url, path.lstrip("/"))

    def rebase_to_portal(self, url):
        """Keep path/query/fragment from ``url`` but force the portal host."""
        if not url:
            return self.portal_base_url()
        parts = urlsplit(url)
        if not parts.scheme or not parts.netloc:
            return self.portal_url(url)
        portal = urlsplit(self.portal_base_url())
        return urlunsplit(
            (portal.scheme, portal.netloc, parts.path, parts.query, parts.fragment)
        )

    def portal_source(self):
        if self.params.get_param(self.PORTAL_PARAM, ""):
            return "Configuración CUN"
        if self._request_base_url():
            return "Host actual de la solicitud"
        return "web.base.url de Odoo"

    def internal_source(self):
        if self.params.get_param(self.INTERNAL_PARAM, ""):
            return "Configuración CUN"
        if self._request_base_url():
            return "Host actual de la solicitud"
        return "web.base.url de Odoo"
