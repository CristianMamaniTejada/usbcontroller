"""Pruebas de la lógica, sin hardware.  Uso: python -m unittest"""

import unittest

import usb_puertos as u
import visor_usb as v


def conectado(**datos):
    return u.Puerto("h", 1, estado=u.CONECTADO, **datos)


def hubs(**datos):
    return [u.Hub("h", "Hub", [u.Puerto("h", 1, **datos)])]


class Clasificar(unittest.TestCase):
    def test_tipos(self):
        casos = [
            ("Celular", dict(vid=0x04E8, interfaces=[(6, 1, 1, "MTP")])),
            ("Celular", dict(vid=0x18D1, interfaces=[(0xFF, 0x42, 1, "ADB Interface")])),
            ("Celular", dict(vid=u.APPLE, pid=0x12A8)),
            ("", dict(vid=u.APPLE, pid=0x0250, interfaces=[(3, 1, 1, "")])),
            ("Celular o cámara", dict(vid=0x04A9, interfaces=[(6, 1, 1, "")])),
            ("Posible celular", dict(vid=0x2717, interfaces=[(8, 6, 80, "")])),
            ("", dict(vid=0x30FA, interfaces=[(3, 1, 2, "")])),
        ]
        for esperado, datos in casos:
            with self.subTest(datos=datos):
                self.assertEqual(u.clasificar(conectado(**datos)), esperado)

    def test_descriptor_de_configuracion(self):
        config = bytes([9, 2, 18, 0, 1, 1, 0, 128, 50, 9, 4, 0, 0, 3, 255, 66, 1, 5])
        self.assertEqual(u.interfaces_de(config), [(255, 66, 1, 5)])
        self.assertEqual(u.interfaces_de(b"\x09\x04\x00"), [])
        self.assertEqual(u.interfaces_de(b"\0\0"), [])


class Inestable(unittest.TestCase):
    CLAVE = ("h", 1)

    def test_avisa_al_tercer_corte_y_luego_se_calma(self):
        c = u.Cortes()
        vistos = [c.anotar(self.CLAVE, 9 if i % 2 else 0, i * 0.15) for i in range(12)]
        self.assertEqual(vistos, [False] * 6 + [True] * 6)
        self.assertFalse(c.anotar(self.CLAVE, 0, 9))

    def test_cambiar_de_modo_usb_no_es_inestable(self):
        c = u.Cortes()
        lecturas = enumerate([0, 9, 1, 0, 9, 1, 1, 1])
        self.assertFalse(any(c.anotar(self.CLAVE, e, t) for t, e in lecturas))


class Mensajes(unittest.TestCase):
    def test_eventos(self):
        vacio, celular = hubs(), hubs(estado=1, vid=0x04E8, nombre="Galaxy")
        self.assertEqual(u.comparar(vacio, vacio), [])
        self.assertEqual(u.comparar(vacio, celular)[0][0], "entrada")
        self.assertEqual(u.comparar(celular, vacio)[0][0], "salida")
        self.assertEqual(u.comparar(vacio, hubs(estado=2))[0][0], "error")

    def test_diagnostico(self):
        self.assertIn("No se pudieron leer", v.diagnostico([])[1])
        self.assertIn("Ningún celular", v.diagnostico(hubs())[1])
        self.assertIn("se corta", v.diagnostico(hubs(estado=u.INESTABLE))[1])
        self.assertIn("no logra", v.diagnostico(hubs(estado=2))[1])


if __name__ == "__main__":
    unittest.main()
