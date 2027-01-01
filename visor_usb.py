"""Visor USB: muestra en vivo qué hay conectado en cada puerto USB.

Uso:  python visor_usb.py            abre la ventana
      python visor_usb.py --texto    imprime un informe y termina
"""

import ctypes
import queue
import sys
import threading
import time

from usb_puertos import (CONECTADO, ESTADOS, INESTABLE, TRANSITORIOS, VACIO, Cortes, Lector,
                         comparar)

INTERVALO = 0.1  # segundos entre lecturas; más lento no se notan los cortes rápidos

VERDE, AMBAR, ROJO, GRIS = "#1b6e3c", "#8a5a00", "#a32020", "#3d4654"


def nombre_hub(hubs, hub):
    raices = [h for h in hubs if "ROOT_HUB" in h.id.upper()]
    if hub in raices:
        return f"Controlador USB {raices.index(hub) + 1} de la PC"
    return f"Hub: {hub.nombre}"


def diagnostico(hubs):
    """(color, título, explicación) según lo que se ve en los puertos."""
    if not hubs or all(h.error for h in hubs):
        motivo = hubs[0].error if hubs else "Windows no informó ningún hub."
        return ROJO, "No se pudieron leer los puertos USB", motivo
    puertos = [p for h in hubs for p in h.puertos]
    for tipo in ("Celular", "Celular o cámara", "Posible celular"):
        for p in puertos:
            if p.tipo == tipo:
                marca = "" if p.fabricante.lower() in p.nombre.lower() else p.fabricante
                return (VERDE, f"{tipo}: {marca} {p.nombre}".replace("  ", " "),
                        "Hay conexión de datos. Si no ves los archivos, desbloquea el celular "
                        "y elige «Transferencia de archivos», o «Confiar» en iPhone.")
    for p in puertos:
        if p.estado == INESTABLE:
            return (ROJO, f"Algo se conecta y se corta en el puerto {p.numero}",
                    "Falla el contacto: cable, conector del celular o puerto de la PC. "
                    "Desconéctalo: si este aviso sigue, falla el puerto de la PC. "
                    "Si desaparece, prueba otro cable.")
    if any(p.estado not in (VACIO, CONECTADO, *TRANSITORIOS) for p in puertos):
        return (ROJO, "Hay un dispositivo que no logra identificarse",
                "La PC nota algo conectado, pero la comunicación falla. "
                "Prueba otro cable y otro puerto.")
    if any(p.estado in TRANSITORIOS for p in puertos):
        return AMBAR, "Algo se está conectando…", "Espera unos segundos."
    return (GRIS, "Ningún celular detectado",
            "Conéctalo ahora y mira el historial. Si no aparece ninguna línea nueva, "
            "los datos no llegan a la PC: cambia el cable o el puerto.")


def informe(hubs):
    lineas = [time.strftime("Visor USB, %d/%m/%Y %H:%M:%S"), diagnostico(hubs)[1], ""]
    for h in hubs:
        lineas.append(nombre_hub(hubs, h) + (f" (error: {h.error})" if h.error else ""))
        for p in h.puertos:
            if p.estado == VACIO:
                lineas.append(f"  Puerto {p.numero}: vacío")
                continue
            datos = [ESTADOS.get(p.estado, "Error"), p.nombre, p.fabricante,
                     f"{p.vid:04X}:{p.pid:04X}", p.velocidad, p.tipo, *p.funciones]
            lineas.append(f"  Puerto {p.numero}: " + " | ".join(d for d in datos if d))
    return "\n".join(lineas)


def leer_unos_segundos():
    """Una sola lectura no alcanza para notar los cortes."""
    lector, fin = Lector(), time.monotonic() + Cortes.VENTANA
    while time.monotonic() < fin:
        hubs = lector.leer()
        time.sleep(0.05)
    return hubs


def vigilar(cola, parar):
    """Lee en segundo plano: un dispositivo dañado puede tardar en responder."""
    lector = Lector()
    while not parar.is_set():
        try:
            cola.put(("hubs", lector.leer()))
        except Exception as e:  # se muestra en la ventana y se reintenta
            cola.put(("error", f"{type(e).__name__}: {e}"))
        parar.wait(INTERVALO)


