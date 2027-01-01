"""Lectura de los puertos USB físicos de Windows, sin dependencias externas.

Pregunta a cada concentrador (hub) el estado de cada uno de sus puertos con los
IOCTL documentados de usbioctl.h. Así se ven también los dispositivos que
fallan al conectarse, que el Explorador de archivos no muestra.
Solo lee: no cambia nada en los dispositivos.
"""

import ctypes as C
import struct
import time
from ctypes import wintypes as W
from dataclasses import dataclass, field

setupapi = C.WinDLL("setupapi", use_last_error=True)
cfgmgr = C.WinDLL("cfgmgr32")
kernel32 = C.WinDLL("kernel32", use_last_error=True)

INVALID_HANDLE = C.c_void_p(-1).value
DIGCF_PRESENT, DIGCF_ALLCLASSES, DIGCF_DEVICEINTERFACE = 0x2, 0x4, 0x10
SPDRP_DEVICEDESC, SPDRP_CLASS, SPDRP_DRIVER = 0x0, 0x7, 0x9
SPDRP_MFG, SPDRP_FRIENDLYNAME = 0xB, 0xC

IOCTL_NODE_INFO = 0x220408
IOCTL_DESCRIPTOR = 0x220410
IOCTL_DRIVERKEY = 0x220420
IOCTL_CONN_INFO_EX = 0x220448
IOCTL_CONNECTOR_PROPS = 0x220458
IOCTL_CONN_INFO_V2 = 0x22045C

VACIO, CONECTADO = 0, 1
INESTABLE = 100  # no es de Windows: lo deduce la clase Cortes
ESTADOS = {
    0: "Vacío",
    1: "Conectado",
    2: "Falló al identificarse",
    3: "Fallo general",
    4: "Exceso de corriente",
    5: "Energía insuficiente",
    6: "Ancho de banda insuficiente",
    7: "Demasiados hubs en cadena",
    8: "En hub antiguo",
    9: "Identificándose…",
    10: "Reiniciándose…",
    INESTABLE: "Se conecta y se corta",
}
TRANSITORIOS = (9, 10)

# Identificadores asignados por USB-IF a marcas que venden sobre todo celulares.
MARCAS = {
    0x04E8: "Samsung", 0x18D1: "Google / Android", 0x2717: "Xiaomi",
    0x12D1: "Huawei", 0x339B: "Honor", 0x22B8: "Motorola", 0x1004: "LG",
    0x0FCE: "Sony", 0x22D9: "OPPO / realme", 0x2A70: "OnePlus",
    0x2D95: "vivo", 0x19D2: "ZTE", 0x0421: "Nokia", 0x2E04: "Nokia (HMD)",
    0x0BB4: "HTC", 0x1BBB: "TCL / Alcatel", 0x0E8D: "MediaTek",
    0x1782: "Unisoc", 0x05C6: "Qualcomm",
}
APPLE = 0x05AC


class GUID(C.Structure):
    _fields_ = [("d1", W.DWORD), ("d2", W.WORD), ("d3", W.WORD), ("d4", C.c_ubyte * 8)]


class SP_DEVINFO_DATA(C.Structure):
    _fields_ = [("cbSize", W.DWORD), ("guid", GUID), ("DevInst", W.DWORD),
                ("Reserved", C.c_void_p)]


class SP_INTERFACE_DATA(C.Structure):
    _fields_ = [("cbSize", W.DWORD), ("guid", GUID), ("Flags", W.DWORD),
                ("Reserved", C.c_void_p)]


GUID_HUB = GUID(0xF18A0E88, 0xC30C, 0x11D0,
                (C.c_ubyte * 8)(0x88, 0x15, 0x00, 0xA0, 0xC9, 0x06, 0xBE, 0xD8))

setupapi.SetupDiGetClassDevsW.restype = C.c_void_p
setupapi.SetupDiGetClassDevsW.argtypes = [C.POINTER(GUID), W.LPCWSTR, W.HWND, W.DWORD]
setupapi.SetupDiEnumDeviceInfo.argtypes = [C.c_void_p, W.DWORD, C.POINTER(SP_DEVINFO_DATA)]
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
    C.c_void_p, C.c_void_p, C.POINTER(GUID), W.DWORD, C.POINTER(SP_INTERFACE_DATA)]
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
    C.c_void_p, C.POINTER(SP_INTERFACE_DATA), C.c_void_p, W.DWORD,
    C.POINTER(W.DWORD), C.POINTER(SP_DEVINFO_DATA)]
setupapi.SetupDiGetDeviceRegistryPropertyW.argtypes = [
    C.c_void_p, C.POINTER(SP_DEVINFO_DATA), W.DWORD, C.c_void_p, C.c_void_p,
    W.DWORD, C.c_void_p]
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [C.c_void_p]
kernel32.CreateFileW.restype = C.c_void_p
kernel32.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD,
                                 W.DWORD, C.c_void_p]
