# Visor USB + ControlMobile

Programa de Windows que muestra los puertos USB y controla un celular Android
por cable. Objetivo: **control completo, pero siempre autorizado por quien
tiene el celular en la mano**.

## Reglas de autorización (no se negocian)

1. Cada permiso lo concede la persona en la pantalla del celular. Nunca se
   concede por `adb` (`settings put`, `pm grant`, `appops`) ni tocando por ella
   los diálogos de permiso. `adb` tiene ese poder; no lo usamos.
2. El control se ve siempre: ícono en el menú de apps, notificación fija con
   «Detener» y el aviso de captura de Android mientras dura la sesión. Nada de
   modo oculto.
3. Cada sesión empieza con un toque en «Iniciar» y el permiso de captura de
   Android. No se reanuda sola, ni al encender el celular.
4. Detener es inmediato: desde la app, la notificación, el programa de la PC o
   desconectando el cable. Sin PC conectada, la sesión caduca a los 2 minutos.
   Los toques y el teclado van por `adb` (`input`), pero solo desde `Sesion` y
   mientras la conexión con la app siga abierta. Al cortarse, lo pendiente se
   descarta; como mucho termina un deslizamiento de medio segundo.
5. La app no declara el permiso `INTERNET`. Nada sale del cable.
6. La app solo atiende al usuario `shell` (UID 2000), es decir, a una PC
   aceptada en «¿Permitir depuración USB?». Rechaza a las demás apps.
7. No se evitan las protecciones de Android: pantallas seguras (bancos) se ven
   en negro, y no se toca la pantalla de bloqueo: la sesión termina al apagarse
   la pantalla. No se pide Accesibilidad ni se disfraza la app ante Play Protect.
8. No se guardan ni registran texto escrito, imágenes ni números de serie. El
   texto que pasa por el portapapeles se marca como privado y se borra a los 3 s.
9. Antes de la primera conexión, la PC pregunta y recuerda que el celular debe
   ser propio o contar con permiso de su dueño.
10. El APK se comparte con un QR o enlace que cada persona decide abrir; el QR
    lleva escrito qué hace la app y la app lo explica antes de pedir permisos.
    Nunca se envía a celulares que no lo pidieron.

Si un pedido choca con una regla, explicar el choque y proponer la variante
autorizada. Cambiar una regla requiere que el usuario lo pida expresamente.

## Reglas de código

- Textos, nombres y comentarios en español, con trato de «tú».
- PC: Python 3.10+, Tkinter y Pillow. Sin más dependencias.
- Android: Java sin Gradle ni AndroidX. `minSdk` 33, porque desde ahí se puede
  marcar como privado lo que se copia al portapapeles.
- Lo que entra por el cable se valida en el celular: tamaño, tipo y rango.
- Los programas externos se llaman con lista de argumentos, nunca con `shell=True`.
- Lo que bloquea (adb, red, puertos) va en un hilo; Tkinter solo en el principal.
- Nunca subir: `herramientas/`, `construido/`, claves de firma, datos
  personales. El repositorio es público; los commits usan el correo `noreply`.

## Mapa

| Archivo | Qué hace |
| --- | --- |
| `visor_usb.py` | Ventana principal y botón «Activar control» |
| `usb_puertos.py` | Lectura de puertos USB con la API de Windows |
| `control_movil.py` | adb, envío del APK y protocolo, sin interfaz |
| `ventana_control.py` | Pantalla del celular, mouse, teclado y botones |
| `ventana_qr.py`, `crear_qr.py` | QR que descarga el APK desde GitHub; crear la imagen |
| `android/` | Código de ControlMobile |
| `apk/controlmobile.apk` | APK firmado que envía el programa |
| `preparar.py` | Descarga y verifica el SDK de Android |
| `compilar_apk.py` | Compila, firma y verifica el APK |
| `test_*.py` | Pruebas sin hardware: `python -m unittest` |

## Cómo viaja el control

- Pantalla: app → socket `localabstract:controlmobile` → cable → servidor `adb`
  local → PC. Esta conexión es la sesión.
- Toques y teclas: PC → servidor `adb` local → cable → `exec:input …`, de a uno.

No se abre ningún puerto de red propio.

Mensaje: 1 byte de tipo, 4 de longitud (big-endian) y contenido.

| Tipo | Sentido | Contenido |
| --- | --- | --- |
| `I` | celular → PC | JSON: protocolo, versión, modelo, Android, ancho y alto. Se repite al girar |
| `F` | celular → PC | Imagen JPEG de la pantalla |
| `L` | PC → celular | Listo para otra imagen (evita que se acumulen) |
| `T` | PC → celular | Texto para copiar al portapapeles: ñ, tildes, emojis o texto largo |
| `T` | celular → PC | Vacío: ya está copiado y se puede pegar |

## Probado en un celular real

La 1.1 (sin Accesibilidad, toques por `adb`) solo se probó con un celular
simulado. Lo que sigue es de la 1.0, que tocaba con Accesibilidad.

Samsung A53 (SM-A536E), Android 16, ControlMobile 1.0, 31/12/2026.

- Funciona: envío del APK, permisos en pantalla, ver la pantalla, tocar desde la
  PC, notificación fija, indicador, batería y captura.
- Play Protect bloqueó el APK abierto desde Descargas; se instaló con
  `adb install`, con permiso del dueño y Play Protect activo.
- Falta probar: escribir texto, girar la pantalla, enviar archivos, desconectar
  el cable, bloquear durante la sesión y el límite de 2 minutos sin PC.
