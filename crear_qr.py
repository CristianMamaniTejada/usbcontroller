"""Crea apk/qr.png. Solo hace falta si cambia ENLACE en ventana_qr.py.

Necesita OpenCV (pip install opencv-python). El programa en sí no lo usa.
"""

import cv2
from PIL import Image, ImageDraw, ImageFont

from ventana_qr import ENLACE, IMAGEN

MODULO, MARGEN = 8, 4  # píxeles por cuadro; cuadros blancos alrededor
# Va dentro de la imagen para que acompañe al QR aunque se comparta sola.
LEYENDA = "ControlMobile para Android\nPermite manejar este celular desde una PC por cable USB"


def crear():
    parametros = cv2.QRCodeEncoder_Params()
    parametros.correction_level = cv2.QRCODE_ENCODER_CORRECT_LEVEL_M
    qr = cv2.QRCodeEncoder_create(parametros).encode(ENLACE)
    # OpenCV agrega su propio margen: se recorta para dejar el reglamentario.
    x, y, ancho, alto = cv2.boundingRect(255 - qr)
    qr = cv2.copyMakeBorder(qr[y:y + alto, x:x + ancho], *[MARGEN] * 4,
                            cv2.BORDER_CONSTANT, value=255)
    qr = Image.fromarray(qr).resize([n * MODULO for n in qr.shape], Image.Resampling.NEAREST)
    salida = Image.new("L", (qr.width, qr.height + 44), 255)
    salida.paste(qr)
    ImageDraw.Draw(salida).multiline_text(
        (qr.width / 2, qr.height - 10), LEYENDA, fill=0, anchor="ma", align="center",
        spacing=6, font=ImageFont.truetype("segoeui.ttf", 13))
    salida.save(IMAGEN)
    print(f"{IMAGEN.name}: {salida.size} px, {ancho}x{alto} cuadros")


if __name__ == "__main__":
    crear()