kernel32.DeviceIoControl.argtypes = [C.c_void_p, W.DWORD, C.c_void_p, W.DWORD,
                                     C.c_void_p, W.DWORD, C.POINTER(W.DWORD), C.c_void_p]
kernel32.CloseHandle.argtypes = [C.c_void_p]


@dataclass
class Puerto:
    hub: str
    numero: int
    estado: int = VACIO
    vid: int = 0
    pid: int = 0
    direccion: int = 0
    velocidad: str = ""
    es_hub: bool = False
    externo: bool | None = None
    nombre: str = ""
    fabricante: str = ""
    funciones: list = field(default_factory=list)
    interfaces: list = field(default_factory=list)
    tipo: str = ""

    @property
    def clave(self):
        return self.hub, self.numero

    @property
    def firma(self):
        return self.estado, self.vid, self.pid, self.direccion


@dataclass
class Hub:
    id: str
    nombre: str
    puertos: list = field(default_factory=list)
    error: str = ""


def _propiedad(lista, info, codigo):
    buf = C.create_unicode_buffer(1024)
    ok = setupapi.SetupDiGetDeviceRegistryPropertyW(
        lista, C.byref(info), codigo, None, buf, C.sizeof(buf) - 2, None)
    return buf.value if ok else ""


def _instancia(devinst):
    buf = C.create_unicode_buffer(512)
    return buf.value if cfgmgr.CM_Get_Device_IDW(W.DWORD(devinst), buf, 512, 0) == 0 else ""


def _hijos(devinst):
    hijos, actual = [], W.DWORD()
    if cfgmgr.CM_Get_Child(C.byref(actual), W.DWORD(devinst), 0) != 0:
        return hijos
    while True:
        hijos.append(actual.value)
        siguiente = W.DWORD()
        if cfgmgr.CM_Get_Sibling(C.byref(siguiente), actual, 0) != 0:
            return hijos
        actual = siguiente


def _dispositivos_windows():
    """Nombres que Windows da a cada dispositivo, por clave de driver y por nodo."""
    por_driver, por_nodo = {}, {}
    lista = setupapi.SetupDiGetClassDevsW(None, None, None, DIGCF_PRESENT | DIGCF_ALLCLASSES)
    if lista == INVALID_HANDLE:
        return por_driver, por_nodo
    try:
        info, i = SP_DEVINFO_DATA(cbSize=C.sizeof(SP_DEVINFO_DATA)), 0
        while setupapi.SetupDiEnumDeviceInfo(lista, i, C.byref(info)):
            i += 1
            dato = {
                "nodo": info.DevInst,
                "nombre": _propiedad(lista, info, SPDRP_FRIENDLYNAME)
                or _propiedad(lista, info, SPDRP_DEVICEDESC),
                "fabricante": _propiedad(lista, info, SPDRP_MFG),
                "clase": _propiedad(lista, info, SPDRP_CLASS),
            }
            por_nodo[info.DevInst] = dato
            driver = _propiedad(lista, info, SPDRP_DRIVER)
            if driver:
                por_driver[driver.lower()] = dato
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(lista)
    return por_driver, por_nodo


