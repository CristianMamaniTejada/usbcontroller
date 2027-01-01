"""Ventana con el código QR para descargar ControlMobile desde cualquier red."""

import shutil
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

# Si cambia el enlace, hay que volver a crear la imagen: python crear_qr.py
ENLACE = "https://github.com/CristianMamaniTejada/usbcontroller/raw/main/apk/controlmobile.apk"
IMAGEN = Path(__file__).resolve().parent / "apk" / "qr.png"


class VentanaQR:
    def __init__(self, raiz):
        self.v = v = tk.Toplevel(raiz)
        v.title("Descargar ControlMobile")
        v.resizable(False, False)
        v.transient(raiz)
        marco = ttk.Frame(v, padding=20)
        marco.pack()
        ttk.Label(marco, text="Escanea con la cámara del celular",
                  font=("Segoe UI Semibold", 14)).pack()
        self.foto = tk.PhotoImage(master=v, file=IMAGEN)
        ttk.Label(marco, image=self.foto).pack(pady=12)
        ttk.Label(marco, justify="center", wraplength=self.foto.width(), font=("Segoe UI", 10),
                  text="Funciona con cualquier conexión a internet. Al terminar la "
                       "descarga, toca Abrir y luego Instalar.").pack()
        pie = ttk.Frame(marco)
        pie.pack(fill="x", pady=(16, 0))
        self.copiar = ttk.Button(pie, text="Copiar enlace", command=self.copiar_enlace)
        self.copiar.pack(side="left", expand=True, fill="x", padx=(0, 4))
        ttk.Button(pie, text="Guardar imagen", command=self.guardar).pack(
            side="left", expand=True, fill="x", padx=(4, 0))
        v.bind("<Escape>", lambda e: v.destroy())
        v.focus_set()

    def copiar_enlace(self):
        self.v.clipboard_clear()
        self.v.clipboard_append(ENLACE)
        self.copiar.config(text="Copiado")

    def guardar(self):
        destino = filedialog.asksaveasfilename(
            parent=self.v, defaultextension=".png", filetypes=[("Imagen PNG", "*.png")],
            initialfile="controlmobile-qr.png")
        if destino:
            try:
                shutil.copyfile(IMAGEN, destino)
            except OSError as e:
                messagebox.showerror("Guardar imagen", f"No se pudo guardar: {e}", parent=self.v)
