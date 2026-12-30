package lab.gela.liv;

import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Handler;
import android.os.Looper;
import java.security.GeneralSecurityException;
import java.security.KeyPair;
import java.security.SecureRandom;
import java.security.interfaces.ECPublicKey;
import org.json.JSONException;
import org.json.JSONObject;

/** Por donde le llegan los avisos con la app cerrada: los servicios de Google de la tablet, igual que los recibe Chrome. Se apunta con la
 *  llave publica del servidor de LIV, sin cuenta ni proyecto en Google, y el servidor los manda como a cualquier navegador. */
final class Empuje {
    interface Dice {
        void con(JSONObject que);
    }

    private static final String GOOGLE = "com.google.android.gms";
    private static final int ESPERA = 12000, VECES = 8;      // recien encendida, Google tarda mas de un minuto
    private static final Handler MANO = new Handler(Looper.getMainLooper());
    private static Dice espera;
    private static int vez;

    private Empuje() {}

    static boolean puede(Context c) {
        try {
            return c.getPackageManager().getApplicationInfo(GOOGLE, 0).enabled;
        } catch (PackageManager.NameNotFoundException e) {
            return false;
        }
    }

    /** En el hilo de la ventana. Lo que da es lo mismo que daria un navegador: la direccion y las dos llaves. */
    static void suscribe(Context c, String firma, Dice dice) {
        Context app = c.getApplicationContext();
        SharedPreferences notas = Casa.notas(app);
        try {
            if (Cifra.de64(firma).length != 65) throw new IllegalArgumentException();
            if (!firma.equals(notas.getString("firma", "")) || notas.getString("privada", "").isEmpty()) {
                KeyPair son = Cifra.llaves();
                byte[] secreto = new byte[16], canal = new byte[9];
                new SecureRandom().nextBytes(secreto);
                new SecureRandom().nextBytes(canal);
                notas.edit().putString("firma", firma).putString("privada", Cifra.b64(son.getPrivate().getEncoded()))
                    .putString("publica", Cifra.b64(Cifra.punto((ECPublicKey) son.getPublic()))).putString("secreto", Cifra.b64(secreto))
                    .putString("canal", Cifra.b64(canal)).remove("ficha").commit();
            }
        } catch (GeneralSecurityException | IllegalArgumentException e) {
            dice.con(mal("No he podido preparar los avisos en este aparato."));
            return;
        }
        if (!notas.getString("ficha", "").isEmpty()) {
            dice.con(suya(notas));
            return;
        }
        espera = dice;
        prueba(app, ++vez, VECES);
    }

    private static void prueba(Context app, int esta, int quedan) {
        if (esta != vez || espera == null) return;
        if (quedan == 0) {
            acaba(mal("Google no contesta en este aparato. Comprueba que hay internet y vuelve a probar."));
            return;
        }
        String firma = Casa.notas(app).getString("firma", ""), canal = Casa.notas(app).getString("canal", "");
        Intent i = new Intent("com.google.iid.TOKEN_REQUEST").setPackage(GOOGLE);
        i.putExtra("app", PendingIntent.getBroadcast(app, 0, new Intent().setPackage(app.getPackageName()), PendingIntent.FLAG_IMMUTABLE));
        i.putExtra("scope", "GCM").putExtra("sender", firma).putExtra("subscription", firma).putExtra("X-subscription", firma);
        i.putExtra("subtype", "wp:" + canal).putExtra("X-subtype", "wp:" + canal).putExtra("kid", "liv:" + canal);
        app.sendBroadcast(i);
        MANO.postDelayed(() -> prueba(app, esta, quedan - 1), ESPERA);
    }

    /** Google contesta con la ficha de este aparato, o con por que no. */
    static void contesta(Context c, Intent i) {
        SharedPreferences notas = Casa.notas(c);
        String ficha = i.getStringExtra("registration_id"), delante = "liv:" + notas.getString("canal", "") + ":";
        if (ficha != null && ficha.startsWith(delante) && ficha.length() > delante.length()) {
            notas.edit().putString("ficha", ficha.substring(delante.length())).commit();
            acaba(suya(notas));
        }
        // Con «error» (sin red, todavia arrancando) se deja que vuelva a probar.
    }

    static void olvida(Context c) {
        espera = null;
        Casa.notas(c).edit().remove("firma").remove("privada").remove("publica").remove("secreto").remove("canal").remove("ficha").apply();
    }

    private static void acaba(JSONObject que) {
        Dice d = espera;
        espera = null;
        if (d != null) d.con(que);
    }

    static JSONObject mal(String texto) {
        try {
            return new JSONObject().put("error", texto);
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    private static JSONObject suya(SharedPreferences notas) {
        try {
            return new JSONObject().put("endpoint", "https://fcm.googleapis.com/fcm/send/" + notas.getString("ficha", ""))
                .put("keys", new JSONObject().put("p256dh", notas.getString("publica", "")).put("auth", notas.getString("secreto", "")));
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }
}
