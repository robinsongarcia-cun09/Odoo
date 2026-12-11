#!/usr/bin/env python3
"""Consolida la documentación del addon sin borrar trazabilidad.

Corrige dos residuos típicos al actualizar el addon descomprimiendo un ZIP
encima de una carpeta existente en Windows:

1. archivos/carpetas antiguos que quedan directamente en ``docs/``;
2. documentos vigentes anteriores que quedan acumulados en ``docs/01_actual/``.

Nada se elimina: todo lo obsoleto se mueve a ``docs/historico/``.
"""
from __future__ import annotations

from pathlib import Path
import argparse
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
README = DOCS / "README.md"
CURRENT_DIR = DOCS / "01_actual"
DEST_ROOT = DOCS / "historico" / "legacy_root_cleanup"
DEST_CURRENT = DOCS / "historico" / "legacy_current_cleanup"

ALLOWED_FILES = {"README.md"}
ALLOWED_DIRS = {
    "01_actual",
    "02_aws_s3",
    "03_estandares",
    "04_operacion",
    "evidencias",
    "historico",
}


def expected_current_name() -> str | None:
    """Obtiene del README el nombre del único documento vigente esperado."""
    if not README.exists():
        return None
    text = README.read_text(encoding="utf-8", errors="ignore")
    match = re.search(r"01_actual[/\\]([^`\s]+\.md)", text)
    return match.group(1) if match else None


def unique_destination(path: Path, destination_root: Path) -> Path:
    dest = destination_root / path.name
    if not dest.exists():
        return dest
    stem = dest.stem
    suffix = dest.suffix
    idx = 2
    while True:
        candidate = dest.with_name(f"{stem}_{idx}{suffix}")
        if not candidate.exists():
            return candidate
        idx += 1


def root_stale_entries() -> list[Path]:
    entries: list[Path] = []
    for path in DOCS.iterdir():
        if path.is_file() and path.name not in ALLOWED_FILES:
            entries.append(path)
        elif path.is_dir() and path.name not in ALLOWED_DIRS:
            entries.append(path)
    return sorted(entries, key=lambda p: p.name.lower())


def current_stale_entries(expected_name: str) -> list[Path]:
    if not CURRENT_DIR.exists():
        return []
    entries: list[Path] = []
    for path in CURRENT_DIR.iterdir():
        # En 01_actual debe existir exclusivamente el documento enlazado por README.
        if path.name != expected_name:
            entries.append(path)
    return sorted(entries, key=lambda p: p.name.lower())


def move_entries(entries: list[Path], destination_root: Path, dry_run: bool) -> None:
    for source in entries:
        dest = unique_destination(source, destination_root)
        print(f" - {source.relative_to(ROOT)} -> {dest.relative_to(ROOT)}")
        if not dry_run:
            destination_root.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(dest))


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Mueve documentación obsoleta de docs/ y docs/01_actual/ a docs/historico/."
        )
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Solo muestra lo que se movería; no modifica archivos.",
    )
    args = parser.parse_args()

    expected_name = expected_current_name()
    if not expected_name:
        print(
            "DOCS CLEANUP: ERROR - docs/README.md no identifica el documento vigente "
            "con una ruta 01_actual/<archivo>.md."
        )
        return 2

    expected_path = CURRENT_DIR / expected_name
    if not expected_path.exists():
        print(
            "DOCS CLEANUP: ERROR - falta el documento vigente esperado: "
            f"{expected_path.relative_to(ROOT)}"
        )
        print("No se moverá contenido de 01_actual para evitar perder la referencia vigente.")
        return 2

    root_entries = root_stale_entries()
    current_entries = current_stale_entries(expected_name)
    total = len(root_entries) + len(current_entries)

    if total == 0:
        print("DOCS CLEANUP: OK - docs/ y docs/01_actual/ ya están limpios.")
        print(f"Documento vigente: {expected_path.relative_to(ROOT)}")
        return 0

    print(f"DOCS CLEANUP: {total} entrada(s) obsoleta(s) detectada(s).")

    if root_entries:
        print("Raíz docs/:")
        move_entries(root_entries, DEST_ROOT, args.dry_run)

    if current_entries:
        print("docs/01_actual/:")
        move_entries(current_entries, DEST_CURRENT, args.dry_run)

    if args.dry_run:
        print("DRY RUN: no se modificó ningún archivo.")
    else:
        print(
            "DOCS CLEANUP: COMPLETADO. No se eliminó documentación; "
            "se movió a historico/."
        )
        print(f"Documento vigente conservado: {expected_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
