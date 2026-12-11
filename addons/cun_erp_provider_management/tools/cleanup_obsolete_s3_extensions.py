from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OBSOLETE = [
    ROOT / 'models' / 'cun_s3_native_images.py',
    ROOT / 'models' / 'cun_s3_managed_object.py',
    ROOT / 'views' / 'cun_s3_managed_object_views.xml',
    ROOT / 'services' / 'managed_image_service.py',
]

removed = []
for path in OBSOLETE:
    if path.exists():
        path.unlink()
        removed.append(path.relative_to(ROOT))

if removed:
    print('S3 CLEANUP: archivos obsoletos eliminados:')
    for path in removed:
        print(f' - {path}')
else:
    print('S3 CLEANUP: OK. No hay extensiones S3 obsoletas.')
