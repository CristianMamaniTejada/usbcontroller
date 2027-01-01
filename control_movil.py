"""Comunicación con ControlMobile: adb, envío del APK y protocolo. Sin interfaz."""

import json
import os
import re
import shutil
import socket
import struct
import subprocess
import threading
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
APK = RAIZ / "apk" / "controlmobile.apk"
PAQUETE = "com.usbcontroller.controlmobile"
VERSION_APK = 1  # versionCode de AndroidManifest.xml
PROTOCOLO = "1"
DESCARGAS = "/sdcard/Download/"
SERVIDOR_ADB = ("127.0.0.1", 5037)
MAX_MENSAJE = 16 * 1024 * 1024
MAX_PUNTOS, MAX_TEXTO, MAX_MS = 300, 2000, 15_000  # los mismos límites de Ordenes.java


class ErrorControl(Exception):
    """Problema que se le puede mostrar a la persona tal cual."""


# ---------- adb ----------

def ruta_adb():
    locales = sorted((RAIZ / "herramientas").glob("platform-tools*/platform-tools/adb.exe"))
    return str(locales[-1]) if locales else shutil.which("adb")


def adb(*orden, serie=None, espera=20, binario=False):
    programa = ruta_adb()
    if not programa:
        raise ErrorControl("Falta adb. Ejecuta: python preparar.py")
    destino = ["-s", serie] if serie else []
    try:
        r = subprocess.run([programa, *destino, *orden], capture_output=True, timeout=espera,
                           creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise ErrorControl("El celular tardó demasiado en responder.") from None
    if r.returncode:
        detalle = (r.stderr or r.stdout).decode("utf-8", "replace").strip()
        raise ErrorControl(detalle.splitlines()[-1] if detalle else "adb falló.")
    return r.stdout if binario else r.stdout.decode("utf-8", "replace")


def leer_dispositivos(texto):
    """Celulares por cable: lista de (serie, estado). Ignora red y emuladores."""
    salida = []
    for linea in texto.splitlines()[1:]:
        partes = linea.split()
        if len(partes) < 2 or ":" in partes[0] or "._adb" in partes[0]:
            continue
        if not partes[0].startswith("emulator-"):
            salida.append((partes[0], partes[1]))
    return salida


def dispositivos():
    return leer_dispositivos(adb("devices"))


def version_instalada(serie):
    """versionCode de ControlMobile en el celular, o 0 si no está."""
    texto = adb("shell", "dumpsys", "package", PAQUETE, serie=serie)
    hallado = re.search(r"versionCode=(\d+)", texto)
    return int(hallado.group(1)) if hallado else 0


def abrir_app(serie):
    adb("shell", "am", "start", "-n", f"{PAQUETE}/.MainActivity", serie=serie)


def enviar_archivo(serie, archivo):
    adb("push", str(archivo), DESCARGAS, serie=serie, espera=1800)


def capturar(serie):
    """Captura en PNG a resolución completa."""
    imagen = adb("exec-out", "screencap", "-p", serie=serie, binario=True)
    if not imagen.startswith(b"\x89PNG"):
        raise ErrorControl("El celular no entregó la captura.")
    return imagen


def leer_bateria(texto):
    nivel = re.search(r"^\s*level: (\d+)", texto, re.M)
    return int(nivel.group(1)) if nivel else None


def bateria(serie):
    return leer_bateria(adb("shell", "dumpsys", "battery", serie=serie))


# ---------- envío del APK sin adb ----------

# Copia por MTP, igual que arrastrar el archivo en el Explorador. Si ya existe
# uno distinto, Windows pregunta si reemplazarlo.
_COPIAR_MTP = r"""
$ErrorActionPreference = 'Stop'
$archivo = Get-Item -LiteralPath $env:CONTROLMOBILE_APK
$equipos = (New-Object -ComObject Shell.Application).NameSpace(17).Items() |
  Where-Object { -not $_.IsFileSystem -and $_.IsFolder }
$hay = $false
foreach ($equipo in $equipos) {
  foreach ($memoria in $equipo.GetFolder.Items()) {
    $hay = $true
    $descargas = $memoria.GetFolder.Items() |
      Where-Object { $_.IsFolder -and $_.Name -in 'Download', 'Downloads', 'Descargas' } |
      Select-Object -First 1
    if (-not $descargas) { continue }
    $carpeta = $descargas.GetFolder
    function Buscar { $carpeta.Items() | Where-Object {
      $_.Name -in $archivo.Name, $archivo.BaseName -and
      $_.ExtendedProperty('Size') -eq $archivo.Length } }
    if (-not (Buscar)) {
      $carpeta.CopyHere($archivo.FullName)
      for ($i = 0; $i -lt 60 -and -not (Buscar); $i++) { Start-Sleep -Milliseconds 500 }
    }
    if (Buscar) { 'ENVIADO'; exit } else { 'SIN_CONFIRMAR'; exit }
  }
}
if ($hay) { 'SIN_DESCARGAS' } else { 'SIN_ACCESO' }
"""


def enviar_apk(serie=None):
    """Deja el APK en Descargas del celular. Instalarlo lo decide la persona allá."""
    if not APK.exists():
        raise ErrorControl("Falta apk/controlmobile.apk. Ejecuta: python compilar_apk.py")
    if serie:
        enviar_archivo(serie, APK)
        return
    try:
        r = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _COPIAR_MTP],
            capture_output=True, text=True, timeout=90, creationflags=subprocess.CREATE_NO_WINDOW,
            env={**os.environ, "CONTROLMOBILE_APK": str(APK)})
        resultado = r.stdout.strip()
    except subprocess.TimeoutExpired:
        resultado = "SIN_CONFIRMAR"
    if resultado == "ENVIADO":
        return
    raise ErrorControl({
        "SIN_ACCESO": "El celular no deja ver sus archivos. Desbloquéalo y elige "
                      "«Transferencia de archivos» en la notificación USB.",
        "SIN_DESCARGAS": "No encontré la carpeta Descargas del celular.",
    }.get(resultado, "No pude confirmar que el archivo llegó al celular."))


