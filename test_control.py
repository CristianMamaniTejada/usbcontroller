"""Pruebas del control con un celular simulado.  Uso: python -m unittest"""

import json
import re
import socket
import threading
import time
import unittest
from pathlib import Path

import control_movil as cm

ANDROID = Path(__file__).resolve().parent / "android"


class CelularSimulado:
    """Hace de servidor adb, de ControlMobile y de la orden «input»."""

    def __init__(self, protocolo=cm.PROTOCOLO, iniciado=True, respuesta=b"", demora=0):
        self.protocolo, self.iniciado = protocolo, iniciado
        self.respuesta, self.demora = respuesta, demora
        self.pedidos, self.ordenes, self.copiado, self.app = [], [], [], None
        self.escucha = socket.create_server(("127.0.0.1", 0))
        self.direccion = self.escucha.getsockname()
        threading.Thread(target=self.aceptar, daemon=True).start()

    def aceptar(self):
        try:
            while True:
                s, _ = self.escucha.accept()
                threading.Thread(target=self.atender, args=(s,), daemon=True).start()
        except OSError:
            pass

    def atender(self, s):
        def pedido():
            return cm._recibir(s, int(cm._recibir(s, 4), 16)).decode()
        with s:
            destino = pedido()
            s.sendall(b"OKAY")
            servicio = pedido()
            self.pedidos.append((destino, servicio))
            if servicio.startswith("exec:"):
                s.sendall(b"OKAY")
                self.ordenes.append(servicio[5:])
                time.sleep(self.demora)
                s.sendall(self.respuesta)
            elif self.iniciado:
                s.sendall(b"OKAY")
                self.app = s
                self.presentar(1080, 2400)
                self.atender_app(s)
            else:
                s.sendall(b"FAIL")

    def presentar(self, ancho, alto):
        self.app.sendall(cm.empaquetar(b"I", json.dumps(
            {"protocolo": self.protocolo, "modelo": "Simulado", "ancho": ancho,
             "alto": alto}).encode()))

    def atender_app(self, s):
        try:
            while True:
                tipo, contenido = cm.leer_mensaje(s)
                if tipo == b"L":
                    s.sendall(cm.empaquetar(b"F", b"jpeg" * 50_000))
                elif tipo == b"T":
                    self.copiado.append(contenido.decode())
                    s.sendall(cm.empaquetar(b"T"))
        except OSError:
            pass

    def detener(self):
        self.app.shutdown(socket.SHUT_RDWR)


class ConSesion(unittest.TestCase):
    def conectar(self, **opciones):
        self.celular = CelularSimulado(**opciones)
        self.addCleanup(self.celular.escucha.close)
        self.avisos = []
        s = cm.Sesion("SERIE", self.celular.direccion, self.avisos.append)
        self.addCleanup(s.cerrar)
        self.assertEqual(s.leer(), (b"F", b"jpeg" * 50_000))

        def leer():
            try:
                while True:
                    s.leer()
            except OSError:
                pass
        self.lector = threading.Thread(target=leer, daemon=True)
        self.lector.start()
        return s

    def esperar(self, condicion):
        limite = time.monotonic() + 5
        while not condicion():
            self.assertLess(time.monotonic(), limite, "No ocurrió a tiempo")
            time.sleep(0.005)


class Toques(ConSesion):
    def enviar(self, s, accion):
        del self.celular.ordenes[:]
        accion()
        self.esperar(lambda: not s.ocupada)
        return list(self.celular.ordenes)

    def test_toques_y_deslizamientos(self):
        s = self.conectar()
        self.assertEqual(self.enviar(s, lambda: s.trazo([(0.5, 0.5)], 80)), ["input tap 540 1200"])
        self.assertEqual(self.enviar(s, lambda: s.trazo([(0, 0), (0.5, 0.52), (1.4, 9)], 200)),
                         ["input swipe 0 0 1079 2399 200"])
        self.assertEqual(self.enviar(s, lambda: s.trazo([(0.5, 0.5)], 450)),
                         ["input motionevent DOWN 540 1200", "input motionevent UP 540 1200"])
        curva = self.enviar(s, lambda: s.trazo([(0, 0), (1, 0), (1, 1)], 200))
        self.assertEqual(curva, [
            "input motionevent DOWN 0 0", "input motionevent MOVE 1079 0",
            "input motionevent MOVE 1079 2399", "input motionevent UP 1079 2399"])
        self.assertEqual({d for d, _ in self.celular.pedidos}, {"host:transport:SERIE"})

    def test_al_girar_usa_las_medidas_nuevas(self):
        s = self.conectar()
        self.celular.presentar(2400, 1080)
        self.esperar(lambda: s.info["ancho"] == 2400)
        self.assertEqual(self.enviar(s, lambda: s.trazo([(1, 1)], 80)), ["input tap 2399 1079"])

    def test_texto(self):
        s = self.conectar()
        self.assertEqual(self.enviar(s, lambda: s.texto("it's; $(reboot) `id` \\")),
                         ["input text 'it'\"'\"'s; $(reboot) `id` \\'"])
        self.assertEqual(self.celular.copiado, [])
        largo = "x" * (cm.MAX_TEXTO + 1)
        for texto in ("¡Hola, ñandú! 🙂", "100%seguro", "dos\nlíneas", largo):
            with self.subTest(texto=texto[:20]):
                del self.celular.copiado[:]
                ordenes = self.enviar(s, lambda: s.texto(texto))
                self.assertEqual("".join(self.celular.copiado), texto)
                self.assertEqual(ordenes, ["input keyevent 279"] * len(self.celular.copiado))

    def test_todas_las_teclas_de_la_ventana_existen(self):
        import ventana_control
        codigo = Path(ventana_control.__file__).read_text(encoding="utf-8")
        botones = re.findall(r'\("[^"]+", "(\w+)"\)', codigo)
        self.assertEqual(len(set(botones)), 8)
        self.assertLessEqual({*botones, *ventana_control.TECLAS.values()}, set(cm.TECLAS))

    def test_explica_si_el_celular_no_deja_tocar(self):
        s = self.conectar(respuesta=b"java.lang.SecurityException: requires INJECT_EVENTS permission")
        self.enviar(s, lambda: s.tecla("inicio"))
        self.assertIn("ajustes de seguridad", self.avisos[0])


