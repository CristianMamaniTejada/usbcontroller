package com.usbcontroller.controlmobile;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.media.projection.MediaProjectionConfig;
import android.media.projection.MediaProjectionManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** Explica cada permiso, muestra si está dado y permite iniciar o detener el control. */
public final class MainActivity extends Activity {
    private static final int CAPTURA = 1;

    private final Handler reloj = new Handler(Looper.getMainLooper());
    private LinearLayout lista;
    private float dp;
    private String dibujado = "";

    @Override
    protected void onCreate(Bundle estado) {
        super.onCreate(estado);
        dp = getResources().getDisplayMetrics().density;
        lista = new LinearLayout(this);
        lista.setOrientation(LinearLayout.VERTICAL);
        lista.setPadding(px(20), px(24), px(20), px(32));
        ScrollView desplazable = new ScrollView(this);
        desplazable.addView(lista);
        setContentView(desplazable);
    }

    @Override
    protected void onResume() {
        super.onResume();
        actualizar.run();
    }

    @Override
    protected void onPause() {
        reloj.removeCallbacks(actualizar);
        super.onPause();
    }

    /** La sesión puede terminar sola, así que el estado se revisa cada segundo. */
    private final Runnable actualizar = new Runnable() {
        @Override
        public void run() {
            dibujar();
            reloj.postDelayed(this, 1000);
        }
    };

    private void dibujar() {
        boolean notificaciones = checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                == PackageManager.PERMISSION_GRANTED;
        boolean accesibilidad = ControlAccesibilidad.activado();
        boolean depuracion = Settings.Global.getInt(
                getContentResolver(), Settings.Global.ADB_ENABLED, 0) == 1;
        boolean enCurso = SesionService.enCurso();
        String estado = notificaciones + "," + accesibilidad + "," + depuracion + "," + enCurso;
        if (estado.equals(dibujado)) {
            return;
        }
        dibujado = estado;
        lista.removeAllViews();

        texto(lista, "ControlMobile", 28, R.color.texto, true, 0);
        texto(lista, "Maneja este celular desde tu PC, solo por el cable USB. "
                + "Actívalo únicamente con una PC de confianza.", 16, R.color.suave, false, 4);

        if (enCurso) {
            LinearLayout tarjeta = tarjeta();
            texto(tarjeta, "Control activo", 20, R.color.rojo, true, 0);
            texto(tarjeta, "La PC puede ver la pantalla"
                    + (accesibilidad ? ", tocar y escribir." : ". Sin Accesibilidad no puede tocar.")
                    + " También termina al desconectar el cable.", 15, R.color.suave, false, 4);
            boton(tarjeta, "Detener", R.color.rojo, v -> startService(
                    new Intent(this, SesionService.class).setAction(SesionService.DETENER)));
        }

        LinearLayout paso = paso("Notificaciones", notificaciones,
                "Muestra un aviso fijo con el botón Detener mientras haya control.");
        if (!notificaciones) {
            boton(paso, "Permitir notificaciones", R.color.verde, v -> requestPermissions(
                    new String[] {Manifest.permission.POST_NOTIFICATIONS}, 0));
        }

        paso = paso("Depuración USB", depuracion,
                "Conecta el celular con la PC por el cable. Android te pedirá aceptar esa PC.");
        if (!depuracion) {
            boton(paso, "Abrir opciones de desarrollador", R.color.verde,
                    v -> abrir(new Intent(Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS)));
        }

        paso = paso("Accesibilidad", accesibilidad,
                "Permite que la PC toque, deslice, escriba y use Inicio, Atrás y Recientes. "
                        + "No lee el contenido de tus apps.");
        if (!accesibilidad) {
            boton(paso, "Activar en Accesibilidad", R.color.verde,
                    v -> abrir(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)));
            texto(paso, "¿Sale en gris? Abre la información de la app, toca el menú ⋮ "
                    + "y elige «Permitir ajustes restringidos».", 14, R.color.suave, false, 10);
            boton(paso, "Información de la app", 0, v -> abrir(new Intent(
                    Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    Uri.fromParts("package", getPackageName(), null))));
        }

        if (!enCurso) {
            paso = tarjeta();
            texto(paso, "Iniciar el control", 20, R.color.texto, true, 0);
            texto(paso, "Android te pedirá permiso para mostrar la pantalla en la PC. "
                    + "Se pide cada vez. Evita abrir claves o datos privados.",
                    15, R.color.suave, false, 4);
            if (notificaciones) {
                boton(paso, "Iniciar", R.color.verde, v -> pedirCaptura());
            } else {
                texto(paso, "Primero permite las notificaciones.", 15, R.color.rojo, false, 10);
            }
        }
    }

    private void pedirCaptura() {
        MediaProjectionManager m = getSystemService(MediaProjectionManager.class);
        startActivityForResult(Build.VERSION.SDK_INT >= 34
                ? m.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay())
                : m.createScreenCaptureIntent(), CAPTURA);
    }

    @Override
    protected void onActivityResult(int pedido, int resultado, Intent datos) {
        if (pedido == CAPTURA && resultado == RESULT_OK && datos != null) {
            startForegroundService(new Intent(this, SesionService.class)
                    .putExtra(SesionService.PERMISO, datos));
        }
    }

    private void abrir(Intent ajustes) {
        try {
            startActivity(ajustes);
        } catch (android.content.ActivityNotFoundException e) {
            startActivity(new Intent(Settings.ACTION_SETTINGS));
        }
    }

    private LinearLayout paso(String titulo, boolean listo, String explicacion) {
        LinearLayout tarjeta = tarjeta();
        texto(tarjeta, titulo, 18, R.color.texto, true, 0);
        texto(tarjeta, listo ? "Permitido" : "Falta permitir", 14,
                listo ? R.color.verde : R.color.rojo, true, 2);
        texto(tarjeta, explicacion, 15, R.color.suave, false, 4);
        return tarjeta;
    }

    private LinearLayout tarjeta() {
        LinearLayout tarjeta = new LinearLayout(this);
        tarjeta.setOrientation(LinearLayout.VERTICAL);
        tarjeta.setPadding(px(18), px(16), px(18), px(16));
        GradientDrawable fondo = new GradientDrawable();
        fondo.setColor(getColor(R.color.tarjeta));
        fondo.setCornerRadius(px(14));
        tarjeta.setBackground(fondo);
        agregar(lista, tarjeta, 14);
        return tarjeta;
    }

    private void texto(LinearLayout en, String texto, int tamano, int color, boolean fuerte, int arriba) {
        TextView vista = new TextView(this);
        vista.setText(texto);
        vista.setTextSize(tamano);
        vista.setTextColor(getColor(color));
        if (fuerte) {
            vista.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        }
        agregar(en, vista, arriba);
    }

    private void boton(LinearLayout en, String texto, int color, View.OnClickListener accion) {
        Button boton = new Button(this);
        boton.setText(texto);
        boton.setAllCaps(false);
        boton.setTextSize(16);
        boton.setMinHeight(px(48));
        if (color != 0) {
            boton.setBackgroundTintList(ColorStateList.valueOf(getColor(color)));
            boton.setTextColor(getColor(R.color.sobre_color));
        }
        boton.setOnClickListener(accion);
        agregar(en, boton, 12);
    }

    private void agregar(LinearLayout en, View vista, int arriba) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        p.topMargin = px(arriba);
        en.addView(vista, p);
    }

    private int px(int n) {
        return Math.round(n * dp);
    }
}