def _rutas_hubs():
    lista = setupapi.SetupDiGetClassDevsW(
        C.byref(GUID_HUB), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if lista == INVALID_HANDLE:
        raise C.WinError(C.get_last_error())
    rutas = []
    try:
        interfaz, i = SP_INTERFACE_DATA(cbSize=C.sizeof(SP_INTERFACE_DATA)), 0
        while setupapi.SetupDiEnumDeviceInterfaces(
                lista, None, C.byref(GUID_HUB), i, C.byref(interfaz)):
            i += 1
            buf = C.create_string_buffer(2048)
            # cbSize del encabezado fijo: 8 en 64 bits, 6 en 32 bits.
            struct.pack_into("<I", buf, 0, 8 if C.sizeof(C.c_void_p) == 8 else 6)
            info = SP_DEVINFO_DATA(cbSize=C.sizeof(SP_DEVINFO_DATA))
            if setupapi.SetupDiGetDeviceInterfaceDetailW(
                    lista, C.byref(interfaz), buf, len(buf), None, C.byref(info)):
                ruta = C.wstring_at(C.addressof(buf) + 4)
                nombre = (_propiedad(lista, info, SPDRP_FRIENDLYNAME)
                          or _propiedad(lista, info, SPDRP_DEVICEDESC))
                rutas.append((ruta, _instancia(info.DevInst), nombre))
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(lista)
    return rutas


def _ioctl(hub, codigo, entrada, tam):
    """Devuelve los bytes de respuesta, o None si el hub no contesta."""
    buf = C.create_string_buffer(bytes(entrada), max(tam, len(entrada)))
    leidos = W.DWORD()
    ok = kernel32.DeviceIoControl(hub, codigo, buf, len(buf), buf, len(buf),
                                  C.byref(leidos), None)
    return buf.raw[:leidos.value] if ok else None


def _descriptor(hub, puerto, tipo, indice=0, idioma=0, tam=255):
    pedido = struct.pack("<IBBHHH", puerto, 0x80, 6, (tipo << 8) | indice, idioma, tam)
    r = _ioctl(hub, IOCTL_DESCRIPTOR, pedido, 12 + tam)
    return r[12:] if r and len(r) > 14 else b""


def _texto(hub, puerto, indice, idioma):
    if not indice:
        return ""
    d = _descriptor(hub, puerto, 3, indice, idioma)
    if len(d) < 2 or d[1] != 3:
        return ""
    return d[2:d[0]].decode("utf-16-le", "ignore").replace("\0", "").strip()


def interfaces_de(config):
    """(clase, subclase, protocolo, índice de texto) de cada interfaz."""
    salida, i = [], 0
    while i + 2 <= len(config) and config[i] >= 2:
        if config[i + 1] == 4 and i + 9 <= len(config):
            salida.append(tuple(config[i + 5:i + 9]))
        i += config[i]
    return salida


def clasificar(p):
    """Decide si el puerto tiene un celular y con cuánta certeza."""
    if p.estado != CONECTADO or p.es_hub:
        return ""
    clases = [i[:3] for i in p.interfaces]
    textos = " ".join(str(i[3]) for i in p.interfaces).upper()
    funciones = " ".join(p.funciones).upper()
    if p.vid == APPLE and 0x1290 <= p.pid <= 0x12AF:
        return "Celular"
    if (0xFF, 0x42, 0x01) in clases or "MTP" in textos or "MTP" in funciones:
        return "Celular"
    if any(c[0] == 6 for c in clases):
        return "Celular o cámara"
    if p.vid in MARCAS:
        return "Posible celular"
    return ""


def _velocidad(hub, puerto, codigo):
    r = _ioctl(hub, IOCTL_CONN_INFO_V2, struct.pack("<IIII", puerto, 16, 4, 0), 16)
    banderas = struct.unpack_from("<I", r, 12)[0] if r and len(r) >= 16 else 0
    if banderas & 4:
        return "USB 3.1+ (10 Gb/s o más)"
    if banderas & 1:
        return "USB 3.0 (5 Gb/s)"
    return {0: "USB 1.1 (1.5 Mb/s)", 1: "USB 1.1 (12 Mb/s)", 2: "USB 2.0 (480 Mb/s)",
            3: "USB 3.0 (5 Gb/s)"}.get(codigo, "")


def _completar(hub, p, descriptor, windows):
    """Agrega nombre, fabricante y funciones de un dispositivo conectado."""
    idiomas = _descriptor(hub, p.numero, 3)
    idioma = struct.unpack_from("<H", idiomas, 2)[0] if len(idiomas) >= 4 else 0x0409
    fabricante, producto = (
        _texto(hub, p.numero, i, idioma) for i in descriptor[14:16])
    config = _descriptor(hub, p.numero, 2, tam=1024)
    p.interfaces = [(c, s, pr, _texto(hub, p.numero, t, idioma))
                    for c, s, pr, t in interfaces_de(config)]

    por_driver, por_nodo = windows
    r = _ioctl(hub, IOCTL_DRIVERKEY, struct.pack("<II", p.numero, 0), 1024)
    clave = r[8:].decode("utf-16-le", "ignore").split("\0")[0].lower() if r else ""
    dato = por_driver.get(clave, {})
    if dato:
        nombres = [por_nodo[n]["nombre"] for n in _hijos(dato["nodo"]) if n in por_nodo]
        p.funciones = list(dict.fromkeys(n for n in nombres if n))
    funcion = p.funciones[0] if p.funciones else ""
    p.nombre = producto or funcion or dato.get("nombre", "") or "Dispositivo sin nombre"
    generico = dato.get("fabricante", "")
    # Windows pone entre paréntesis los fabricantes genéricos: no aportan nada.
    p.fabricante = (MARCAS.get(p.vid) or fabricante
                    or ("" if generico.startswith("(") else generico))
    p.tipo = "Hub" if p.es_hub else clasificar(p)


class Cortes:
    """Detecta puertos donde algo se conecta y se corta sin parar.

    Windows no registra esos intentos como dispositivo, así que solo se notan
    mirando el puerto muy seguido.
    """

    MINIMO, VENTANA = 3, 4.0  # cortes necesarios, en cuántos segundos

    def __init__(self):
        self._estado, self._cortes = {}, {}

    def anotar(self, clave, estado, ahora):
        """Registra una lectura y dice si el puerto está inestable."""
        cortes = [t for t in self._cortes.get(clave, ()) if ahora - t < self.VENTANA]
        if estado == VACIO and self._estado.get(clave, VACIO) != VACIO:
            cortes.append(ahora)
        self._estado[clave], self._cortes[clave] = estado, cortes
        return len(cortes) >= self.MINIMO


class Lector:
    """Lee todos los puertos. Guarda los detalles para no repreguntar sin cambios."""

    def __init__(self):
        self._cache = {}
        self._cortes = Cortes()

    def leer(self):
        hubs, vistos, windows = [], {}, None
        for ruta, ident, nombre in _rutas_hubs():
            hub = Hub(ident, nombre)
            hubs.append(hub)
            h = kernel32.CreateFileW(ruta, 0x40000000, 3, None, 3, 0, None)
            if h == INVALID_HANDLE:
                hub.error = C.FormatError(C.get_last_error()).strip()
                continue
            try:
                info = _ioctl(h, IOCTL_NODE_INFO, struct.pack("<I", 0), 76)
                if not info or len(info) < 7:
                    hub.error = "El hub no respondió"
                    continue
                for n in range(1, info[6] + 1):
                    r = _ioctl(h, IOCTL_CONN_INFO_EX, struct.pack("<I", n), 365)
                    if not r or len(r) < 35:
                        continue
                    desc = r[4:22]
                    p = Puerto(ident, n)
                    p.estado = struct.unpack_from("<I", r, 31)[0]
                    if self._cortes.anotar(p.clave, p.estado, time.monotonic()):
                        p.estado = INESTABLE
                    elif p.estado != VACIO:
                        p.vid, p.pid = struct.unpack_from("<HH", desc, 8)
                        p.es_hub = bool(r[24])
                        p.direccion = struct.unpack_from("<H", r, 25)[0]
                    previo = self._cache.get(p.clave)
                    # Windows tarda un poco en cargar el driver: se completa de
                    # nuevo mientras falten las funciones, hasta 10 lecturas.
                    if previo and previo[0].firma == p.firma and previo[1] >= 10:
                        p, lecturas = previo
                    else:
                        lecturas = (previo[1] + 1
                                    if previo and previo[0].firma == p.firma else 0)
                        c = _ioctl(h, IOCTL_CONNECTOR_PROPS, struct.pack("<II", n, 0), 512)
                        if c and len(c) >= 12:
                            p.externo = bool(struct.unpack_from("<I", c, 8)[0] & 1)
                        if p.estado == CONECTADO:
                            windows = windows or _dispositivos_windows()
                            p.velocidad = _velocidad(h, n, r[23])
                            _completar(h, p, desc, windows)
                        elif p.estado != VACIO:
                            p.nombre = "Dispositivo no identificado"
                    vistos[p.clave] = (p, lecturas)
                    hub.puertos.append(p)
            finally:
                kernel32.CloseHandle(h)
        self._cache = vistos
        return hubs


def comparar(antes, ahora):
    """Eventos entre dos lecturas: lista de (tipo, texto)."""
    a = {p.clave: p for h in antes for p in h.puertos}
    b = {p.clave: p for h in ahora for p in h.puertos}
    eventos = []
    for clave in sorted(a.keys() | b.keys()):
        x = a.get(clave) or Puerto(*clave)
        y = b.get(clave) or Puerto(*clave)
        if x.firma == y.firma:
            continue
        lugar = f"puerto {clave[1]}"
        if x.estado == CONECTADO:
            eventos.append(("salida", f"Desconectado: {x.nombre} ({lugar})"))
        if y.estado == CONECTADO:
            extra = f" [{y.tipo}]" if y.tipo else ""
            eventos.append(("entrada", f"Conectado: {y.nombre}{extra} ({lugar}, {y.velocidad})"))
        elif y.estado in TRANSITORIOS:
            eventos.append(("aviso", f"Algo se está conectando ({lugar})"))
        elif y.estado != VACIO:
            eventos.append(("error", f"{ESTADOS.get(y.estado, 'Error')} ({lugar})"))
        elif x.estado in TRANSITORIOS:
            eventos.append(("salida", f"Se cortó antes de identificarse ({lugar})"))
        elif x.estado == INESTABLE:
            eventos.append(("salida", f"Cesaron los cortes ({lugar})"))
        elif x.estado != CONECTADO:
            eventos.append(("salida", f"Se retiró el dispositivo no identificado ({lugar})"))
    return eventos
