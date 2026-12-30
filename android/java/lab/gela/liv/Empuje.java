package lab.gela.liv;

import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import java.security.GeneralSecurityException;
import java.security.KeyPair;
import java.security.SecureRandom;
import java.security.interfaces.ECPublicKey;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import org.json.JSONException;
import org.json.JSONObject;

/** Por donde le llegan los avisos con la app cerrada: los servicios de Google de la tablet, igual que los recibe Chrome. Se apunta con la
 *  llave publica del servidor de LIV, sin cuenta ni proyecto en Google, y el servidor los manda como a cualquier navegador.
 *
 *  Hay dos maneras de pedirselo y se prueban por turnos: por una linea directa (Linea), que es la de las apps de hoy, y con un mensaje
 *  suelto al que contestan con otro (Llega), que es la de antes. En algun telefono solo va una. */
final class Empuje {
    interface Dice {
        void con(JSONObject que);
    }

    private static final String GOOGLE = "com.google.android.gms";
    private static final int ESPERA = 12000, VECES = 8;      // recien encendida, Google tarda mas de un minuto
    private static final Handler MANO = new Handler(Looper.getMainLooper());
    /** Con esto no sirve insistir por el mismo sitio: Google ha dicho que no, no que ahora no puede. */
    private static final List<String> NO = Arrays.asList("AUTHENTICATION_FAILED", "INVALID_SENDER", "INVALID_PARAMETERS", "PHONE_REGISTRATION_ERROR",
        "TOO_MANY_REGISTRATIONS", "ACCOUNT_MISSING", "MISSING_INSTANCEID_SERVICE", "SIN_LINEA");
    private static final List<String> SIN_RED = Arrays.asList("SERVICE_NOT_AVAILABLE", "TIMEOUT", "RETRY_LATER", "INTERNAL_SERVER_ERROR", "LINEA_CORTADA");
    private static Dice espera;
    private static final List<Linea> LINEAS = new ArrayList<>();     // abiertas hasta acabar: con mala conexion la respuesta llega tarde
    private static int vez, vueltas;
    private static boolean directo;                          // por donde va el intento de ahora
    private static String motivo = "";                       // lo ultimo que ha dicho Google
    private static boolean noDirecto, noSuelto;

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
        boolean yaVa = espera != null;
        espera = dice;                                       // la ventana reparte lo que se le diga entre todos los que esperan
        if (yaVa) return;
        motivo = "";
        noDirecto = noSuelto = false;
        directo = false;
        vueltas = 0;
        prueba(app, ++vez, VECES);
    }

    private static void prueba(Context app, int esta, int quedan) {
        if (esta != vez || espera == null) return;
        if (quedan > 0 && noDirecto && noSuelto && "AUTHENTICATION_FAILED".equals(motivo) && vueltas < 3) {
            // Recien encendido el aparato, Google contesta esto por los dos sitios hasta que se pone en marcha: se le vuelve a preguntar.
            noDirecto = noSuelto = directo = false;
            MANO.postDelayed(() -> prueba(app, esta, quedan), ++vueltas * 10000L);
            return;
        }
        if (quedan == 0 || noDirecto && noSuelto) {
            acaba(mal(porque(app)));
            return;
        }
        directo = !directo && !noDirecto || noSuelto;
        String firma = Casa.notas(app).getString("firma", ""), canal = Casa.notas(app).getString("canal", "");
        Bundle que = new Bundle();
        que.putString("scope", "GCM");
        que.putString("sender", firma);
        que.putString("subscription", firma);
        que.putString("X-subscription", firma);
        que.putString("subtype", "wp:" + canal);
        que.putString("X-subtype", "wp:" + canal);
        MANO.postDelayed(() -> prueba(app, esta, quedan - 1), ESPERA);
        if (directo) {
            LINEAS.add(Linea.abre(app, GOOGLE, que, (ficha, mal) -> {
                if (espera == null) return;
                if (ficha != null) sirve(app, sola(ficha), "directo");
                else if (esta == vez) dijoQueNo(app, esta, quedan, sola(mal), true);
            }));
            return;
        }
        Intent i = new Intent("com.google.iid.TOKEN_REQUEST").setPackage(GOOGLE).putExtras(que).putExtra("kid", "liv:" + canal);
        i.putExtra("app", PendingIntent.getBroadcast(app, 0, new Intent().setPackage(app.getPackageName()), PendingIntent.FLAG_IMMUTABLE));
        app.sendBroadcast(i);
    }

    private static void dijoQueNo(Context app, int esta, int quedan, String mal, boolean porLinea) {
        Log.w("LIV", "Google, " + (porLinea ? "directo" : "suelto") + ": " + mal);
        if (!"SIN_LINEA".equals(mal) || motivo.isEmpty()) motivo = mal;
        if (!NO.contains(mal)) return;                       // ahora no puede (sin red, todavia arrancando): se espera al intento siguiente
        if (porLinea) noDirecto = true;
        else noSuelto = true;
        MANO.post(() -> {
            if (esta == vez && espera != null) prueba(app, ++vez, quedan);
        });
    }

    private static void sirve(Context app, String ficha, String por) {
        Log.i("LIV", "Google da la ficha: " + por);
        SharedPreferences notas = Casa.notas(app);
        notas.edit().putString("ficha", ficha).commit();
        acaba(suya(notas));
    }

    /** Google puede ponerle delante a que peticion contesta: «|ID|1|:lo que dice». */
    private static String sola(String dice) {
        if (!dice.startsWith("|ID|")) return dice;
        String queda = dice.substring(dice.indexOf('|', 4) + 1);
        return queda.startsWith(":") ? queda.substring(1) : queda;
    }

    private static void cuelga() {
        for (Linea l : LINEAS) l.cuelga();
        LINEAS.clear();
    }

    /** Lo que se le dice a la persona. Entre parentesis, lo que ha dicho Google: sin eso no hay quien sepa que pasa. */
    private static String porque(Context app) {
        String cual = "";
        try {
            PackageInfo g = app.getPackageManager().getPackageInfo(GOOGLE, 0);
            cual = " · Google " + String.valueOf(g.versionName).split(" ")[0];
        } catch (PackageManager.NameNotFoundException e) {
            // sin version que ensenar
        }
        String que = motivo.isEmpty() ? "SIN_RESPUESTA" : motivo;
        String dice = motivo.isEmpty() || "SIN_LINEA".equals(que) ? "Google no contesta en este aparato. Reinícialo y vuelve a probar."
            : !SIN_RED.contains(que) ? "Google no deja poner los avisos en este aparato."
            : "Google no llega a internet desde este aparato. Comprueba la conexión, y que «Servicios de Google Play» no tenga los datos cortados.";
        return dice + " (" + que + cual + ")";
    }

    /** Google contesta con la ficha de este aparato, o con por que no. */
    static void contesta(Context c, Intent i) {
        SharedPreferences notas = Casa.notas(c);
        String ficha = i.getStringExtra("registration_id"), delante = "liv:" + notas.getString("canal", "") + ":";
        if (ficha != null) {
            if (ficha.startsWith(delante) && ficha.length() > delante.length()) sirve(c, ficha.substring(delante.length()), "suelto");
            return;
        }
        // El error puede venir con nuestro nombre delante, como la ficha.
        String mal = i.getStringExtra("error");
        if (mal != null && espera != null) dijoQueNo(c.getApplicationContext(), vez, VECES / 2, mal.substring(Math.max(mal.lastIndexOf(':'), mal.lastIndexOf('|')) + 1), false);
    }

    static void olvida(Context c) {
        espera = null;
        vez++;
        cuelga();
        Casa.notas(c).edit().remove("firma").remove("privada").remove("publica").remove("secreto").remove("canal").remove("ficha").apply();
    }

    private static void acaba(JSONObject que) {
        Dice d = espera;
        espera = null;
        vez++;
        cuelga();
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
