"""Pruebas del control con un celular simulado.  Uso: python -m unittest"""

import json
import re
import socket
import threading
import unittest
from pathlib import Path

import control_movil as cm

ANDROID = Path(__file__).resolve().parent / "android"


class CelularSimulado:
    """Hace de servidor adb y de ControlMobile en un solo socket."""

    def __init__(self, protocolo=cm.PROTOCOLO, iniciado=True):
        self.protocolo, self.iniciado = protocolo, iniciado
        self.pedidos, self.recibidos = [], []
        self.escucha = socket.create_server(("127.0.0.1", 0))
        self.direccion = self.escucha.getsockname()
        self.hilo = threading.Thread(target=self.atender, daemon=True)
        self.hilo.start()

    def atender(self):
        s, _ = self.escucha.accept()
        with s, self.escucha:
            for _ in range(2):
                self.pedidos.append(cm._recibir(s, int(cm._recibir(s, 4), 16)).decode())
                if len(self.pedidos) == 2 and not self.iniciado:
                    s.sendall(b"FAIL")
                    return
                s.sendall(b"OKAY")
            s.sendall(cm.empaquetar(b"I", json.dumps(
                {"protocolo": self.protocolo, "modelo": "Simulado"}).encode()))
            try:
                while True:
                    tipo, contenido = cm.leer_mensaje(s)
                    self.recibidos.append((tipo, json.loads(contenido) if contenido else None))
                    if tipo == b"L":
                        s.sendall(cm.empaquetar(b"F", b"jpeg" * 50_000))
            except OSError:
                pass


class Protocolo(unittest.TestCase):
    def test_sesion_completa(self):
        celular = CelularSimulado()
        s = cm.Sesion("SERIE", celular.direccion)
        self.assertEqual(s.leer(), (b"F", b"jpeg" * 50_000))
        s.trazo([(0.5, 0.5), (1.4, -3)], 999_999)
        s.tecla("inicio")
        s.texto("¡Hola, ñandú! 🙂")
        s.texto("x" * 2500)
        s.cerrar()
        celular.hilo.join(5)
        self.assertEqual(celular.pedidos, ["host:transport:SERIE", "localabstract:controlmobile"])
        ordenes = [d for t, d in celular.recibidos if t == b"C"]
        self.assertEqual(ordenes[0], {"orden": "trazo", "puntos": [[0.5, 0.5], [1.0, 0.0]],
                                      "ms": cm.MAX_MS})
        self.assertEqual(ordenes[1], {"orden": "tecla", "tecla": "inicio"})
        self.assertEqual(ordenes[2]["texto"], "¡Hola, ñandú! 🙂")
        self.assertEqual("".join(o["texto"] for o in ordenes[3:]), "x" * 2500)

    def test_sin_iniciar_en_el_celular_no_hay_sesion(self):
        with self.assertRaises(OSError):
            cm.Sesion("SERIE", CelularSimulado(iniciado=False).direccion)

    def test_rechaza_otro_protocolo(self):
        with self.assertRaises(cm.ErrorControl):
            cm.Sesion("SERIE", CelularSimulado(protocolo="99").direccion)

    def test_reducir_conserva_los_extremos(self):
        puntos = [(i, i) for i in range(5000)]
        r = cm.reducir(puntos)
        self.assertEqual((len(r), r[0], r[-1]), (cm.MAX_PUNTOS, puntos[0], puntos[-1]))


class Adb(unittest.TestCase):
    def test_solo_celulares_por_cable(self):
        texto = ("List of devices attached\nR58N\tdevice\n192.168.1.5:5555\tdevice\n"
                 "emulator-5554\tdevice\nadb-R58N._adb-tls-connect._tcp\tdevice\nABC\tunauthorized\n\n")
        self.assertEqual(cm.leer_dispositivos(texto), [("R58N", "device"), ("ABC", "unauthorized")])

    def test_bateria(self):
        self.assertEqual(cm.leer_bateria("  AC powered: false\n  level: 73\n  scale: 100\n"), 73)
        self.assertIsNone(cm.leer_bateria(""))