class SinSesionNoHayToques(ConSesion):
    def test_al_detener_en_el_celular_se_descarta_lo_pendiente(self):
        s = self.conectar(demora=0.1)
        for _ in range(20):
            s.trazo([(0.5, 0.5)], 80)
        self.esperar(lambda: self.celular.ordenes)
        self.celular.detener()
        self.lector.join(5)
        antes = len(self.celular.ordenes)
        s.tecla("inicio")
        s.texto("hola")
        time.sleep(0.4)
        # Como mucho termina la orden que ya estaba en camino.
        self.assertLessEqual(len(self.celular.ordenes) - antes, 1)
        self.assertLess(len(self.celular.ordenes), 5)
        self.assertNotIn("input keyevent 3", self.celular.ordenes)
        self.assertEqual(self.avisos, [])

    def test_al_detener_a_medio_arrastre_solo_levanta_el_dedo(self):
        s = self.conectar()
        s.trazo([(0, 0), (1, 0), (1, 1)], 10_000)
        self.esperar(lambda: self.celular.ordenes)
        self.celular.detener()
        self.esperar(lambda: self.celular.ordenes[-1].startswith("input motionevent CANCEL"))
        time.sleep(0.1)
        self.assertEqual(len(self.celular.ordenes), 2)

    def test_despues_de_bloquear_no_se_toca_nada(self):
        s = self.conectar()
        s.tecla("bloquear")
        s.trazo([(0.5, 0.5)], 80)
        self.lector.join(5)
        time.sleep(0.1)
        self.assertEqual(self.celular.ordenes, ["input keyevent 26"])


class Protocolo(unittest.TestCase):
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
                                           "POST_NOTIFICATIONS", "WAKE_LOCK"])
        self.assertNotIn("<receiver", self.manifiesto)
        # Con Accesibilidad, Play Protect bloquea la instalación desde el navegador.
        self.assertNotIn("ACCESSIBILITY", self.manifiesto)
        self.assertEqual(self.manifiesto.count('exported="true"'), 1)  # solo MainActivity

    def test_la_app_se_ve_y_solo_atiende_a_adb(self):
        self.assertIn("android.intent.category.LAUNCHER", self.manifiesto)
        self.assertIn("getUid() == Process.SHELL_UID", self.java["SesionService.java"])
        self.assertIn(".setOngoing(true)", self.java["SesionService.java"])
        self.assertIn("ACTION_SCREEN_OFF", self.java["SesionService.java"])

    def test_la_pc_no_concede_permisos(self):
        raiz = ANDROID.parent
        for archivo in ("control_movil.py", "ventana_control.py", "visor_usb.py"):
            codigo = (raiz / archivo).read_text(encoding="utf-8")
            for prohibido in ("settings", "pm", "appops", "install", "svc"):
                self.assertNotRegex(codigo, rf"[\"']{prohibido}[\"' ]", archivo)
            self.assertNotIn("shell=True", codigo, archivo)
        # Solo Sesion toca la pantalla, y ella se detiene con la sesión del celular.
        fuera = (raiz / "control_movil.py").read_text(encoding="utf-8").split("class Sesion:")[0]
        self.assertNotIn("input", fuera.split("TECLAS = {")[0] + fuera.split("\n}\n", 1)[1])

    def test_versiones_iguales_en_los_dos_lados(self):
        version = re.search(r'versionCode="(\d+)"', self.manifiesto).group(1)
        self.assertEqual(int(version), cm.VERSION_APK)
        self.assertIn(f'PROTOCOLO = "{cm.PROTOCOLO}"', self.java["SesionService.java"])
        valor = re.search(r"MAX_TEXTO = ([\d_]+);", self.java["SesionService.java"]).group(1)
        self.assertEqual(int(valor), cm.MAX_TEXTO)


if __name__ == "__main__":
    unittest.main()
