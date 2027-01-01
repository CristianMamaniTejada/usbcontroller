"""Comunicación con ControlMobile: adb, envío del APK y protocolo. Sin interfaz."""

import json
import math
import os
import queue
import re
import shlex
import shutil
import socket
import struct
import subprocess
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
APK = RAIZ / "apk" / "controlmobile.apk"
PAQUETE = "com.usbcontroller.controlmobile"
VERSION_APK = 2  # versionCode de AndroidManifest.xml
PROTOCOLO = "2"
DESCARGAS = "/sdcard/Download/"
SERVIDOR_ADB = ("127.0.0.1", 5037)
MAX_MENSAJE = 16 * 1024 * 1024
MAX_PUNTOS, MAX_MS = 300, 15_000
MAX_TEXTO = 10_000  # el mismo límite de SesionService.java

# Lo que puede pedir cada botón o tecla. Códigos de android.view.KeyEvent.
TECLAS = {
    "atras": "input keyevent 4", "inicio": "input keyevent 3", "recientes": "input keyevent 187",
    "notificaciones": "cmd statusbar expand-notifications",
    "ajustes_rapidos": "cmd statusbar expand-settings",
    "volumen_mas": "input keyevent 24", "volumen_menos": "input keyevent 25",
    "bloquear": "input keyevent 26", "entrar": "input keyevent 66",
    "borrar": "input keyevent 67", "suprimir": "input keyevent 112",
    "tabulador": "input keyevent 61", "izquierda": "input keyevent 21",
    "derecha": "input keyevent 22", "arriba": "input keyevent 19", "abajo": "input keyevent 20",
}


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


def es_recto(puntos, tolerancia):
    """Si todos los puntos están cerca del segmento que une el primero y el último."""
    (x0, y0), (x1, y1) = puntos[0], puntos[-1]
    dx, dy = x1 - x0, y1 - y0
    largo2 = dx * dx + dy * dy
    for x, y in puntos:
        t = min(1, max(0, ((x - x0) * dx + (y - y0) * dy) / largo2)) if largo2 else 0
        if math.hypot(x - x0 - t * dx, y - y0 - t * dy) > tolerancia:
            return False
    return True


def ejecutar(serie, orden, servidor=SERVIDOR_ADB):
    """Ejecuta una orden en el celular por depuración USB y devuelve lo que responde."""
    with socket.create_connection(servidor, timeout=10) as s:
        _pedir_a_adb(s, f"host:transport:{serie}")
        _pedir_a_adb(s, f"exec:{orden}")
        salida = b""
        while trozo := s.recv(4096):
            salida = (salida + trozo)[-4096:]
    return salida.decode("utf-8", "replace")


