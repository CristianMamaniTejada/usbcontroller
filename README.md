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

## Archivos

- `usb_puertos.py`: lee los puertos mediante la API de Windows
- `visor_usb.py`: ventana e informe
- `test_usb.py`: pruebas (`python -m unittest`)
