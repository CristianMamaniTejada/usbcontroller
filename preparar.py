"""Descarga las herramientas oficiales de Android en herramientas/.

Uso:  python preparar.py        solo adb (8 MB): alcanza para usar el control
      python preparar.py --sdk  también lo necesario para compilar (133 MB)
"""

import hashlib
import sys
import urllib.request
import zipfile
from pathlib import Path

CARPETA = Path(__file__).resolve().parent / "herramientas"
ORIGEN = "https://dl.google.com/android/repository/"
LICENCIA = "https://developer.android.com/studio/terms"

# Nombre del paquete y huella SHA-1 publicada en el catálogo de Google.
ADB = ("platform-tools_r37.0.3-win.zip", "7fea85bc18d0480bc81d3603952d666f49496e5a")
SDK = (
    ("platform-36_r02.zip", "2c1a80dd4d9f7d0e6dd336ec603d9b5c55a6f576"),
    ("build-tools_r36_windows.zip", "f16ccffd34de8790dede813a6c7d8e2c11a27b50"),
)


def descargar(nombre, huella):
    destino = CARPETA / nombre.removesuffix(".zip")
    if destino.exists():
        print(f"Ya está: {nombre}")
        return
    print(f"Descargando {nombre}…")
    paquete = CARPETA / "zip" / nombre
    paquete.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(ORIGEN + nombre, paquete)
    if hashlib.sha1(paquete.read_bytes()).hexdigest() != huella:
        paquete.unlink()
        sys.exit(f"La huella de {nombre} no coincide. Se descartó el archivo.")
    with zipfile.ZipFile(paquete) as z:
        z.extractall(destino)


if __name__ == "__main__":
    print(f"Estas herramientas son de Google. Licencia: {LICENCIA}")
    if input("¿Aceptas la licencia? (s/n) ").strip().lower() not in ("s", "si", "sí"):
        sys.exit("No se descargó nada.")
    for paquete in (ADB, *(SDK if "--sdk" in sys.argv else ())):
        descargar(*paquete)
    print("Listo.")
