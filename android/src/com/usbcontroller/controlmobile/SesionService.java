package com.usbcontroller.controlmobile;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.Bitmap;
import android.graphics.PixelFormat;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.Image;
import android.media.ImageReader;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.net.LocalServerSocket;
import android.net.LocalSocket;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.Looper;
import android.os.Process;
import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import android.util.DisplayMetrics;
import android.view.Display;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;

/**
 * Una sesión de control: empieza con el permiso de captura que da la persona y
 * termina al tocar «Detener», al irse la PC o si nadie se conecta en 2 minutos.
 */
public final class SesionService extends Service {
    static final String PROTOCOLO = "1";
    static final String DETENER = "detener";
    static final String PERMISO = "permiso";

    private static final String SOCKET = "controlmobile";
    private static final String CANAL = "sesion";
    private static final int ESPERA_MS = 120_000;
    private static final int MAX_MENSAJE = 64 * 1024;
    private static final int LADO_CORTO = 720;
    private static final int CALIDAD = 70;

    private static volatile boolean enCurso;

    private final Handler principal = new Handler(Looper.getMainLooper());
    private final Object salidaLibre = new Object();
    private HandlerThread hilo;
    private Handler captura;
    private MediaProjection proyeccion;
    private VirtualDisplay pantalla;
    private ImageReader lector;
    private LocalServerSocket servidor;
    private volatile LocalSocket cliente;
    private DataOutputStream salida;
    private boolean terminando;

    // Solo se usan en el hilo de captura.
    private Bitmap cuadro;
    private int ancho;
    private int alto;
    private boolean hayNuevo;
    private boolean pedido;

    static boolean enCurso() {
        return enCurso;
    }

    static DisplayMetrics medidas(Context contexto) {
        DisplayMetrics m = new DisplayMetrics();
        contexto.getSystemService(DisplayManager.class)
                .getDisplay(Display.DEFAULT_DISPLAY).getRealMetrics(m);
        return m;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int banderas, int id) {
        if (intent == null || DETENER.equals(intent.getAction())) {
            terminar();
            return START_NOT_STICKY;
        }
        Intent permiso = intent.getParcelableExtra(PERMISO, Intent.class);
        if (enCurso || permiso == null) {
            return START_NOT_STICKY;
        }
        startForeground(1, notificacion("Esperando a la PC"),
                ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION);
        try {
            proyeccion = getSystemService(MediaProjectionManager.class)
                    .getMediaProjection(android.app.Activity.RESULT_OK, permiso);
            hilo = new HandlerThread("captura");
            hilo.start();
            captura = new Handler(hilo.getLooper());
            proyeccion.registerCallback(new MediaProjection.Callback() {
                @Override
                public void onStop() {
                    terminar();
                }
            }, principal);
            servidor = new LocalServerSocket(SOCKET);
        } catch (IOException | RuntimeException e) {
            terminar();
            return START_NOT_STICKY;
        }
        enCurso = true;
        ControlAccesibilidad.actualizarIndicador();
        captura.post(this::ajustarPantalla);
        getSystemService(DisplayManager.class).registerDisplayListener(giros, captura);
        principal.postDelayed(caducar, ESPERA_MS);
        new Thread(this::atender, "cable").start();
        return START_NOT_STICKY;
    }

    private final Runnable caducar = () -> {
        if (cliente == null) {
            terminar();
        }
    };

    private final DisplayManager.DisplayListener giros = new DisplayManager.DisplayListener() {
        @Override
        public void onDisplayAdded(int id) {}

        @Override
        public void onDisplayRemoved(int id) {}

        @Override
        public void onDisplayChanged(int id) {
            if (id == Display.DEFAULT_DISPLAY) {
                ajustarPantalla();
            }
        }
    };

    /** Crea la captura o la adapta cuando el celular gira. */
    private void ajustarPantalla() {
        if (!enCurso) {
            return;
        }
        DisplayMetrics m = medidas(this);
        float escala = Math.min(1f, LADO_CORTO / (float) Math.min(m.widthPixels, m.heightPixels));
        int nuevoAncho = Math.round(m.widthPixels * escala) & ~1;
        int nuevoAlto = Math.round(m.heightPixels * escala) & ~1;
        if (pantalla != null && nuevoAncho == ancho && nuevoAlto == alto) {
            return;
        }
        ancho = nuevoAncho;
        alto = nuevoAlto;
        hayNuevo = false;
        ImageReader anterior = lector;
        lector = ImageReader.newInstance(ancho, alto, PixelFormat.RGBA_8888, 2);
        lector.setOnImageAvailableListener(this::recibirImagen, captura);
        try {
            if (pantalla == null) {
                pantalla = proyeccion.createVirtualDisplay("ControlMobile", ancho, alto,
                        m.densityDpi, DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
                        lector.getSurface(), null, captura);
            } else {
                pantalla.resize(ancho, alto, m.densityDpi);
                pantalla.setSurface(lector.getSurface());
            }
        } catch (RuntimeException e) {
            terminar();
        }
        if (anterior != null) {
            anterior.close();
        }
    }

    private void recibirImagen(ImageReader origen) {
        if (origen != lector) {
            return;
        }
        try (Image imagen = origen.acquireLatestImage()) {
            if (imagen == null) {
                return;
            }
            Image.Plane plano = imagen.getPlanes()[0];
            int anchoReal = plano.getRowStride() / plano.getPixelStride();
            if (cuadro == null || cuadro.getWidth() != anchoReal || cuadro.getHeight() != alto) {
                cuadro = Bitmap.createBitmap(anchoReal, alto, Bitmap.Config.ARGB_8888);
            }
            cuadro.copyPixelsFromBuffer(plano.getBuffer());
            hayNuevo = true;
        }
        enviarImagen();
    }

