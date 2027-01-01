"""Compila y firma ControlMobile sin Gradle. Deja apk/controlmobile.apk.

Necesita Java 17 o posterior y haber ejecutado: python preparar.py --sdk
"""

import os
import secrets
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
ANDROID, SALIDA = RAIZ / "android", RAIZ / "construido"
TOOLS = RAIZ / "herramientas/build-tools_r36_windows/android-16"
JAR = RAIZ / "herramientas/platform-36_r02/android-36/android.jar"
APK = RAIZ / "apk/controlmobile.apk"
# Fuera del proyecto: sin esta clave no se pueden publicar actualizaciones.
FIRMA = Path.home() / ".controlmobile"
CLAVE, CONTRASENA = FIRMA / "firma.p12", FIRMA / "firma.clave"


def java(programa):
    casa = os.environ.get("JAVA_HOME")
    ruta = Path(casa) / "bin" / f"{programa}.exe" if casa else None
    return str(ruta) if ruta and ruta.exists() else programa


def correr(*orden):
    r = subprocess.run([str(x) for x in orden], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit(f"Falló {Path(str(orden[0])).name}:\n{r.stdout}{r.stderr}")
    return r.stdout


def crear_firma():
    if CLAVE.exists():
        return
    FIRMA.mkdir(exist_ok=True)
    CONTRASENA.write_text(secrets.token_urlsafe(24), encoding="ascii")
    correr(java("keytool"), "-genkeypair", "-keystore", CLAVE, "-storetype", "PKCS12",
           "-storepass:file", CONTRASENA, "-alias", "controlmobile", "-keyalg", "RSA",
           "-keysize", "3072", "-validity", "10950", "-dname", "CN=ControlMobile")
    print(f"Clave de firma creada en {FIRMA}. Guarda una copia segura.")


def compilar():
    if not (TOOLS.exists() and JAR.exists()):
        sys.exit("Falta el SDK. Ejecuta: python preparar.py --sdk")
    shutil.rmtree(SALIDA, ignore_errors=True)
    (SALIDA / "clases").mkdir(parents=True)
    APK.parent.mkdir(exist_ok=True)

    correr(TOOLS / "aapt2.exe", "compile", "--dir", ANDROID / "res", "-o", SALIDA / "res.zip")
    correr(TOOLS / "aapt2.exe", "link", "-I", JAR, "--manifest", ANDROID / "AndroidManifest.xml",
           "--java", SALIDA / "gen", "-o", SALIDA / "base.apk", SALIDA / "res.zip")
    fuentes = [*(ANDROID / "src").rglob("*.java"), *(SALIDA / "gen").rglob("*.java")]
    correr(java("javac"), "-encoding", "UTF-8", "-source", "17", "-target", "17", "-nowarn",
           "-classpath", JAR, "-d", SALIDA / "clases", *fuentes)
    correr(java("java"), "-cp", TOOLS / "lib/d8.jar", "com.android.tools.r8.D8", "--release",
           "--min-api", "33", "--lib", JAR, "--output", SALIDA,
           *(SALIDA / "clases").rglob("*.class"))
    with zipfile.ZipFile(SALIDA / "base.apk", "a", zipfile.ZIP_DEFLATED) as z:
        z.write(SALIDA / "classes.dex", "classes.dex")
    correr(TOOLS / "zipalign.exe", "-f", "4", SALIDA / "base.apk", SALIDA / "alineado.apk")
    crear_firma()
    correr(java("java"), "-jar", TOOLS / "lib/apksigner.jar", "sign", "--ks", CLAVE,
           "--ks-pass", f"file:{CONTRASENA}", "--v4-signing-enabled", "false",
           "--out", APK, SALIDA / "alineado.apk")
    print(correr(java("java"), "-jar", TOOLS / "lib/apksigner.jar", "verify", "-v",
                 "--print-certs", APK))
    print(correr(TOOLS / "aapt2.exe", "dump", "badging", APK))
    print(f"Listo: {APK} ({APK.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    compilar()
