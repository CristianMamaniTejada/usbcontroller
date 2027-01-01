# Visor USB

Programa para Windows que muestra en vivo qué hay conectado en cada puerto USB
y ayuda a saber por qué un celular no aparece.

A diferencia del Explorador de archivos, también muestra los dispositivos que
fallan al identificarse y los puertos donde algo se conecta y se corta.
Solo lee información: no cambia nada en los dispositivos.

## Uso

Necesita Python 3.10 o posterior con Tkinter. No hay que instalar nada más.

- Doble clic en `Abrir Visor USB.bat`, o `python visor_usb.py`
- Informe en texto: `python visor_usb.py --texto`

| Aviso | Qué significa |
| --- | --- |
| Celular | Hay conexión de datos |
| Se conecta y se corta | Falla el contacto: cable, conector o puerto |
| Falló al identificarse | La PC nota algo, pero la comunicación falla |
| Ningún celular detectado | Los datos no llegan: cable solo de carga o puerto |

## Controlar un celular Android

Necesita Android 13 o posterior, `pip install pillow` y, la primera vez,
`python preparar.py` para descargar `adb` de Google.

Para instalar la app en otro celular, pulsa **QR de descarga** y escanéalo.
Funciona con cualquier conexión a internet. También puedes usar el
[enlace directo](https://github.com/CristianMamaniTejada/usbcontroller/raw/main/apk/controlmobile.apk).

1. Conecta el celular y pulsa **Activar control**. El programa deja
   `controlmobile.apk` en Descargas del celular.
2. En el celular, instala ControlMobile y ábrela.
3. Aprueba cada permiso. La app explica para qué sirve cada uno.
4. Toca **Iniciar**. La pantalla aparece en la PC y se maneja con mouse y teclado.

Úsalo solo con un celular tuyo o con permiso de su dueño. Cada permiso se
aprueba en el celular y el control siempre se ve en su pantalla. Termina al
tocar **Detener**, apagar la pantalla o desconectar el cable. ControlMobile no
usa internet.

Las letras con tilde, la ñ y los emojis se pegan con el portapapeles del celular,
así que reemplazan lo que tenías copiado. Se borran a los 3 segundos.

Al terminar, puedes desactivar la depuración USB en Ajustes.

## Desarrollo

Las reglas, el mapa de archivos y el protocolo están en [CLAUDE.md](CLAUDE.md).

```
python -m unittest         # pruebas
python preparar.py --sdk   # SDK de Android para compilar
python compilar_apk.py     # crea apk/controlmobile.apk
```
