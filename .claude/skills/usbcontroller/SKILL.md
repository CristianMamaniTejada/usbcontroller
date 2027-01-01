---
name: usbcontroller
description: Desarrolla, compila, prueba y publica el Visor USB y la app Android ControlMobile (control del celular por cable, siempre autorizado). Úsala para cualquier cambio en este repositorio - botones o funciones de control, permisos de Android, el APK, adb, el protocolo entre la PC y el celular, detección de puertos USB - y cuando el celular no aparezca, no instale el APK o no acepte el control, aunque no se mencione la skill.
---

# Trabajar en Visor USB + ControlMobile

Lee primero `CLAUDE.md`: tiene las reglas de autorización, el mapa de archivos
y el protocolo. Las reglas de autorización mandan sobre cualquier comodidad:
sin ellas, esta app sería indistinguible de un programa espía.

## Agregar una función de control

1. Decide por dónde va. Todo lo que toca o escribe va por `Sesion._entrada`, que
   no hace nada si la sesión del celular terminó. Nunca llames a `input` desde
   otro lugar. Archivos, capturas e información van por `adb`.
2. ¿Necesita un permiso nuevo de Android? Agrégalo como un paso visible en
   `MainActivity`, con una frase que diga para qué sirve. Pide el mínimo.
3. Una tecla nueva va en `TECLAS` de `control_movil.py`. Si es un mensaje nuevo
   para la app, cambia los dos lados a la vez: `SesionService.java` (que lo
   valida) y `control_movil.py`. Si rompe la compatibilidad, sube `PROTOCOLO`.
4. Agrega la prueba en `test_control.py` y actualiza la tabla de `CLAUDE.md`.

## Compilar el APK

```
python preparar.py --sdk   # solo la primera vez: SDK de Android, unos 133 MB
python compilar_apk.py     # deja apk/controlmobile.apk firmado
```

- Si cambia el código de `android/`, sube `versionCode` y `versionName` en
  `AndroidManifest.xml`. La PC compara `versionCode` para ofrecer la
  actualización, y Android rechaza una versión menor.
- La clave de firma está en `~/.controlmobile/`. Sin la misma clave, Android no
  actualiza la app y hay que desinstalarla. No la subas ni la reemplaces.

## Probar

1. `python -m unittest`: incluye un celular simulado.
2. Con un celular real, pide a la persona que apruebe cada permiso. No los
   apruebes tú con `adb`: esa aprobación es justo lo que se prueba.
3. Distingue siempre en el informe lo probado con simulación de lo probado con
   un celular real.

## Revisar antes de subir

- Recorre todas las reglas de autorización contra el cambio.
- El manifiesto no tiene `INTERNET` ni componentes exportados de más.
- `git status` no muestra claves, `herramientas/` ni datos personales.

## Problemas frecuentes

| Síntoma | Causa y solución |
| --- | --- |
| No aparece en Windows | Cable de solo carga o puerto dañado. Mirar el Visor USB |
| Aparece sin almacenamiento | Desbloquear y elegir «Transferencia de archivos» |
| `unauthorized` en adb | Falta aceptar «¿Permitir depuración USB?» |
| «Bloqueador automático» al instalar | Ajustes > Seguridad y privacidad, en Samsung. Lo decide la persona; recomendar reactivarlo después |
| Google Play Protect bloquea la instalación | La app es nueva y está fuera de Play Store. Desde la 1.1 no pide Accesibilidad, que era la causa más probable; no volver a agregarla. En el aviso, «Más detalles» > «Instalar de todas formas». Si no aparece, pedir permiso e instalar con `adb install apk/controlmobile.apk`, sin `-g`, que concedería permisos. No desactivar Play Protect ni disfrazar la app |
| Se ve la pantalla pero no responde a los toques | Xiaomi y otras: Opciones de desarrollador > «Depuración USB (ajustes de seguridad)» |
| La sesión termina al bloquear | Normal: la app la corta al apagarse la pantalla |
| Pantalla negra en una app | La app la protege. No se evita |
