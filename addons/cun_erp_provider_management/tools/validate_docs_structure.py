#!/usr/bin/env python3
from pathlib import Path
import ast
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
README = DOCS / "README.md"
CURRENT_DIR = DOCS / "01_actual"
manifest = ast.literal_eval((ROOT / "__manifest__.py").read_text(encoding="utf-8"))
version = manifest.get("version")
errors = []

allowed_files = {"README.md"}
allowed_dirs = {
    "01_actual",
    "02_aws_s3",
    "03_estandares",
    "04_operacion",
    "evidencias",
    "historico",
}

for path in DOCS.iterdir():
    if path.is_file() and path.name not in allowed_files:
        errors.append(f"Archivo no permitido en docs/: {path.name}")
    if path.is_dir() and path.name not in allowed_dirs:
        errors.append(f"Carpeta no permitida/duplicada en docs/: {path.name}")

readme_text = ""
expected_name = None
if not README.exists():
    errors.append("Falta docs/README.md")
else:
    readme_text = README.read_text(encoding="utf-8", errors="ignore")
    if version not in readme_text:
        errors.append(f"docs/README.md no referencia la versión {version}")
    match = re.search(r"01_actual[/\\]([^`\s]+\.md)", readme_text)
    if not match:
        errors.append(
            "docs/README.md no identifica el documento vigente con "
            "01_actual/<archivo>.md"
        )
    else:
        expected_name = match.group(1)

current_entries = sorted(
    [p for p in CURRENT_DIR.iterdir() if not p.name.startswith(".")],
    key=lambda p: p.name.lower(),
) if CURRENT_DIR.exists() else []

if len(current_entries) != 1:
    names = ", ".join(p.name for p in current_entries) or "(ninguno)"
    errors.append(
        "docs/01_actual debe contener exactamente un documento vigente; "
        f"se encontraron {len(current_entries)}: {names}"
    )

current_doc = current_entries[0] if len(current_entries) == 1 else None
if current_doc is not None:
    if not current_doc.is_file() or current_doc.suffix.lower() != ".md":
        errors.append(
            "El único elemento de docs/01_actual debe ser un archivo Markdown (.md): "
            f"{current_doc.name}"
        )
    if expected_name and current_doc.name != expected_name:
        errors.append(
            "docs/README.md apunta a "
            f"{expected_name}, pero el documento vigente es {current_doc.name}"
        )
    if current_doc.is_file():
        current_text = current_doc.read_text(encoding="utf-8", errors="ignore")
        if version not in current_text:
            errors.append(f"La documentación vigente no referencia la versión {version}")

for duplicate_dir in ("sql", "scripts", "examples"):
    if (DOCS / duplicate_dir).exists():
        errors.append(f"Duplicado histórico no permitido en raíz docs/: {duplicate_dir}/")

if errors:
    print("DOCUMENTATION AUDIT: FAILED")
    for error in errors:
        print(f" - {error}")
    print(
        "Sugerencia: ejecute tools/cleanup_docs_structure.py y vuelva a validar."
    )
    sys.exit(1)

print("DOCUMENTATION AUDIT: OK")
print(f"Version: {version}")
print(f"Current: {current_doc.relative_to(ROOT)}")
print("docs/ root: clean")
print("docs/01_actual: exactly one current document")
