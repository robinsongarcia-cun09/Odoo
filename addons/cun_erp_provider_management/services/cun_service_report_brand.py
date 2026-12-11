"""Branding assets for CUN signed service PDF reports.

Serve the institutional logo inline so PDF generation does not depend on a
public Odoo hostname, a reverse proxy, or a request to static assets.
"""
import base64
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def cun_service_report_logo_data_uri():
    image_path = (Path(__file__).resolve().parent.parent /
                  "static" / "src" / "img" / "cun_logo.png")
    return "data:image/png;base64," + base64.b64encode(image_path.read_bytes()).decode("ascii")
