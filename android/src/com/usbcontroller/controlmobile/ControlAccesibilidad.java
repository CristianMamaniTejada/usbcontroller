package com.usbcontroller.controlmobile;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.accessibilityservice.InputMethod;
import android.graphics.Color;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.media.AudioManager;
import android.os.Handler;
import android.os.Looper;
import android.util.DisplayMetrics;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;
import android.widget.TextView;

/** Ejecuta toques, teclas y texto. Solo actúa durante una sesión iniciada por la persona. */
public final class ControlAccesibilidad extends AccessibilityService {
    private static volatile ControlAccesibilidad instancia;

    private final Handler principal = new Handler(Looper.getMainLooper());
    private TextView indicador;

    static boolean activado() {
        return instancia != null;
    }

    /** El servicio, o null si falta el permiso o no hay una sesión en curso. */
    static ControlAccesibilidad actual() {
        return SesionService.enCurso() ? instancia : null;
    }

    /** Muestra u oculta el aviso en pantalla de que hay control desde la PC. */
    static void actualizarIndicador() {
        ControlAccesibilidad control = instancia;
        if (control != null) {
            control.principal.post(control::indicador);
        }
    }

    @Override
    protected void onServiceConnected() {
        instancia = this;
        indicador();
    }

    @Override
    public void onDestroy() {
        instancia = null;
        quitarIndicador();
        super.onDestroy();
    }

    @Override
    public boolean onUnbind(android.content.Intent intent) {
        instancia = null;
        quitarIndicador();
        return super.onUnbind(intent);
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent evento) {}

    @Override
    public void onInterrupt() {}

    String trazo(float[] puntos, int ms) {
        DisplayMetrics m = SesionService.medidas(this);
        Path camino = new Path();
        for (int i = 0; i < puntos.length; i += 2) {
            float x = puntos[i] * (m.widthPixels - 1);
            float y = puntos[i + 1] * (m.heightPixels - 1);
            if (i == 0) {
                camino.moveTo(x, y);
            } else {
                camino.lineTo(x, y);
            }
        }
        GestureDescription gesto = new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(camino, 0, ms))
                .build();
        return dispatchGesture(gesto, null, null) ? null : "Android no aceptó el gesto.";
    }

    String tecla(String nombre) {
        switch (nombre) {
            case "atras": return accion(GLOBAL_ACTION_BACK);
            case "inicio": return accion(GLOBAL_ACTION_HOME);
            case "recientes": return accion(GLOBAL_ACTION_RECENTS);
            case "notificaciones": return accion(GLOBAL_ACTION_NOTIFICATIONS);
            case "ajustes_rapidos": return accion(GLOBAL_ACTION_QUICK_SETTINGS);
            case "bloquear": return accion(GLOBAL_ACTION_LOCK_SCREEN);
            case "volumen_mas": return volumen(AudioManager.ADJUST_RAISE);
            case "volumen_menos": return volumen(AudioManager.ADJUST_LOWER);
            case "entrar": return pulsar(KeyEvent.KEYCODE_ENTER);
            case "borrar": return pulsar(KeyEvent.KEYCODE_DEL);
            case "suprimir": return pulsar(KeyEvent.KEYCODE_FORWARD_DEL);
            case "tabulador": return pulsar(KeyEvent.KEYCODE_TAB);
            case "izquierda": return pulsar(KeyEvent.KEYCODE_DPAD_LEFT);
            case "derecha": return pulsar(KeyEvent.KEYCODE_DPAD_RIGHT);
            case "arriba": return pulsar(KeyEvent.KEYCODE_DPAD_UP);
            case "abajo": return pulsar(KeyEvent.KEYCODE_DPAD_DOWN);
            default: return "Tecla desconocida.";
        }
    }

    String escribir(String texto) {
        InputMethod.AccessibilityInputConnection campo = campo();
        if (campo == null) {
            return "Toca primero un campo de texto en el celular.";
        }
        campo.commitText(texto, 1, null);
        return null;
    }

    private String accion(int codigo) {
        return performGlobalAction(codigo) ? null : "Android no aceptó la acción.";
    }

    private String volumen(int sentido) {
        getSystemService(AudioManager.class)
                .adjustSuggestedStreamVolume(sentido, AudioManager.STREAM_MUSIC, AudioManager.FLAG_SHOW_UI);
        return null;
    }

    private String pulsar(int codigo) {
        InputMethod.AccessibilityInputConnection campo = campo();
        if (campo == null) {
            return "Toca primero un campo de texto en el celular.";
        }
        campo.sendKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN, codigo));
        campo.sendKeyEvent(new KeyEvent(KeyEvent.ACTION_UP, codigo));
        return null;
    }

    private InputMethod.AccessibilityInputConnection campo() {
        InputMethod metodo = getInputMethod();
        return metodo == null || !metodo.getCurrentInputStarted()
                ? null : metodo.getCurrentInputConnection();
    }

    private void indicador() {
        if (!SesionService.enCurso()) {
            quitarIndicador();
            return;
        }
        if (indicador != null) {
            return;
        }
        float dp = getResources().getDisplayMetrics().density;
        TextView vista = new TextView(this);
        vista.setText("Control USB activo");
        vista.setTextColor(Color.WHITE);
        vista.setTextSize(12);
        vista.setPadding((int) (12 * dp), (int) (4 * dp), (int) (12 * dp), (int) (4 * dp));
        GradientDrawable fondo = new GradientDrawable();
        fondo.setColor(0xE6A32020);
        fondo.setCornerRadius(14 * dp);
        vista.setBackground(fondo);
        // También mantiene la pantalla encendida: si se apaga, Android corta la sesión.
        WindowManager.LayoutParams p = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                        | WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON,
                PixelFormat.TRANSLUCENT);
        p.gravity = Gravity.TOP | Gravity.CENTER_HORIZONTAL;
        getSystemService(WindowManager.class).addView(vista, p);
        indicador = vista;
    }

    private void quitarIndicador() {
        if (indicador != null) {
            getSystemService(WindowManager.class).removeView(indicador);
            indicador = null;
        }
    }
}
