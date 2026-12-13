"""Construye la capa de dependencias para Lambda arm64 / Python 3.12 sin Docker."""

import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "build" / "layer" / "python"
ZIP = RAIZ / "build" / "layer.zip"

# pip evalua los marcadores de plataforma con el sistema local; en Windows eso rompe la
# resolucion para Linux arm64. Si ya existe la capa empaquetada (generada en Linux), se usa.
if sys.platform == "win32":
    if ZIP.exists():
        print(f"Usando capa ya empaquetada: {ZIP} ({ZIP.stat().st_size / 1e6:.1f} MB)")
        sys.exit(0)
    sys.exit("En Windows se necesita build/layer.zip (generado en Linux o WSL con este mismo script).")

if DESTINO.exists():
    shutil.rmtree(DESTINO)
DESTINO.mkdir(parents=True)

subprocess.run([
    sys.executable, "-m", "pip", "install",
    "-r", str(RAIZ / "backend" / "requirements.txt"),
    "--target", str(DESTINO),
    "--platform", "manylinux2014_aarch64",
    "--implementation", "cp", "--python-version", "3.12",
    "--only-binary=:all:", "--upgrade", "--quiet",
], check=True)

# boto3 ya viene en el runtime de Lambda; se quita para que la capa pese menos.
for nombre in ("boto3", "botocore", "s3transfer"):
    for p in DESTINO.glob(f"{nombre}*"):
        shutil.rmtree(p, ignore_errors=True)

if ZIP.exists():
    ZIP.unlink()
shutil.make_archive(str(ZIP.with_suffix("")), "zip", root_dir=DESTINO.parent, base_dir="python")
tam = sum(f.stat().st_size for f in DESTINO.rglob("*") if f.is_file()) / 1e6
print(f"Capa lista en {ZIP} ({tam:.1f} MB sin comprimir, {ZIP.stat().st_size / 1e6:.1f} MB zip)")