class Ventana:
    def __init__(self, raiz, tk, ttk):
        self.raiz, self.tk = raiz, tk
        self.hubs, self.dibujado = None, None
        self.ultimo_error = ""
        raiz.title("Visor USB")
        raiz.geometry(self._escala(960, 620))
        raiz.minsize(*map(int, self._escala(700, 460).split("x")))

        self.franja = tk.Frame(raiz, bg=GRIS, padx=18, pady=14)
        self.franja.pack(fill="x")
        self.titulo = tk.Label(self.franja, text="Leyendo los puertos…", bg=GRIS, fg="white",
                               font=("Segoe UI Semibold", 15), anchor="w")
        self.titulo.pack(fill="x")
        self.ayuda = tk.Label(self.franja, bg=GRIS, fg="white", font=("Segoe UI", 10),
                              anchor="w", justify="left")
        self.ayuda.pack(fill="x", pady=(3, 0))
        self.franja.bind("<Configure>", lambda e: self.ayuda.config(wraplength=e.width - 40))

        pie = ttk.Frame(raiz, padding=(14, 8))
        pie.pack(side="bottom", fill="x")
        self.vacios = tk.BooleanVar(value=False)
        ttk.Checkbutton(pie, text="Mostrar puertos vacíos", variable=self.vacios,
                        command=self.dibujar).pack(side="left")
        self.copiar = ttk.Button(pie, text="Copiar informe", command=self.copiar_informe)
        self.copiar.pack(side="right")
        self.control = None
        self.boton_control = ttk.Button(pie, text="Activar control", command=self.activar_control)
        self.boton_control.pack(side="right", padx=(0, 8))
        self.boton_control.state(["disabled"])
        self.qr = None
        ttk.Button(pie, text="QR de descarga", command=self.mostrar_qr).pack(
            side="right", padx=(0, 8))

        cuerpo = ttk.PanedWindow(raiz, orient="vertical")
        cuerpo.pack(fill="both", expand=True, padx=14, pady=(12, 0))

        ttk.Style().configure("Treeview", rowheight=int(raiz.winfo_fpixels("19p")))
        marco = ttk.Frame(cuerpo)
        columnas = (("estado", "Estado", 150), ("marca", "Fabricante", 150),
                    ("id", "VID:PID", 90), ("velocidad", "Velocidad", 160))
        self.arbol = ttk.Treeview(marco, columns=[c[0] for c in columnas], height=9)
        self.arbol.heading("#0", text="Dispositivo", anchor="w")
        self.arbol.column("#0", width=self._px(330), minwidth=self._px(180))
        for ident, texto, ancho in columnas:
            self.arbol.heading(ident, text=texto, anchor="w")
            self.arbol.column(ident, width=self._px(ancho), minwidth=self._px(70))
        self.arbol.tag_configure("celular", foreground=VERDE, font=("Segoe UI Semibold", 9))
        self.arbol.tag_configure("error", foreground=ROJO)
        self.arbol.tag_configure("vacio", foreground="#6b7280")
        self._con_barra(ttk, marco, self.arbol)
        cuerpo.add(marco, weight=3)

        marco = ttk.Frame(cuerpo)
        ttk.Label(marco, text="Historial", font=("Segoe UI Semibold", 10)).pack(
            anchor="w", pady=(8, 4))
        interior = ttk.Frame(marco)
        interior.pack(fill="both", expand=True)
        self.historial = tk.Text(interior, height=8, font=("Segoe UI", 10), relief="solid",
                                 borderwidth=1, padx=10, pady=6, state="disabled", wrap="word")
        for tipo, color in (("entrada", VERDE), ("error", ROJO), ("aviso", AMBAR),
                            ("salida", GRIS)):
            self.historial.tag_configure(tipo, foreground=color)
        self._con_barra(ttk, interior, self.historial)
        cuerpo.add(marco, weight=2)

    def _px(self, n):
        return int(n * self.raiz.winfo_fpixels("1i") / 96)

    def _escala(self, ancho, alto):
        return f"{self._px(ancho)}x{self._px(alto)}"

    @staticmethod
    def _con_barra(ttk, marco, control):
        barra = ttk.Scrollbar(marco, command=control.yview)
        control.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        control.pack(side="left", fill="both", expand=True)

    def recibir(self, clase, dato):
        if clase == "error":
            if dato != self.ultimo_error:
                self.anotar("error", f"No se pudo leer: {dato}")
                self.mostrar_estado(ROJO, "No se pudieron leer los puertos USB", dato)
            self.ultimo_error, self.dibujado = dato, None
            return
        self.ultimo_error = ""
        if self.hubs is None:
            n = sum(p.estado == CONECTADO for h in dato for p in h.puertos)
            self.anotar("salida", f"Vigilando los puertos. Dispositivos conectados: {n}")
        else:
            for tipo, texto in comparar(self.hubs, dato):
                self.anotar(tipo, texto)
        self.hubs = dato
        if repr(dato) != self.dibujado:
            self.dibujar()

    def mostrar_estado(self, color, titulo, ayuda):
        for control in (self.franja, self.titulo, self.ayuda):
            control.config(bg=color)
        self.titulo.config(text=titulo)
        self.ayuda.config(text=ayuda)

    def dibujar(self):
        if self.hubs is None:
            return
        self.dibujado = repr(self.hubs)
        self.mostrar_estado(*diagnostico(self.hubs))
        self.revisar_boton()
        self.arbol.delete(*self.arbol.get_children())
        for h in self.hubs:
            rama = self.arbol.insert("", "end", text=nombre_hub(self.hubs, h), open=True,
                                     values=(h.error,), tags=("error",) if h.error else ())
            for p in h.puertos:
                if p.estado == VACIO:
                    if self.vacios.get():
                        sitio = {True: " (externo)", False: " (interno)"}.get(p.externo, "")
                        self.arbol.insert(rama, "end", text=f"Puerto {p.numero}{sitio}",
                                          values=("Vacío",), tags=("vacio",))
                    continue
                malo = p.estado not in (CONECTADO, *TRANSITORIOS)
                marca = "error" if malo else "celular" if "elular" in p.tipo else ""
                ident = f"{p.vid:04X}:{p.pid:04X}" if p.vid else ""
                fila = self.arbol.insert(
                    rama, "end", text=f"Puerto {p.numero}: {p.nombre}", open=True,
                    values=(p.tipo or ESTADOS.get(p.estado, "Error"), p.fabricante, ident,
                            p.velocidad), tags=(marca,) if marca else ())
                for f in p.funciones:
                    if f != p.nombre:
                        self.arbol.insert(fila, "end", text=f)

    def revisar_boton(self):
        """El control se ofrece solo con un celular conectado y sin otra ventana abierta."""
        hay = any("elular" in p.tipo for h in self.hubs or () for p in h.puertos)
        self.boton_control.state(["!disabled" if hay and not self.control else "disabled"])

    def activar_control(self):
        try:
            from ventana_control import activar_control
        except ImportError:
            from tkinter import messagebox
            messagebox.showerror("Activar control", "Falta Pillow. Ejecuta:\npip install pillow",
                                 parent=self.raiz)
            return
        self.control = activar_control(self.raiz, self.al_cerrar_control)
        self.revisar_boton()

    def mostrar_qr(self):
        from ventana_qr import VentanaQR
        if self.qr and self.qr.v.winfo_exists():
            self.qr.v.lift()
        else:
            self.qr = VentanaQR(self.raiz)

    def al_cerrar_control(self):
        self.control = None
        self.anotar("salida", "Se cerró el control del celular")
        self.revisar_boton()

    def anotar(self, tipo, texto):
        self.historial.config(state="normal")
        self.historial.insert("end", f"{time.strftime('%H:%M:%S')}   {texto}\n", tipo)
        self.historial.config(state="disabled")
        self.historial.see("end")

    def copiar_informe(self):
        if self.hubs is None:
            return
        self.raiz.clipboard_clear()
        self.raiz.clipboard_append(
            informe(self.hubs) + "\n\nHistorial\n" + self.historial.get("1.0", "end").strip())
        self.copiar.config(text="Copiado")
        self.raiz.after(1500, lambda: self.copiar.config(text="Copiar informe"))


def abrir_ventana():
    import tkinter as tk
    from tkinter import ttk

    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    raiz = tk.Tk()
    ventana = Ventana(raiz, tk, ttk)
    cola, parar = queue.Queue(), threading.Event()
    threading.Thread(target=vigilar, args=(cola, parar), daemon=True).start()

    def atender():
        while not cola.empty():
            ventana.recibir(*cola.get())
        raiz.after(150, atender)

    atender()
    raiz.mainloop()
    parar.set()


if __name__ == "__main__":
    if "--texto" in sys.argv:
        sys.stdout.reconfigure(encoding="utf-8")
        print(informe(leer_unos_segundos()))
    else:
        abrir_ventana()
