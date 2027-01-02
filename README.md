# Visor USB y ControlMobile: controla un celular Android desde la PC por cable

Este proyecto reúne dos herramientas para Windows. **Visor USB** muestra en vivo qué hay conectado en cada puerto y ayuda a saber por qué un celular no aparece. **ControlMobile** es la app Android que permite ver la pantalla del celular en la PC y manejarla con el mouse y el teclado.

El Explorador de archivos solo muestra lo que se conectó bien. Visor USB también enseña los dispositivos que fallan al identificarse y los puertos donde algo se conecta y se corta. Solo lee información, sin cambiar nada en los dispositivos.

## Diagnosticar un puerto USB

Necesitas Windows y Python 3.10 o posterior con Tkinter.

```bash
git clone https://github.com/CristianMamaniTejada/usbcontroller.git
cd usbcontroller
python visor_usb.py
```

También puedes hacer doble clic en `Abrir Visor USB.bat`. Para obtener un informe en texto:

```bash
python visor_usb.py --texto
```

| Aviso | Qué significa |
| --- | --- |
| Celular | Hay conexión de datos |
| Se conecta y se corta | Falla el contacto: cable, conector o puerto |
| Falló al identificarse | La PC nota algo, pero la comunicación falla |
| Ningún celular detectado | Los datos no llegan: cable solo de carga o puerto |

## Controlar un celular Android

Necesitas Android 13 o posterior. Prepara la PC la primera vez:

```bash
pip install pillow
python preparar.py
```

`preparar.py` descarga `adb` desde Google, después de pedirte que aceptes su licencia, y comprueba el archivo.

1. Activa la depuración USB en el celular, conéctalo y pulsa **Activar control** en Visor USB. El programa deja `controlmobile.apk` en Descargas del celular.
2. Instala ControlMobile y ábrela.
3. Aprueba cada permiso. La app explica para qué sirve.
4. Toca **Iniciar**. La pantalla aparece en la PC.

Otra forma de instalar la app es escanear este QR o usar el [enlace directo al APK](https://github.com/CristianMamaniTejada/usbcontroller/raw/main/apk/controlmobile.apk).

![QR para descargar ControlMobile para Android](apk/qr.png)

### El control siempre es visible y autorizado

Úsalo solo con un celular tuyo o con permiso de su dueño. Cada sesión empieza con un toque en el teléfono y una notificación fija la muestra mientras dura. Termina al tocar **Detener**, apagar la pantalla o desconectar el cable.

ControlMobile no pide permiso de internet: la pantalla viaja por el cable. Al terminar puedes desactivar la depuración USB en Ajustes.

## Tecnologías

- Python y Tkinter, con la API de Windows para leer los puertos.
- Pillow para mostrar la pantalla del celular.
- Java para la app Android, sin Gradle ni AndroidX.
- `adb` para la comunicación por cable.

## Estructura

```
visor_usb.py         ventana principal
usb_puertos.py       lectura de los puertos
control_movil.py     adb y protocolo de control
ventana_control.py   pantalla del celular, mouse y teclado
android/             código de ControlMobile
apk/                 APK firmado y QR de descarga
preparar.py          descarga las herramientas de Android
compilar_apk.py      compila, firma y verifica el APK
```

## Desarrollo

```bash
python -m unittest          # pruebas, sin celular
python preparar.py --sdk    # herramientas para compilar
python compilar_apk.py      # crea apk/controlmobile.apk
```

Las reglas del proyecto y el protocolo están en [CLAUDE.md](CLAUDE.md).

## Limitaciones

- Las pantallas protegidas, como las de los bancos, se ven en negro.
- Las tildes, la ñ y los emojis pasan por el portapapeles del celular y reemplazan lo que tenías copiado. Se borran a los 3 segundos.
- Play Protect puede bloquear la instalación del APK. Ocurrió en la prueba con un Samsung A53.

## Estado

ControlMobile está en la versión 1.1. La 1.0 se probó en un Samsung A53 con Android 16: se pudo ver la pantalla y tocarla desde la PC. La 1.1 cambió la forma de enviar los toques y hasta ahora solo pasó por un celular simulado, así que le falta la prueba en un equipo real.
