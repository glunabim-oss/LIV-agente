package lab.gela.liv;

import android.content.Context;
import android.content.SharedPreferences;
import android.webkit.CookieManager;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;

/** El servidor de LIV al que pertenece esta app. Su direccion la pone el mismo al entregarla (nucleo/app_android.py). */
final class Casa {
    private static String direccion;

    private Casa() {}

    /** Algo que el servidor ha contestado que no, con sus palabras. */
    static final class No extends IOException {
        final int estado;

        No(int estado, String dice) {
            super(dice);
            this.estado = estado;
        }
    }

    static synchronized String direccion(Context c) {
        if (direccion == null) {
            String dicha = "";
            try (InputStream de = c.getAssets().open("servidor.txt")) {
                dicha = new String(todo(de, 400), StandardCharsets.UTF_8).trim();
                URI u = URI.create(dicha);
                if (!"https".equals(u.getScheme()) || u.getHost() == null || u.getUserInfo() != null || !u.getRawPath().isEmpty()) dicha = "";
            } catch (IOException | IllegalArgumentException e) {
                dicha = "";
            }
            direccion = dicha;
        }
        return direccion;
    }

    /** Si esa pagina es de LIV: solo en las suyas entra la app, y todo lo demas lo abre el navegador. */
    static boolean esSuya(Context c, String url) {
        String casa = direccion(c);
        return !casa.isEmpty() && url != null && (url.equals(casa) || url.startsWith(casa + "/"));
    }

    static SharedPreferences notas(Context c) {
        return c.getSharedPreferences("liv", Context.MODE_PRIVATE);
    }

    /** Preguntar algo al servidor siendo este aparato: lleva la misma galleta que la ventana, y vale lo que ella. */
    static byte[] pide(Context c, String ruta, JSONObject dato, int plazo, int cabe) throws IOException {
        String casa = direccion(c);
        String galletas = CookieManager.getInstance().getCookie(casa);
        HttpURLConnection con = (HttpURLConnection) new URL(casa + ruta).openConnection();
        try {
            con.setConnectTimeout(plazo);
            con.setReadTimeout(plazo);
            con.setInstanceFollowRedirects(false);
            con.setRequestMethod("POST");
            con.setDoOutput(true);
            con.setRequestProperty("Content-Type", "application/json");
            con.setRequestProperty("Origin", casa);
            if (galletas != null) con.setRequestProperty("Cookie", galletas);
            con.getOutputStream().write(dato.toString().getBytes(StandardCharsets.UTF_8));
            int estado = con.getResponseCode();
            if (estado == 200) {
                try (InputStream de = con.getInputStream()) {
                    return todo(de, cabe);
                }
            }
            String dice = "";
            try (InputStream de = con.getErrorStream()) {
                if (de != null) dice = new JSONObject(new String(todo(de, 65536), StandardCharsets.UTF_8)).optString("error");
            } catch (org.json.JSONException e) {
                dice = "";
            }
            throw new No(estado, dice);
        } finally {
            con.disconnect();
        }
    }

    private static byte[] todo(InputStream de, int cabe) throws IOException {
        ByteArrayOutputStream sale = new ByteArrayOutputStream();
        byte[] trozo = new byte[16384];
        for (int n; (n = de.read(trozo)) > 0; ) {
            if (sale.size() + n > cabe) throw new IOException("demasiado grande");
            sale.write(trozo, 0, n);
        }
        return sale.toByteArray();
    }
}
