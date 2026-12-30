package lab.gela.liv;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.SystemClock;
import android.util.Base64;
import android.util.Log;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONException;
import org.json.JSONObject;

/** «Oye LIV» en este aparato: lo mismo que hace nucleo/oye.py en el PC. La ventana le pasa lo que suena (ui/atenta.js) y contesta si era su
 *  nombre. Ni se guarda ni sale de aqui. Viene apagado, y solo escucha con LIV delante. */
final class Atenta {
    interface Dice {
        void con(String json);
    }

    private static final String MODELO = "oye_liv.onnx";
    private static final int CABE = 16000 * 2 * 20 / 3 * 4 + 4;          // veinte segundos de una vez, como mucho
    private static final long CALLADA = 2500;                           // tras oir su nombre no se vuelve a contar enseguida
    private static final ExecutorService MANO = Executors.newSingleThreadExecutor();
    private static Oreja oreja;                                          // estas dos, solo en su hilo
    private static long hasta;

    private Atenta() {}

    /** Lo que tiene que valer para darlo por dicho: los numeros de nucleo/oye.py. */
    static double umbral(String como) {
        return "prudente".equals(como) ? .75 : "atenta".equals(como) ? .3 : .5;
    }

    static boolean puesta(Context c) {
        return Casa.notas(c).getBoolean("oye", false);
    }

    static JSONObject estado(Context c) {
        boolean hay = false;
        try (InputStream i = c.getAssets().open(MODELO)) {
            hay = true;
        } catch (IOException e) {
            // un servidor que no lo ha puesto
        }
        try {
            return new JSONObject().put("hay", hay).put("listo", true).put("puesto", hay && puesta(c)).put("sensible", Casa.notas(c).getString("oye_sensible", "normal"));
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    static void pon(Context c, String dato) throws JSONException {
        JSONObject d = new JSONObject(dato);
        SharedPreferences.Editor e = Casa.notas(c).edit();
        if (d.has("puesto")) e.putBoolean("oye", d.getBoolean("puesto"));
        String como = d.optString("sensible");
        if (como.equals("prudente") || como.equals("normal") || como.equals("atenta")) e.putString("oye_sensible", como);
        e.apply();
        if (d.has("puesto") && !d.getBoolean("puesto")) MANO.execute(() -> oreja = null);        // apagada no se queda en la memoria
    }

    static void oye(Context c, String trozo, boolean empieza, Dice dice) {
        Context app = c.getApplicationContext();
        MANO.execute(() -> {
            String sale;
            try {
                if (trozo.length() > CABE) throw new IllegalArgumentException("demasiado largo");
                if (oreja == null) {
                    long t = SystemClock.elapsedRealtime();
                    oreja = new Oreja(lee(app));
                    Log.i("LIV", "oreja lista en " + (SystemClock.elapsedRealtime() - t) + " ms");
                }
                if (empieza) oreja.olvida();
                float vale = oreja.oye(Base64.decode(trozo, Base64.DEFAULT));
                long ahora = SystemClock.elapsedRealtime();
                boolean llama = vale >= umbral(Casa.notas(app).getString("oye_sensible", "normal")) && ahora >= hasta;
                if (llama) {
                    hasta = ahora + CALLADA;
                    oreja.olvida();
                    Log.i("LIV", "han dicho su nombre");
                }
                sale = "{\"llama\":" + llama + "}";
            } catch (IOException | RuntimeException | OutOfMemoryError e) {
                oreja = null;
                Log.w("LIV", "la oreja no va: " + e);
                sale = "{\"error\":\"Lo que reconoce «Oye LIV» no arranca en este aparato.\"}";
            }
            dice.con(sale);
        });
    }

    private static byte[] lee(Context c) throws IOException {
        try (InputStream de = c.getAssets().open(MODELO)) {
            ByteArrayOutputStream a = new ByteArrayOutputStream(8 << 20);
            byte[] b = new byte[1 << 16];
            for (int n; (n = de.read(b)) > 0; ) a.write(b, 0, n);
            return a.toByteArray();
        }
    }
}