    /** Envía la última imagen solo si la PC ya mostró la anterior. */
    private void enviarImagen() {
        if (!pedido || !hayNuevo) {
            return;
        }
        pedido = false;
        hayNuevo = false;
        Bitmap recorte = cuadro.getWidth() == ancho
                ? cuadro : Bitmap.createBitmap(cuadro, 0, 0, ancho, alto);
        ByteArrayOutputStream jpeg = new ByteArrayOutputStream(128 * 1024);
        recorte.compress(Bitmap.CompressFormat.JPEG, CALIDAD, jpeg);
        enviar('F', jpeg.toByteArray());
    }

    /** Espera a la PC y procesa sus mensajes hasta que se desconecte. */
    private void atender() {
        try {
            LocalSocket s = aceptarPc();
            cliente = s;
            synchronized (salidaLibre) {
                salida = new DataOutputStream(s.getOutputStream());
            }
            avisar("PC conectada. Toca Detener para terminar.");
            enviarJson('I', new JSONObject()
                    .put("protocolo", PROTOCOLO)
                    .put("version", getPackageManager().getPackageInfo(getPackageName(), 0).versionName)
                    .put("modelo", Build.MANUFACTURER + " " + Build.MODEL)
                    .put("android", Build.VERSION.RELEASE)
                    .put("accesibilidad", ControlAccesibilidad.activado()));
            DataInputStream entrada = new DataInputStream(s.getInputStream());
            while (true) {
                int tipo = entrada.readUnsignedByte();
                int largo = entrada.readInt();
                if (largo < 0 || largo > MAX_MENSAJE) {
                    throw new IOException("Mensaje inválido");
                }
                byte[] contenido = new byte[largo];
                entrada.readFully(contenido);
                if (tipo == 'L') {
                    captura.post(() -> {
                        pedido = true;
                        enviarImagen();
                    });
                } else if (tipo == 'C') {
                    String aviso = Ordenes.ejecutar(contenido);
                    if (aviso != null) {
                        enviarJson('E', new JSONObject().put("aviso", aviso));
                    }
                } else {
                    throw new IOException("Tipo desconocido");
                }
            }
        } catch (Exception e) {
            // Cable desconectado, PC cerrada u orden inválida: siempre se termina la sesión.
        } finally {
            terminar();
        }
    }

    /** Solo acepta conexiones de adb (usuario shell); rechaza a las demás apps del celular. */
    private LocalSocket aceptarPc() throws IOException {
        while (true) {
            LocalSocket s = servidor.accept();
            if (s.getPeerCredentials().getUid() == Process.SHELL_UID) {
                return s;
            }
            s.close();
        }
    }

    private void enviarJson(char tipo, JSONObject datos) {
        enviar(tipo, datos.toString().getBytes(StandardCharsets.UTF_8));
    }

    private void enviar(char tipo, byte[] contenido) {
        synchronized (salidaLibre) {
            if (salida == null) {
                return;
            }
            try {
                salida.writeByte(tipo);
                salida.writeInt(contenido.length);
                salida.write(contenido);
                salida.flush();
            } catch (IOException e) {
                terminar();
            }
        }
    }

    private void terminar() {
        if (Looper.myLooper() != Looper.getMainLooper()) {
            principal.post(this::terminar);
            return;
        }
        if (terminando) {
            return;
        }
        terminando = true;
        enCurso = false;
        principal.removeCallbacks(caducar);
        ControlAccesibilidad.actualizarIndicador();
        cerrarConexion();
        getSystemService(DisplayManager.class).unregisterDisplayListener(giros);
        if (proyeccion != null) {
            proyeccion.stop();
        }
        if (hilo != null) {
            captura.post(() -> {
                if (pantalla != null) {
                    pantalla.release();
                }
                if (lector != null) {
                    lector.close();
                }
                hilo.quitSafely();
            });
        }
        stopForeground(STOP_FOREGROUND_REMOVE);
        stopSelf();
    }

    private void cerrarConexion() {
        try {
            if (cliente != null) {
                cliente.shutdownInput();
                cliente.shutdownOutput();
                cliente.close();
            }
        } catch (IOException e) {
            // Ya estaba cerrada.
        }
        try {
            if (servidor != null) {
                // close() no despierta a accept(); shutdown() sí.
                Os.shutdown(servidor.getFileDescriptor(), OsConstants.SHUT_RDWR);
                servidor.close();
            }
        } catch (IOException | ErrnoException e) {
            // Ya estaba cerrado.
        }
    }

    @Override
    public void onDestroy() {
        terminar();
        super.onDestroy();
    }

    private void avisar(String texto) {
        if (enCurso) {
            getSystemService(NotificationManager.class).notify(1, notificacion(texto));
        }
    }

    private Notification notificacion(String texto) {
        NotificationChannel canal = new NotificationChannel(
                CANAL, "Sesión de control", NotificationManager.IMPORTANCE_LOW);
        getSystemService(NotificationManager.class).createNotificationChannel(canal);
        PendingIntent detener = PendingIntent.getService(this, 0,
                new Intent(this, SesionService.class).setAction(DETENER),
                PendingIntent.FLAG_IMMUTABLE);
        PendingIntent abrir = PendingIntent.getActivity(this, 0,
                new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, CANAL)
                .setSmallIcon(R.drawable.aviso)
                .setContentTitle("Control USB activo")
                .setContentText(texto)
                .setContentIntent(abrir)
                .setOngoing(true)
                .setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE)
                .addAction(new Notification.Action.Builder(null, "Detener", detener).build())
                .build();
    }
}
