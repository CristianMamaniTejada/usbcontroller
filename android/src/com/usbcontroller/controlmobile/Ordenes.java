package com.usbcontroller.controlmobile;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Valida cada orden que llega por el cable y la pasa al servicio de accesibilidad. */
final class Ordenes {
    static final int MAX_PUNTOS = 300;
    static final int MAX_TEXTO = 2000;
    static final int MAX_MS = 15_000;

    private Ordenes() {}

    /** Devuelve un aviso para la persona, o null si la orden se aceptó. */
    static String ejecutar(byte[] contenido) throws JSONException {
        JSONObject orden = new JSONObject(new String(contenido, java.nio.charset.StandardCharsets.UTF_8));
        ControlAccesibilidad control = ControlAccesibilidad.actual();
        if (control == null) {
            return "Activa Accesibilidad en ControlMobile para poder tocar y escribir.";
        }
        switch (orden.getString("orden")) {
            case "trazo":
                return control.trazo(puntos(orden.getJSONArray("puntos")),
                        Math.max(1, Math.min(MAX_MS, orden.getInt("ms"))));
            case "tecla":
                return control.tecla(orden.getString("tecla"));
            case "texto":
                String texto = orden.getString("texto");
                if (texto.length() > MAX_TEXTO) {
                    throw new JSONException("Texto demasiado largo");
                }
                return control.escribir(texto);
            default:
                throw new JSONException("Orden desconocida");
        }
    }

    /** Pares x, y entre 0 y 1. */
    private static float[] puntos(JSONArray lista) throws JSONException {
        int n = lista.length();
        if (n == 0 || n > MAX_PUNTOS) {
            throw new JSONException("Cantidad de puntos inválida");
        }
        float[] salida = new float[n * 2];
        for (int i = 0; i < n; i++) {
            JSONArray punto = lista.getJSONArray(i);
            for (int eje = 0; eje < 2; eje++) {
                double valor = punto.getDouble(eje);
                if (!(valor >= 0 && valor <= 1)) {
                    throw new JSONException("Punto fuera de la pantalla");
                }
                salida[i * 2 + eje] = (float) valor;
            }
        }
        return salida;
    }
}