class Pasos(unittest.TestCase):
    def test_orden_de_los_permisos(self):
        from ventana_control import paso_siguiente
        sin, falta, ok = [], [("S", "unauthorized")], [("S", "device")]
        casos = [
            ((sin, 0, False), "enviar"), ((sin, 0, True), "depuracion"),
            ((falta, 0, True), "autorizar"), ((ok, 0, False), "enviar"),
            ((ok, 0, True), "instalar"), ((ok, cm.VERSION_APK, False), "iniciar"),
            ((ok * 2, 0, False), "varios"),
        ]
        for datos, clave in casos:
            with self.subTest(clave=clave, datos=datos):
                self.assertEqual(paso_siguiente(*datos)[0], clave)


class Descarga(unittest.TestCase):
    def test_el_qr_descarga_el_apk(self):
        from ventana_qr import ENLACE, IMAGEN
        self.assertTrue(ENLACE.startswith("https://"))
        self.assertTrue(ENLACE.endswith(f"/raw/main/apk/{cm.APK.name}"))
        try:
            import cv2
        except ImportError:
            self.skipTest("Sin OpenCV no se puede leer el QR")
        import numpy
        datos = numpy.frombuffer(IMAGEN.read_bytes(), numpy.uint8)
        imagen = cv2.imdecode(datos, cv2.IMREAD_GRAYSCALE)
        self.assertEqual(cv2.QRCodeDetector().detectAndDecode(imagen)[0], ENLACE)


class Autorizacion(unittest.TestCase):
    """Vigila las reglas de CLAUDE.md que se pueden comprobar en el código."""

    def setUp(self):
        self.manifiesto = (ANDROID / "AndroidManifest.xml").read_text(encoding="utf-8")
        self.java = {p.name: p.read_text(encoding="utf-8") for p in ANDROID.rglob("*.java")}

    def test_permisos_minimos(self):
        pedidos = re.findall(r'<uses-permission android:name="android\.permission\.(\w+)"',
                             self.manifiesto)
        self.assertEqual(sorted(pedidos), ["FOREGROUND_SERVICE",
                                           "FOREGROUND_SERVICE_MEDIA_PROJECTION",
                                           "POST_NOTIFICATIONS"])
        self.assertNotIn("<receiver", self.manifiesto)
        accesibilidad = (ANDROID / "res/xml/accesibilidad.xml").read_text(encoding="utf-8")
        self.assertIn('canRetrieveWindowContent="false"', accesibilidad)

    def test_la_app_se_ve_y_solo_atiende_a_adb(self):
        self.assertIn("android.intent.category.LAUNCHER", self.manifiesto)
        self.assertIn("getUid() == Process.SHELL_UID", self.java["SesionService.java"])
        self.assertIn(".setOngoing(true)", self.java["SesionService.java"])

    def test_la_pc_no_concede_permisos(self):
        raiz = ANDROID.parent
        for archivo in ("control_movil.py", "ventana_control.py", "visor_usb.py"):
            codigo = (raiz / archivo).read_text(encoding="utf-8")
            for prohibido in ('"settings"', '"pm"', '"appops"', '"input"', '"install"', "shell=True"):
                self.assertNotIn(prohibido, codigo, archivo)

    def test_versiones_iguales_en_los_dos_lados(self):
        version = re.search(r'versionCode="(\d+)"', self.manifiesto).group(1)
        self.assertEqual(int(version), cm.VERSION_APK)
        self.assertIn(f'PROTOCOLO = "{cm.PROTOCOLO}"', self.java["SesionService.java"])
        for nombre in ("MAX_PUNTOS", "MAX_TEXTO", "MAX_MS"):
            valor = re.search(rf"{nombre} = ([\d_]+);", self.java["Ordenes.java"]).group(1)
            self.assertEqual(int(valor), getattr(cm, nombre))


if __name__ == "__main__":
    unittest.main()
