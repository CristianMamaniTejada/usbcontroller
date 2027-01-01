"""Ventana que guía la autorización y maneja el celular con mouse y teclado."""

import io
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

import control_movil as cm

VERDE, AMBAR, ROJO, GRIS = "#1b6e3c", "#8a5a00", "#a32020", "#3d4654"

CONSENTIMIENTO = (
    "Vas a controlar el celular conectado por USB.\n\n"
    "Hazlo solo si es tuyo o si su dueño te dio permiso.\n\n"
    "Se enviará la app ControlMobile. En el celular habrá que instalarla y aprobar "
    "cada permiso. El control se ve en su pantalla y se puede detener ahí cuando quieras."
)

INSTALAR = (
    "controlmobile.apk ya está en Descargas del celular. Ahí:\n"
    "1. Abre Mis archivos > Descargas > controlmobile.apk.\n"
    "2. Toca Instalar. Si Android lo pide, permite instalar desde esa app.\n"
    "3. Abre ControlMobile."
)

TECLAS = {
    "Return": "entrar", "KP_Enter": "entrar", "BackSpace": "borrar", "Delete": "suprimir",
    "Tab": "tabulador", "Left": "izquierda", "Right": "derecha", "Up": "arriba",
    "Down": "abajo", "Escape": "atras",
}


def paso_siguiente(equipos, version, enviado):
    """Qué falta para controlar: (clave, título, explicación). Sin efectos, para probarlo.

    equipos: lista de (serie, estado) de adb. version: versionCode instalado.
    """
    if len(equipos) > 1:
        return "varios", "Hay más de un celular", "Deja conectado solo el que quieres controlar."
    estado = equipos[0][1] if equipos else ""
    if estado != "device":
        if not enviado:
            return "enviar", "Enviando ControlMobile…", "Mantén el celular desbloqueado."
        if estado == "unauthorized":
            return ("autorizar", "Acepta esta PC en el celular",
                    f"Mira el celular: debe preguntar «¿Permitir depuración USB?».\n\n{INSTALAR}")
        return ("depuracion", "Activa la depuración USB",
                f"Está en Ajustes > Opciones de desarrollador.\n\n{INSTALAR}")
    if version < cm.VERSION_APK:
        if not enviado:
            return "enviar", "Enviando ControlMobile…", "Mantén el celular desbloqueado."
        return "instalar", "Instala ControlMobile en el celular", INSTALAR
    return ("iniciar", "Inicia el control en el celular",
            "En ControlMobile, permite lo que falte y toca Iniciar. "
            "Android te pedirá permiso para compartir la pantalla.")