class Sesion:
    """Conexión con una sesión que la persona ya inició en el celular.

    La app envía la pantalla; los toques y las teclas van por depuración USB, de a
    uno y en orden. Cuando la app corta la conexión, lo pendiente se descarta: sin
    sesión en el celular no se toca nada.

    Habla directo con el servidor adb local, así no se abre ningún puerto.
    """

    def __init__(self, serie, servidor=SERVIDOR_ADB, avisar=lambda texto: None):
        self.serie, self._servidor, self._avisar = serie, servidor, avisar
        self._envio = threading.Lock()
        self._fin, self._copiado = threading.Event(), threading.Event()
        self._cola = queue.Queue()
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
        threading.Thread(target=self._actuar, daemon=True).start()

    def _enviar(self, tipo, contenido=b""):
        with self._envio:
            self._s.sendall(empaquetar(tipo, contenido))

    def leer(self):
        """Próximo mensaje para mostrar. Hay que llamarlo siempre: así se nota el corte."""
        try:
            while True:
                tipo, contenido = leer_mensaje(self._s)
                if tipo == b"I":  # la pantalla giró o cambió de tamaño
                    self.info = json.loads(contenido)
                elif tipo == b"T":
                    self._copiado.set()
                else:
                    return tipo, contenido
        except BaseException:
            self._fin.set()
            raise

    def listo(self):
        """Pide la próxima imagen."""
        self._enviar(b"L")

    @property
    def ocupada(self):
        return self._cola.unfinished_tasks > 0

    def trazo(self, puntos, ms):
        """Un toque o un deslizamiento. Puntos de 0 a 1 sobre la pantalla."""
        ancho, alto = self.info["ancho"] - 1, self.info["alto"] - 1
        limpios = [(round(min(1, max(0, x)) * ancho), round(min(1, max(0, y)) * alto))
                   for x, y in reducir(puntos)]
        self._cola.put((self._trazar, limpios, min(MAX_MS, max(1, int(ms)))))

    def tecla(self, nombre):
        self._cola.put((self._entrada, TECLAS[nombre]))
        if nombre == "bloquear":
            self._cola.put((self.cerrar,))  # nada más llega a la pantalla de bloqueo

    def texto(self, texto):
        # «input text» solo conoce ASCII y convierte «%s» en un espacio.
        if len(texto) <= 100 and re.fullmatch("[ -~]+", texto) and "%s" not in texto:
            self._cola.put((self._entrada, f"input text {shlex.quote(texto)}"))
            return
        trozo = MAX_TEXTO // 2  # un emoji cuenta doble en Java
        for i in range(0, len(texto), trozo):
            self._cola.put((self._pegar, texto[i:i + trozo]))

    def cerrar(self):
        """Termina la sesión también en el celular."""
        self._fin.set()
        self._cola.put((lambda: None,))  # despierta al hilo para que termine
        try:
            self._s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self._s.close()

    # ---------- hilo que toca ----------

    def _actuar(self):
        while True:
            accion, *datos = self._cola.get()
            if self._fin.is_set():
                return
            try:
                accion(*datos)
            except ErrorControl as e:
                self._avisar(str(e))
            except OSError:
                if not self._fin.is_set():
                    self._avisar("El celular no respondió a la última acción.")
            self._cola.task_done()

    def _entrada(self, orden):
        if self._fin.is_set():
            return
        salida = ejecutar(self.serie, orden, self._servidor)
        if "INJECT_EVENTS" in salida:
            raise ErrorControl("El celular no deja tocar por USB. En Opciones de desarrollador, "
                               "activa «Depuración USB (ajustes de seguridad)».")
        if "Exception" in salida or salida.startswith("Error"):
            raise ErrorControl("Android no aceptó la última acción.")

    def _trazar(self, puntos, ms):
        (x, y), (x1, y1) = puntos[0], puntos[-1]
        if len(puntos) == 1 and ms < 400:
            self._entrada(f"input tap {x} {y}")
        elif len(puntos) > 1 and ms <= 500 and es_recto(
                puntos, 0.04 * min(self.info["ancho"], self.info["alto"])):
            self._entrada(f"input swipe {x} {y} {x1} {y1} {ms}")
        else:
            self._arrastrar(puntos, ms)

    def _arrastrar(self, puntos, ms):
        """Punto por punto, para poder soltar apenas se detenga la sesión."""
        # Cada orden tarda decenas de milisegundos: más puntos solo la atrasarían.
        puntos = reducir(puntos, max(2, ms // 40))
        inicio, (x, y) = time.monotonic(), puntos[0]
        pasos = puntos[1:] or [None]
        try:
            self._entrada(f"input motionevent DOWN {x} {y}")
            for i, punto in enumerate(pasos, 1):
                if self._fin.wait(max(0, inicio + ms * i / len(pasos) / 1000 - time.monotonic())):
                    break
                if punto:
                    x, y = punto
                    self._entrada(f"input motionevent MOVE {x} {y}")
        finally:
            # Va aunque la sesión haya terminado: solo levanta el dedo, sin tocar nada.
            final = "CANCEL" if self._fin.is_set() else "UP"
            ejecutar(self.serie, f"input motionevent {final} {x} {y}", self._servidor)

    def _pegar(self, texto):
        """Para ñ, tildes, emojis y textos largos: la app lo copia y aquí se pega."""
        self._copiado.clear()
        self._enviar(b"T", texto.encode("utf-8", "replace"))
        if not self._copiado.wait(3):
            raise ErrorControl("El celular no recibió el texto.")
        self._entrada("input keyevent 279")