# ---------- protocolo ----------

def empaquetar(tipo, contenido=b""):
    return tipo + struct.pack(">I", len(contenido)) + contenido


def _recibir(s, n):
    partes = bytearray()
    while len(partes) < n:
        trozo = s.recv(min(65536, n - len(partes)))
        if not trozo:
            raise ConnectionError("conexión cerrada")
        partes += trozo
    return bytes(partes)


def leer_mensaje(s):
    tipo, largo = struct.unpack(">cI", _recibir(s, 5))
    if largo > MAX_MENSAJE:
        raise ErrorControl("El celular envió un mensaje inválido.")
    return tipo, _recibir(s, largo)


def _pedir_a_adb(s, servicio):
    datos = servicio.encode()
    s.sendall(b"%04x" % len(datos) + datos)
    if _recibir(s, 4) != b"OKAY":
        raise ConnectionError(servicio)


def reducir(puntos, maximo=MAX_PUNTOS):
    """Quita puntos intermedios sin perder el primero ni el último."""
    if len(puntos) <= maximo:
        return list(puntos)
    paso = (len(puntos) - 1) / (maximo - 1)
    return [puntos[round(i * paso)] for i in range(maximo)]


class Sesion:
    """Conexión con una sesión que la persona ya inició en el celular.

    Habla directo con el servidor adb local, así no se abre ningún puerto.
    """

    def __init__(self, serie, servidor=SERVIDOR_ADB):
        self.serie = serie
        self._envio = threading.Lock()
        self._s = socket.create_connection(servidor, timeout=10)
        try:
            _pedir_a_adb(self._s, f"host:transport:{serie}")
            _pedir_a_adb(self._s, "localabstract:controlmobile")
            tipo, contenido = leer_mensaje(self._s)
            self.info = json.loads(contenido) if tipo == b"I" else {}
            if self.info.get("protocolo") != PROTOCOLO:
                raise ErrorControl("La versión de ControlMobile no coincide. Reenvía el APK.")
            self._s.settimeout(None)
            self.listo()
        except BaseException:
            self._s.close()
            raise

    def _enviar(self, tipo, contenido=b""):
        with self._envio:
            self._s.sendall(empaquetar(tipo, contenido))

    def _orden(self, **datos):
        self._enviar(b"C", json.dumps(datos, ensure_ascii=False).encode())

    def leer(self):
        return leer_mensaje(self._s)

    def listo(self):
        """Pide la próxima imagen."""
        self._enviar(b"L")

    def trazo(self, puntos, ms):
        limpios = [[min(1.0, max(0.0, x)), min(1.0, max(0.0, y))] for x, y in reducir(puntos)]
        self._orden(orden="trazo", puntos=limpios, ms=min(MAX_MS, max(1, int(ms))))

    def tecla(self, nombre):
        self._orden(orden="tecla", tecla=nombre)

    def texto(self, texto):
        for i in range(0, len(texto), MAX_TEXTO // 2):
            self._orden(orden="texto", texto=texto[i:i + MAX_TEXTO // 2])

    def cerrar(self):
        """Termina la sesión también en el celular."""
        try:
            self._s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self._s.close()