class VentanaControl:
    def __init__(self, raiz, al_cerrar=lambda: None):
        self.al_cerrar = al_cerrar
        self.cola = queue.Queue()
        self.parar = threading.Event()
        self.reenviar = threading.Event()
        self.sesion, self.serie = None, None
        self.imagen, self.foto, self.caja = None, None, (0, 0, 1, 1)
        self.trazo, self.escrito, self.envio_texto = [], "", None
        self.giro, self.envio_giro = 0, None

        self.v = v = tk.Toplevel(raiz)
        v.title("Control del celular")
        self.px = lambda n: int(n * v.winfo_fpixels("1i") / 96)
        alto = min(self.px(860), v.winfo_screenheight() - self.px(110))
        v.geometry(f"{self.px(640)}x{alto}")
        v.minsize(self.px(520), self.px(480))
        v.protocol("WM_DELETE_WINDOW", self.cerrar)

        self.franja = tk.Label(v, text="Preparando…", bg=GRIS, fg="white", anchor="w",
                               font=("Segoe UI Semibold", 12), padx=16, pady=10)
        self.franja.pack(fill="x")
        self.estado = ttk.Label(v, padding=(14, 6), anchor="w")
        self.estado.pack(side="bottom", fill="x")

        lado = ttk.Frame(v, padding=12)
        lado.pack(side="right", fill="y")
        self.botones = []
        grupos = (
            (("Atrás", "atras"), ("Inicio", "inicio"), ("Recientes", "recientes")),
            (("Notificaciones", "notificaciones"), ("Ajustes rápidos", "ajustes_rapidos")),
            (("Subir volumen", "volumen_mas"), ("Bajar volumen", "volumen_menos")),
            (("Bloquear", "bloquear"),),
        )
        for grupo in grupos:
            for texto, tecla in grupo:
                self._boton(lado, texto, lambda t=tecla: self.mandar("tecla", t))
            ttk.Frame(lado, height=self.px(10)).pack()
        self._boton(lado, "Guardar captura", self.guardar_captura)
        self._boton(lado, "Enviar archivo", self.enviar_archivo)
        ttk.Button(lado, text="Detener", width=17, command=self.cerrar).pack(
            side="bottom", fill="x")
        self.boton_apk = ttk.Button(lado, text="Reenviar ControlMobile", width=22,
                                    command=self.pedir_reenvio)
        self.boton_apk.pack(side="bottom", fill="x", pady=(0, 6))

        self.lienzo = tk.Canvas(v, bg="#111613", highlightthickness=0, takefocus=True)
        self.lienzo.pack(side="left", fill="both", expand=True)
        for evento, accion in (
                ("<Configure>", lambda e: self.pintar()), ("<Button-1>", self.apretar),
                ("<B1-Motion>", self.mover), ("<ButtonRelease-1>", self.soltar),
                ("<Button-3>", lambda e: self.mandar("tecla", "atras")),
                ("<MouseWheel>", self.rueda), ("<Key>", self.teclear)):
            self.lienzo.bind(evento, accion)
        self.activar(False)
        self.ayuda = ("Preparando…", "")
        threading.Thread(target=self.trabajar, daemon=True).start()
        self.atender()

    def _boton(self, marco, texto, accion):
        b = ttk.Button(marco, text=texto, width=22, command=accion)
        b.pack(fill="x", pady=2)
        self.botones.append(b)

    def activar(self, si):
        for b in self.botones:
            b.state(["!disabled" if si else "disabled"])
        self.boton_apk.state(["disabled" if si else "!disabled"])

    # ---------- segundo plano ----------

    def trabajar(self):
        """Guía los permisos hasta que haya sesión y luego recibe la pantalla."""
        enviado, abierta, fallo_envio = False, False, False
        while not self.parar.is_set():
            try:
                if self.reenviar.is_set():
                    self.reenviar.clear()
                    enviado = fallo_envio = False
                equipos = cm.dispositivos()
                serie = equipos[0][0] if len(equipos) == 1 and equipos[0][1] == "device" else None
                version = cm.version_instalada(serie) if serie else 0
                clave, titulo, texto = paso_siguiente(equipos, version, enviado)
                # Mientras se reintenta un envío fallido, queda a la vista el motivo.
                if clave != "enviar" or not fallo_envio:
                    self.cola.put(("paso", titulo, texto))
                if clave == "enviar":
                    fallo_envio = True
                    cm.enviar_apk(serie)
                    enviado, fallo_envio = True, False
                    continue
                if clave == "iniciar":
                    if not abierta:
                        cm.abrir_app(serie)
                        abierta = True
                    try:
                        sesion = cm.Sesion(
                            serie, avisar=lambda texto: self.cola.put(("aviso", texto)))
                    except OSError:
                        pass  # todavía no tocaron Iniciar
                    else:
                        self.recibir(sesion, serie)
                        return
            except cm.ErrorControl as e:
                self.cola.put(("paso", "Falta un paso", str(e)))
            self.parar.wait(1.5)

    def recibir(self, sesion, serie):
        self.cola.put(("sesion", sesion, serie))
        try:
            while not self.parar.is_set():
                tipo, contenido = sesion.leer()
                if tipo == b"F":
                    imagen = Image.open(io.BytesIO(contenido))
                    imagen.load()
                    self.cola.put(("imagen", imagen))
        except (OSError, ValueError, cm.ErrorControl):
            pass
        sesion.cerrar()
        self.cola.put(("fin",))

    def en_hilo(self, aviso, tarea):
        """Ejecuta algo lento y cuenta el resultado en la barra de estado."""
        self.estado.config(text=aviso)

        def correr():
            try:
                self.cola.put(("aviso", tarea()))
            except (cm.ErrorControl, OSError) as e:
                self.cola.put(("aviso", f"No se pudo: {e}"))

        threading.Thread(target=correr, daemon=True).start()

    # ---------- hilo principal ----------

    def atender(self):
        if self.parar.is_set():
            return
        while not self.cola.empty():
            getattr(self, "_al_" + (m := self.cola.get())[0])(*m[1:])
        self.v.after(15, self.atender)

    def _al_paso(self, titulo, texto):
        if (titulo, texto) != self.ayuda:
            self.ayuda = titulo, texto
            self.franja.config(text=titulo, bg=AMBAR)
            self.pintar()

    def _al_sesion(self, sesion, serie):
        self.sesion, self.serie = sesion, serie
        modelo = f"{sesion.info.get('modelo', 'Celular')}, Android {sesion.info.get('android', '?')}"
        self.franja.config(text=f"Controlando {modelo}", bg=VERDE)
        self.activar(True)
        self.lienzo.focus_set()
        self.en_hilo("", self._texto_bateria)

    def _texto_bateria(self):
        nivel = cm.bateria(self.serie)
        return f"Batería: {nivel}%" if nivel is not None else ""

    def _al_imagen(self, imagen):
        self.imagen = imagen
        self.pintar()
        self.mandar("listo")

    def _al_aviso(self, texto):
        self.estado.config(text=texto)

    def _al_fin(self):
        self.sesion, self.imagen = None, None
        self.ayuda = ("El control terminó",
                      "Se detuvo en el celular, se apagó la pantalla o se desconectó el cable.\n\n"
                      "Para seguir, cierra esta ventana y pulsa Activar control otra vez.")
        self.franja.config(text=self.ayuda[0], bg=GRIS)
        self.activar(False)
        self.boton_apk.state(["disabled"])
        self.pintar()

    def pintar(self):
        ancho, alto = self.lienzo.winfo_width(), self.lienzo.winfo_height()
        self.lienzo.delete("all")
        if self.imagen is None:
            self.lienzo.create_text(self.px(24), self.px(28), text=self.ayuda[1], fill="white",
                                    anchor="nw", width=max(50, ancho - self.px(48)),
                                    font=("Segoe UI", 12))
            return
        escala = min(ancho / self.imagen.width, alto / self.imagen.height)
        w, h = max(1, int(self.imagen.width * escala)), max(1, int(self.imagen.height * escala))
        self.caja = (ancho - w) // 2, (alto - h) // 2, w, h
        self.foto = ImageTk.PhotoImage(self.imagen.resize((w, h), Image.Resampling.BILINEAR))
        self.lienzo.create_image(self.caja[0], self.caja[1], image=self.foto, anchor="nw")

    def mandar(self, metodo, *datos):
        if self.sesion:
            try:
                getattr(self.sesion, metodo)(*datos)
            except OSError:
                pass  # el hilo lector avisa que terminó

    def punto(self, e):
        x, y, w, h = self.caja
        return (e.x - x) / w, (e.y - y) / h

    def apretar(self, e):
        self.lienzo.focus_set()
        x, y = self.punto(e)
        dentro = self.imagen is not None and 0 <= x <= 1 and 0 <= y <= 1
        self.trazo = [(x, y)] if dentro else []
        self.inicio = time.monotonic()

    def mover(self, e):
        if self.trazo:
            self.trazo.append(self.punto(e))

    def soltar(self, e):
        if not self.trazo:
            return
        ms = (time.monotonic() - self.inicio) * 1000
        x, y = self.trazo[0]
        # Un temblor de la mano no convierte un toque en un deslizamiento.
        if all(abs(a - x) < 0.012 and abs(b - y) < 0.008 for a, b in self.trazo):
            self.trazo = [(x, y)]
        self.mandar("trazo", self.trazo, max(50, ms))
        self.trazo = []

    def rueda(self, e):
        x, y = self.punto(e)
        if self.imagen is not None and 0 <= x <= 1 and 0 <= y <= 1:
            self.giro += e.delta / 120
            self.donde_giro = x, y
            if self.envio_giro is None:
                self.envio_giro = self.v.after(40, self.girar)

    def girar(self):
        """Junta los giros de la rueda mientras el celular termina el anterior."""
        self.envio_giro = None
        if self.sesion is None:
            self.giro = 0
        elif self.sesion.ocupada:
            self.envio_giro = self.v.after(40, self.girar)
        elif self.giro:
            d = min(0.5, max(-0.5, 0.2 * self.giro))
            self.giro = 0
            x, y = self.donde_giro
            y = min(0.85 - max(d, 0), max(0.15 - min(d, 0), y))
            self.mandar("trazo", [(x, y), (x, y + d)], 180)

    def teclear(self, e):
        if e.keysym in TECLAS:
            self.enviar_escrito()
            self.mandar("tecla", TECLAS[e.keysym])
        elif e.state & 0x4 and not e.state & 0x20000 and e.keysym.lower() == "v":
            try:
                self.escrito += self.v.clipboard_get()
            except tk.TclError:
                return "break"
            self.enviar_escrito()
        elif e.char and e.char.isprintable():
            self.escrito += e.char
            if self.envio_texto is None:
                self.envio_texto = self.v.after(40, self.enviar_escrito)
        return "break"

    def enviar_escrito(self):
        if self.envio_texto is not None:
            self.v.after_cancel(self.envio_texto)
            self.envio_texto = None
        texto, self.escrito = self.escrito, ""
        if texto:
            self.mandar("texto", texto)

    def guardar_captura(self):
        destino = filedialog.asksaveasfilename(
            parent=self.v, defaultextension=".png", filetypes=[("Imagen PNG", "*.png")],
            initialfile=time.strftime("celular-%Y%m%d-%H%M%S.png"))
        if destino:
            def tarea(serie=self.serie):
                Path(destino).write_bytes(cm.capturar(serie))
                return f"Captura guardada en {destino}"
            self.en_hilo("Guardando la captura…", tarea)

    def enviar_archivo(self):
        archivo = filedialog.askopenfilename(parent=self.v)
        if archivo:
            def tarea(serie=self.serie):
                cm.enviar_archivo(serie, archivo)
                return f"{Path(archivo).name} está en Descargas del celular"
            self.en_hilo("Enviando el archivo…", tarea)

    def pedir_reenvio(self):
        self.reenviar.set()
        self._al_paso("Enviando ControlMobile…", "Mantén el celular desbloqueado.")

    def cerrar(self):
        self.parar.set()
        if self.sesion:
            self.sesion.cerrar()
        self.v.destroy()
        self.al_cerrar()


def activar_control(raiz, al_cerrar=lambda: None):
    """Pide el consentimiento en la PC y abre la ventana. None si la persona cancela."""
    if not messagebox.askokcancel("Activar control", CONSENTIMIENTO, icon="warning", parent=raiz):
        return None
    return VentanaControl(raiz, al_cerrar)
